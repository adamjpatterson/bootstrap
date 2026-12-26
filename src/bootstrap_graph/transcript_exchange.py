"""Durable Turtle transcript transactions for the Host runtime.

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
from rdflib import Literal, URIRef

from .graph_exchange import ContextConflict, RejectedProposal, TicketConflict
from .turtle_transcript import append_source, comment_block, prepare, LABEL
from .worker import atomic_json, validate
from .messaging import message_text, valid_id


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
    for key in ('stdout', 'stderr', 'content', 'text', 'answer'):
        value = metadata.get(key)
        if isinstance(value, str) and '\r' not in value and '\x00' not in value:
            blocks.append(comment_block(key, label, value))
            del metadata[key]
            fields.append(key)
    if fields:
        metadata['text_fields'] = fields
    return head + comment_block('metadata', label, json.dumps(metadata, ensure_ascii=False, sort_keys=True)) + ''.join(blocks)


class TranscriptExchange:
    def __init__(self, directory, executor, *, execute=None, fault=None, actions=('shell',), validate_command=None, on_warning=None):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = self.directory / 'ledger.json'
        self.executor = executor
        self.execute = execute or self.execute_worker
        self.fault = fault or (lambda phase: None)
        self.actions = actions
        self.validate_command = validate_command or (lambda command: None)
        self.on_warning = on_warning or (lambda revision, warning, transaction: None)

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
            return {'version': 1, 'identity': identity, 'pending': None, 'tickets': {}, 'labels': {}, 'human': {}, 'queued_human': []}
        ledger = json.loads(self.path.read_text())
        if ledger.get('version') != 1:
            raise ContextConflict('Unknown transcript ledger format')
        if ledger.get('identity') != identity:
            if ledger.get('pending') or ledger.get('queued_human'):
                raise ContextConflict('Transcript ledger belongs to another worker or workspace')
            ledger['identity'] = identity  # A fresh invocation can bind quiescent relocated state.
        ledger.setdefault('human', {})
        ledger.setdefault('queued_human', [])
        return ledger

    def persist(self, ledger):
        atomic_json(self.path, ledger)

    def execute_worker(self, command, ticket):
        if command['action'] != 'shell':
            raise ValueError('Only shell is enabled in the worker prototype')
        return self.executor.call('shell', {'command': command['body']})

    def save(self, state, source, transaction):
        saved = self.executor.call('save_transcript', {
            'expected_revision': state['revision'], 'expected_digest': digest(state['graph']),
            'expected_base': state.get('base_iri'), 'source': source,
            'reason': 'Turtle transcript transaction', 'transaction_id': transaction})
        if saved.get('retention_warning'):
            self.on_warning(saved['revision'], saved['retention_warning'], transaction)
        return saved

    def submit(self, fragment, expected_state, *, ticket, commentary=(), _human=None):
        if not isinstance(ticket, str) or not re.fullmatch(LABEL, ticket):
            raise TicketConflict('Expected a short Host-assigned submission ticket')
        if not isinstance(commentary, (list, tuple)) or any(not isinstance(text, str) for text in commentary):
            raise RejectedProposal('NOT EXECUTED: expected public commentary text')
        expected_revision = expected_state['revision']
        expected_digest = digest(expected_state['graph'])
        expected_base = expected_state.get('base_iri')
        intention = digest(json.dumps([expected_revision, expected_digest, expected_base, fragment, list(commentary), _human], ensure_ascii=False))
        with self.locked():
            ledger = self.load()
            state = self.executor.call('read_state')
            old = ledger['tickets'].get(ticket)
            if old is not None:
                if old['intention'] != intention:
                    raise TicketConflict('Ticket was already used for another intention')
                if (old['revision'] != state['revision'] or old.get('digest') != digest(state['graph'])
                        or old.get('base_iri') != state.get('base_iri')):
                    raise ContextConflict('Ticket completed, but state has since advanced')
                return state, old['directive']
            if ledger['pending']:
                raise ContextConflict('Recover the pending submission before accepting another')
            if (state['revision'] != expected_revision or digest(state['graph']) != expected_digest
                    or state.get('base_iri') != expected_base):
                raise ContextConflict('Proposal does not describe the current revision')
            try:
                working = state['graph']
                for index, text in enumerate(commentary):
                    working = append_source(working, comment_block('commentary', f'{ticket[:48]}_{index}', text))
                proposal = prepare(working, fragment, base=state.get('base_iri'), actions=self.actions,
                                   validate=lambda text: validate({'graph': text, 'base_iri': state.get('base_iri')}))
                if proposal.command and proposal.command.label in ledger['labels']:
                    raise ValueError('Command label already used since the last consolidation')
                if proposal.command:
                    self.validate_command(asdict(proposal.command))
            except (ValueError, SyntaxError) as error:
                raise RejectedProposal(f'NOT EXECUTED; source unchanged: {error}') from error
            ledger['pending'] = {
                'ticket': ticket, 'intention': intention, 'base_revision': expected_revision,
                'base_digest': expected_digest, 'base_iri': expected_base, 'source': proposal.source,
                'directive': proposal.directive, 'phase': 'prepared',
                'human': _human,
                'command': asdict(proposal.command) if proposal.command else None}
            self.persist(ledger)
            self.fault('intent_saved')
            return self.advance(ledger, state)

    def advance(self, ledger, state):
        pending = ledger['pending']
        ticket = pending['ticket']
        # A saved result can survive a lost worker response or a failed ledger
        # write. Recovery correlates raw source AND a worker transaction marker.
        if state.get('base_iri') != pending['base_iri']:
            raise ContextConflict('Saved base IRI changed during the transcript transaction')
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
                                                'revision': state['revision'], 'directive': directive,
                                                'digest': digest(state['graph']), 'base_iri': state.get('base_iri')}
        if directive == 'consolidate':
            ledger['labels'] = {}
        elif pending['command']:
            ledger['labels'][pending['command']['label']] = pending['ticket']
        if pending.get('human'):
            ledger['human'][pending['human']['id']] = pending['human']['digest']
            ledger['queued_human'] = [item for item in ledger['queued_human'] if item['id'] != pending['human']['id']]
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

    def human_event(self, identifier, text, reply_to=None):
        """Deliver once as literal data; model pruning never triggers reinsertion."""
        if not valid_id(identifier) or (reply_to is not None and not valid_id(reply_to)):
            raise ValueError('Invalid human message reference')
        text = message_text(text, allow_empty=True)
        content_digest = digest(json.dumps([text, reply_to], ensure_ascii=False))
        with self.locked():
            ledger = self.load()
            known = ledger['human'].get(identifier)
            if known is not None:
                if known != content_digest:
                    raise ContextConflict('Human message ID reused with changed content')
                return self.executor.call('read_state')
            if ledger['pending']:
                raise ContextConflict('Recover the pending transaction before human delivery')
            state = self.executor.call('read_state')
        node = URIRef('urn:bootstrap:human:' + digest(identifier)).n3()
        values = [('origin', URIRef('urn:bootstrap:exchange:Human')),
                  ('identifier', Literal(identifier)), ('message', Literal(text))]
        if reply_to is not None:
            values.append(('replyTo', Literal(reply_to)))
        lines = []
        for key, value in values:
            encoded = value.n3().replace('\x00', r'\u0000').replace('\r', r'\r')
            lines.append(f'{node} <urn:bootstrap:exchange:{key}> {encoded} .\n')
        fragment = ''.join(lines)
        saved, _ = self.submit(fragment, state, ticket='human_' + digest(identifier)[:40],
                               _human={'id': identifier, 'digest': content_digest, 'text':text, 'reply_to':reply_to})
        return saved

    def queue_human(self, incoming):
        """Persist an interface batch before acknowledgement or delivery."""
        with self.locked():
            ledger = self.load()
            queued = {item['id']: item for item in ledger['queued_human']}
            for item in incoming:
                identifier, text, ref = item['id'], message_text(item['text'],allow_empty=True), item.get('reply_to')
                if not valid_id(identifier) or (ref is not None and not valid_id(ref)):
                    raise ValueError('Invalid human message reference')
                content_digest = digest(json.dumps([text,ref],ensure_ascii=False))
                if identifier in ledger['human']:
                    if ledger['human'][identifier] != content_digest:
                        raise ContextConflict('Delivered message ID reused with changed content')
                    continue
                value = {'id':identifier,'text':text,'reply_to':ref}
                if identifier in queued and queued[identifier] != value:
                    raise ContextConflict('Queued message ID reused with changed content')
                queued[identifier] = value
            if len(queued)>100:raise ValueError('The human inbox is full')
            ledger['queued_human'] = list(queued.values())
            self.persist(ledger)
