"""Opt-in Turtle transcript transaction prototype; not the production runtime.

The Host owns this ledger. Source reads, writes and actual commands use the fixed
worker Executor. Prepared commands have durable intent; claimed commands without
an outcome require inspection and are never automatically repeated.
"""
from dataclasses import asdict
import fcntl
import hashlib
import json
from pathlib import Path
import re
from contextlib import contextmanager

from .graph_exchange import ContextConflict, RejectedProposal, TicketConflict
from .turtle_transcript import append_source, comment_block, prepare, LABEL
from .worker import atomic_json, validate


class UncertainExecution(RuntimeError):
    """The Host cannot establish whether a claimed command finished."""


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def result_comments(command, ticket, outcome):
    """Keep normal text output readable; encode unsupported CR/NUL in metadata."""
    label = command['label'] if command else 'submission'
    head = f'# result {label} ticket={ticket} status=completed\n' if command else f'# receipt {ticket} status=committed\n'
    metadata = dict(outcome)
    blocks = []
    fields = []
    for key in ('stdout', 'stderr', 'content'):
        value = metadata.get(key)
        if isinstance(value, str) and '\r' not in value and '\x00' not in value:
            blocks.append(comment_block(key, label, value))
            del metadata[key]
            fields.append(key)
    if fields:
        metadata['text_fields'] = fields
    return head + comment_block('metadata', label, json.dumps(metadata, ensure_ascii=False, sort_keys=True)) + ''.join(blocks)


class TranscriptExchange:
    def __init__(self, directory, executor, *, execute=None, fault=None):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = self.directory / 'ledger.json'
        self.executor = executor
        self.execute = execute or self.execute_worker
        self.fault = fault or (lambda phase: None)

    @contextmanager
    def locked(self):
        with (self.directory / '.lock').open('a') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield

    def load(self):
        identity = {'worker_user': getattr(self.executor, 'worker_user', None),
                    'workspace': str(getattr(self.executor, 'workspace', '')),
                    'state_dir': str(getattr(self.executor, 'state_dir', ''))}
        if not self.path.exists():
            return {'version': 1, 'identity': identity, 'pending': None, 'tickets': {}, 'labels': {}}
        ledger = json.loads(self.path.read_text())
        if ledger.get('version') != 1:
            raise ContextConflict('Unknown transcript ledger format')
        if ledger.get('identity') != identity:
            raise ContextConflict('Transcript ledger belongs to another worker or workspace')
        return ledger

    def persist(self, ledger):
        atomic_json(self.path, ledger)

    def execute_worker(self, command, ticket):
        if command['action'] != 'shell':
            raise ValueError('Only shell is enabled in the worker prototype')
        return self.executor.call('shell', {'command': command['body']})

    def save(self, state, source, transaction):
        return self.executor.call('save_transcript', {
            'expected_revision': state['revision'], 'source': source,
            'reason': 'Turtle transcript transaction', 'transaction_id': transaction})

    def submit(self, fragment, expected_revision, *, ticket, commentary=()):
        if not isinstance(ticket, str) or not re.fullmatch(LABEL, ticket):
            raise TicketConflict('Expected a short Host-assigned submission ticket')
        if not isinstance(commentary, (list, tuple)) or any(not isinstance(text, str) for text in commentary):
            raise RejectedProposal('NOT EXECUTED: expected public commentary text')
        intention = digest(json.dumps([expected_revision, fragment, list(commentary)], ensure_ascii=False))
        with self.locked():
            ledger = self.load()
            state = self.executor.call('read_state')
            old = ledger['tickets'].get(ticket)
            if old is not None:
                if old['intention'] != intention:
                    raise TicketConflict('Ticket was already used for another intention')
                if old['revision'] != state['revision']:
                    raise ContextConflict('Ticket completed, but state has since advanced')
                return state, old['directive']
            if ledger['pending']:
                raise ContextConflict('Recover the pending submission before accepting another')
            if state['revision'] != expected_revision:
                raise ContextConflict('Proposal does not describe the current revision')
            try:
                working = state['graph']
                for index, text in enumerate(commentary):
                    working = append_source(working, comment_block('commentary', f'{ticket[:48]}_{index}', text))
                proposal = prepare(working, fragment, base=state.get('base_iri'),
                                   validate=lambda text: validate({'graph': text, 'base_iri': state.get('base_iri')}))
                if proposal.command and proposal.command.label in ledger['labels']:
                    raise ValueError('Command label already used since the last consolidation')
            except (ValueError, SyntaxError) as error:
                raise RejectedProposal(f'NOT EXECUTED; source unchanged: {error}') from error
            ledger['pending'] = {
                'ticket': ticket, 'intention': intention, 'base_revision': expected_revision,
                'base_digest': digest(state['graph']), 'source': proposal.source,
                'directive': proposal.directive, 'phase': 'prepared',
                'command': asdict(proposal.command) if proposal.command else None}
            self.persist(ledger)
            self.fault('intent_saved')
            return self.advance(ledger, state)

    def advance(self, ledger, state):
        pending = ledger['pending']
        ticket = pending['ticket']
        # A saved result can survive a lost worker response or a failed ledger
        # write. Recovery correlates raw source AND a worker transaction marker.
        final = pending.get('final_source')
        if final is not None and state.get('transaction_id') == ticket + ':result':
            if state['graph'] != final or state.get('parent') != pending.get('proposal_revision'):
                raise ContextConflict('Result marker does not match the saved source')
            return self.complete(ledger, state)
        if state.get('transaction_id') == ticket + ':proposal':
            if state['graph'] != pending['source'] or state.get('parent') != pending['base_revision']:
                raise ContextConflict('Proposal marker does not match the saved source')
        elif (state['revision'] == pending['base_revision'] and
              digest(state['graph']) == pending['base_digest'] and pending['phase'] == 'prepared'):
            state = self.save(state, pending['source'], ticket + ':proposal')
            self.fault('proposal_saved')
        else:
            raise ContextConflict('Saved state changed during the transcript transaction')
        pending['proposal_revision'] = state['revision']
        self.persist(ledger)
        if pending['phase'] == 'executing':
            raise UncertainExecution('Command was claimed without a durable outcome; inspect, do not replay')
        if pending['phase'] == 'prepared':
            if pending['command']:
                pending['phase'] = 'executing'
                self.persist(ledger)
                self.fault('command_claimed')
                outcome = self.execute(pending['command'], ticket)
            else:
                outcome = {'directive': pending['directive']}
            pending['outcome'] = outcome
            pending['phase'] = 'outcome'
            self.persist(ledger)
            self.fault('outcome_saved')
        if pending['phase'] != 'outcome':
            raise ContextConflict('Unknown pending transcript phase')
        if final is None:
            final = append_source(state['graph'], result_comments(pending['command'], ticket, pending['outcome']))
            pending['final_source'] = final
            self.persist(ledger)
        state = self.save(state, final, ticket + ':result')
        self.fault('result_saved')
        return self.complete(ledger, state)

    def complete(self, ledger, state):
        pending = ledger['pending']
        directive = pending['directive']
        ledger['tickets'][pending['ticket']] = {'intention': pending['intention'],
                                                'revision': state['revision'], 'directive': directive}
        if directive == 'consolidate':
            ledger['labels'] = {}
        elif pending['command']:
            ledger['labels'][pending['command']['label']] = pending['ticket']
        ledger['pending'] = None
        self.persist(ledger)
        return state, directive

    def recover(self):
        with self.locked():
            ledger = self.load()
            state = self.executor.call('read_state')
            if ledger['pending'] is None:
                return state, None
            return self.advance(ledger, state)
