"""Durable graph submissions and self-contained worker or messaging results."""
from __future__ import annotations
import fcntl
import hashlib
import json
import re
from contextlib import contextmanager
from pathlib import Path
from rdflib import Graph, Literal, Namespace, URIRef
from .graph_presentation import load as ordered_load, serialize, apply_edits
from .graph_frame import EDIT_FIELDS
from .graph_reflection import RESULT_KEYS, pending_reflection, prepare_handoff
from .messaging import message_text, valid_id
from rdflib.compare import to_isomorphic
from rdflib.exceptions import ParserError
from .worker import atomic_json, parse_graph, validate
X = Namespace('urn:bootstrap:exchange:')
ACTIVE_KEYS = (X.request, X.action, X.command, X.arguments, X.path, X.result, X.replyTo)
DATA_ERRORS = (ValueError, TypeError, SyntaxError, ParserError)

class RejectedProposal(ValueError):
    """Invalid model proposal; no commit or execution has started."""

class ContextConflict(RuntimeError):
    """The supplied context no longer describes current or pending state."""

class TicketConflict(RuntimeError):
    """A Host ticket was retransmitted with a different bound intention."""

def graph_digest(text):
    graph = parse_graph(text)
    return str(to_isomorphic(graph).graph_digest())

def one(graph, subject, predicate, kind):
    values = list(graph.objects(subject, predicate))
    if len(values) != 1 or not isinstance(values[0], kind):
        raise ValueError(f'Expected one {kind.__name__}: {subject} {predicate}')
    return values[0]

def proposal(text, body=''):
    validate({'graph': text})
    graph = parse_graph(text)
    if not isinstance(body, str):
        raise ValueError('Body must be text')
    directive = one(graph, X.Round, X.directive, URIRef)
    if directive not in {X.execute, X.reflect, X['continue'], X.stop, X.wait}:
        raise ValueError('Unknown exchange directive')
    if directive == X.reflect:
        if not body.strip() or '\x00' in body:
            raise ValueError('Reflect requires a nonempty NUL-free self-prompt in the body')
        if any(list(graph.objects(X.Round, key)) for key in ACTIVE_KEYS if key != X.result):
            raise ValueError('Reflect takes only result and a literal self-prompt body, not action fields')
        destination = one(graph, X.Round, X.result, URIRef)
        if destination == X.Round:
            raise ValueError('Round cannot be a reflection destination')
        payload = {'destination': str(destination), 'prompt': body}
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        return graph, 'reflect', {'digest': digest, **payload}
    if directive != X.execute:
        if body or any((list(graph.objects(X.Round, key)) for key in ACTIVE_KEYS)):
            raise ValueError('Graph-only directives require an empty body and no active action fields')
        return (graph, str(directive).removeprefix(str(X)), None)
    if any((list(graph.objects(X.Round, key)) for key in [X.request, X.command, X.arguments])):
        raise ValueError('Use action/result on Round and literal command in body; no request node or serialized command')
    action = one(graph, X.Round, X.action, Literal)
    if action.language or action.datatype not in {None, URIRef('http://www.w3.org/2001/XMLSchema#string')}:
        raise ValueError('Action must be a string')
    action = str(action)
    destination = one(graph, X.Round, X.result, URIRef)
    if destination == X.Round:
        raise ValueError('Round cannot be a result destination')
    if action in {'shell', 'read_file'} and list(graph.objects(X.Round, X.replyTo)):
        raise ValueError('Only send_message takes replyTo')
    if action == 'shell':
        if not body.strip() or '\x00' in body or list(graph.objects(X.Round, X.path)):
            raise ValueError('Shell requires a nonempty NUL-free body and no path field')
        arguments = {'command': body}
    elif action == 'read_file':
        if body:
            raise ValueError('read_file uses path in Turtle and an empty body')
        path = one(graph, X.Round, X.path, Literal)
        if not str(path) or path.language or path.datatype not in {None, URIRef('http://www.w3.org/2001/XMLSchema#string')}:
            raise ValueError('Expected nonempty string path')
        arguments = {'path': str(path)}
    elif action in {'send_message', 'request_message'}:
        message_text(body)
        if list(graph.objects(X.Round, X.path)):
            raise ValueError('Messaging actions do not take a path')
        replies = list(graph.objects(X.Round, X.replyTo))
        if action == 'request_message' and replies:
            raise ValueError('request_message does not take replyTo')
        if len(replies) > 1 or (replies and (not isinstance(replies[0], Literal) or not valid_id(str(replies[0])) or replies[0].language or replies[0].datatype not in {None, URIRef('http://www.w3.org/2001/XMLSchema#string')})):
            raise ValueError('replyTo must be one delivered human message ID')
        arguments = {'message': body}
        if action == 'send_message':
            arguments['reply_to'] = str(replies[0]) if replies else None
    else:
        raise ValueError('Unsupported action')
    payload = {'action': action, 'arguments': arguments, 'destination': str(destination)}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return (graph, 'execute', {'node': str(X.Round), 'digest': digest, **payload})

def materialize(state, edits, body='', stable=False):
    text = apply_edits(state, edits, stable)
    proposal(text, body)
    return text

class Exchange:
    """One serial model submission and result-bearing graph commit per round.

    Directory is Host-owned; executor is the existing fixed-identity Executor.
    A claimed action without a persisted outcome is conservatively uncertain.
    """

    def __init__(self, directory, executor, journal, fault=None, *, stable=False, action_handler=None, validate_action=None, compact=False):
        self.stable = stable
        self.action_handler = action_handler
        self.validate_action = validate_action or (lambda request: None)
        self.compact = compact
        self.directory = Path(directory)
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.executor = executor
        self.journal = journal
        self.fault = fault or (lambda phase: None)
        self.path = self.directory / 'ledger.json'

    @contextmanager
    def locked(self):
        with (self.directory / '.exchange.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield

    def load(self):
        if not self.path.exists():
            return {'version': 4, 'submissions': {}, 'requests': {}, 'human': {}, 'pending': None}
        ledger = json.loads(self.path.read_text())
        if ledger.get('version') != 4:
            raise RuntimeError('Unsupported graph-exchange ledger version; preserve it for inspection')
        return ledger

    def persist(self, ledger):
        atomic_json(self.path, ledger)

    def event(self, kind, **fields):
        self.journal.event(kind, durable=True, **fields)

    def save(self, state, graph, reason, origin):
        result = self.executor.call('update_state', {'expected_revision': state['revision'], 'graph_turtle': graph, 'reason': reason})
        self.event('exchange_commit', origin=origin, revision=result['revision'], parent=state['revision'])
        return result

    def submit(self, text, reason, expected_revision, *, submission_id, body=''):
        if not isinstance(submission_id, str) or not re.fullmatch('[A-Za-z0-9_-]{1,128}', submission_id):
            raise TicketConflict('Expected a Host-assigned submission ticket')
        with self.locked():
            ledger = self.load()
            if ledger.get('human_pending'):
                raise ContextConflict('Recover human input delivery first')
            previous = ledger['submissions'].get(submission_id)
            if ledger['pending'] and ledger['pending'] != submission_id:
                raise ContextConflict('Recover the pending round before another submission')
            try:
                _, directive, request = proposal(text, body)
                if directive == 'execute':
                    self.validate_action(request)
                if not isinstance(reason, str):
                    raise ValueError('Revision reason must be a string')
                intention = {'base_revision': expected_revision, 'graph': graph_digest(text), 'reason': reason, 'action_digest': request['digest'] if request else None, 'stable': self.stable}
                if self.stable:
                    intention['presentation'] = hashlib.sha256(serialize(ordered_load(text), True).encode()).hexdigest()
            except DATA_ERRORS as error:
                if previous:
                    raise TicketConflict('Malformed replay of an existing Host ticket') from error
                raise RejectedProposal(str(error)) from error
            if previous:
                if previous['intention'] != intention:
                    raise TicketConflict('Host ticket reused with a changed payload or bound revision')
                if previous['phase'] == 'completed':
                    if ledger['pending']:
                        raise ContextConflict('A later round is pending; do not rewind a completed submission')
                    state = self.executor.call('read_state')
                    if state['revision'] != previous['result_revision']:
                        raise ContextConflict('Completed submission has been superseded; do not replay it')
                    self.event('submission_replayed', execution=submission_id, revision=state['revision'])
                    return (state, previous['return_directive'])
                if ledger['pending'] != submission_id:
                    raise ContextConflict('Execution ledger has an unresolved submission')
                return self.resume(ledger)
            if ledger['pending']:
                raise ContextConflict('Recover the pending round before another submission')
            state = self.executor.call('read_state')
            if state['revision'] != expected_revision:
                raise ContextConflict('Proposal is bound to a different graph snapshot')
            if self.compact:
                ledger['submissions'] = {}
                ledger['requests'] = {}
            try:
                text, consumed = prepare_handoff(state, text, request if directive == 'reflect' else None,
                                                 submission_id, self.stable)
            except DATA_ERRORS as error:
                raise RejectedProposal(str(error)) from error
            record = {'phase': 'proposed', 'intention': intention, 'directive': directive,
                      'request': request if directive == 'execute' else None,
                      'reflection': request if directive == 'reflect' else None,
                      'consumed_reflection': consumed}
            ledger['submissions'][submission_id] = record
            ledger['pending'] = submission_id
            self.persist(ledger)
            state = self.save(state, text, reason, 'model')
            record['phase'] = 'accepted'
            record['model_revision'] = state['revision']
            self.persist(ledger)
            self.fault('after_model_commit')
            return self.finish(ledger, state)

    def delivered(self, submission, state):
        if submission.get('delivery_digest') != graph_digest(state['graph']) or state.get('parent') != submission['model_revision']:
            return False
        return not self.stable or submission.get('delivery_presentation') == hashlib.sha256(serialize(ordered_load(state['graph']), True).encode()).hexdigest()

    def recover(self):
        with self.locked():
            ledger = self.load()
            self.recover_human(ledger)
            if not ledger['pending']:
                return (self.executor.call('read_state'), 'idle')
            return self.resume(ledger)

    def resume(self, ledger):
        record = ledger['submissions'][ledger['pending']]
        if record['phase'] == 'proposed':
            raise RuntimeError('Uncertain model commit; inspect before continuing')
        state = self.executor.call('read_state')
        if state['revision'] != record['model_revision']:
            delivered = self.delivered(record, state)
            if not delivered:
                raise ContextConflict('Graph changed outside the pending round; inspect before recovery')
        return self.finish(ledger, state)

    def finish(self, ledger, state):
        ticket = ledger['pending']
        submission = ledger['submissions'][ticket]
        request = submission['request']
        directive = submission['directive']
        if request:
            record = ledger['requests'].get(ticket)
            if record is None:
                record = {**request, 'status': 'claimed'}
                ledger['requests'][ticket] = record
                self.persist(ledger)
                self.fault('before_execution')
                try:
                    outcome = self.execute(request, ticket)
                except Exception as error:
                    record.update(status='uncertain', outcome={'error': type(error).__name__ + ': ' + str(error)})
                else:
                    record.update(status='failed' if outcome.get('returncode', 0) != 0 or outcome.get('timed_out') or 'error' in outcome else 'completed', outcome=outcome)
                self.fault('after_execution')
                self.persist(ledger)
            elif record['status'] == 'claimed':
                record.update(status='uncertain', outcome={'error': 'Interrupted execution; external outcome unknown. Not replayed.'})
                self.persist(ledger)
            self.fault('before_result_commit')
            state = self.reconcile(ledger, state, ticket)
            self.fault('after_result_commit')
            self.event('exchange_result', request=request['node'], execution=ticket, status=record['status'], revision=state['revision'])
            directive = 'uncertain' if record['status'] == 'uncertain' else 'continue'
        consumed = submission.get('consumed_reflection')
        if consumed:
            self.event('reflection_consumed', execution=consumed['execution'],
                       reflection=consumed['resource'], response_execution=ticket, revision=state['revision'])
        if submission.get('reflection'):
            self.event('reflection_pending', execution=ticket,
                       reflection=submission['reflection']['destination'], revision=state['revision'])
        submission.update(phase='completed', result_revision=state['revision'], return_directive=directive)
        ledger['pending'] = None
        self.persist(ledger)
        self.fault('after_completion')
        return (state, directive)

    def reconcile(self, ledger, state, ticket):
        record = ledger['requests'][ticket]
        submission = ledger['submissions'][ticket]
        if state['revision'] != submission['model_revision']:
            if not self.delivered(submission, state):
                raise ContextConflict('Unexpected graph while delivering an outcome')
            return state
        graph = ordered_load(state['graph'], state.get('base_iri'))
        target = URIRef(record['destination'])
        for key in RESULT_KEYS:
            graph.remove((target, key, None))
        graph.add((target, X.action, Literal(record['action'])))
        key = {'shell': X.executedCommand, 'read_file': X.executedPath}.get(record['action'], X.executedMessage)
        value = record['arguments'][{'shell': 'command', 'read_file': 'path'}.get(record['action'], 'message')]
        graph.add((target, key, Literal(value)))
        graph.add((target, X.workingDirectory, Literal(str(self.executor.workspace))))
        fields = {'returncode': X.exitCode, 'stdout': X.stdout, 'stderr': X.stderr, 'timed_out': X.timedOut, 'stdout_truncated': X.stdoutTruncated, 'stderr_truncated': X.stderrTruncated, 'text': X.content, 'bytes': X.bytes, 'truncated': X.truncated, 'error': X.error, 'message_id': X.messageId, 'request_id': X.requestId, 'reply_to': X.replyTo, 'answer': X.answer, 'status': X.messageStatus}
        for name, predicate in fields.items():
            if name in record['outcome'] and record['outcome'][name] is not None:
                graph.add((target, predicate, Literal(record['outcome'][name])))
        graph.add((target, X.execution, Literal(ticket)))
        graph.add((target, X.origin, X.Host))
        graph.add((target, X.status, Literal(record['status'])))
        graph.add((target, X.outcome, Literal(json.dumps(record['outcome'], sort_keys=True))))
        for key in ACTIVE_KEYS:
            graph.remove((X.Round, key, None))
        graph.set((X.Round, X.directive, X.wait if record['status'] == 'uncertain' else X['continue']))
        graph.set((X.Round, X.latestResult, target))
        text = serialize(graph, self.stable, state.get('base_iri'))
        submission['delivery_presentation'] = hashlib.sha256(serialize(ordered_load(text), True).encode()).hexdigest()
        submission['delivery_digest'] = graph_digest(text)
        self.persist(ledger)
        return self.save(state, text, 'Deliver actual exchange outcome', 'host')

    def execute(self, request, ticket=None):
        if self.action_handler is not None:
            return self.action_handler(request, ticket)
        return self.execute_worker(request)

    def execute_worker(self, request):
        if request['action'] == 'shell':
            return self.executor.call('shell', request['arguments'])
        if request['action'] != 'read_file':
            raise ValueError('Messaging requires a Host action handler')
        import shlex
        output_limit = getattr(self.executor, 'output_limit', 32000)
        if output_limit < 128:
            return {'error': 'read_file requires output_limit of at least 128 bytes'}
        code = r"""from pathlib import Path
import json, sys
root = Path.cwd().resolve()
p = (root / sys.argv[1]).resolve()
p.relative_to(root)
with p.open('rb') as stream:
    data = stream.read(16001)
text = data[:16000].decode('utf-8', errors='replace')
truncated = len(data) > 16000
limit = int(sys.argv[2])
while True:
    result = json.dumps({'text': text, 'bytes': p.stat().st_size,
                         'truncated': truncated}, ensure_ascii=False)
    if len((result + '\n').encode('utf-8')) <= limit:
        print(result)
        break
    text = text[:len(text)//2]
    truncated = True
"""
        command = 'python -c ' + shlex.quote(code) + ' ' + shlex.quote(request['arguments']['path']) + ' ' + str(output_limit)
        result = self.executor.call('shell', {'command': command})
        if result['returncode'] != 0 or result.get('timed_out'):
            return result
        try:
            return json.loads(result['stdout'])
        except ValueError:
            return {'error': 'Worker read result is not complete JSON', 'worker_result': result}

    def recover_human(self, ledger):
        pending = ledger.get('human_pending')
        if not pending:
            return None
        state = self.executor.call('read_state')
        if state['revision'] == pending['base_revision']:
            state = self.save(state, pending['graph'], 'Deliver human input', 'host')
        elif state.get('parent') != pending['base_revision'] or graph_digest(state['graph']) != pending['digest']:
            raise ContextConflict('Human input delivery is unresolved; inspect changed state')
        ledger['human'] = {pending['identifier']: {'message': pending['message'], 'reply_to': pending.get('reply_to')}}
        ledger.pop('human_pending', None)
        self.persist(ledger)
        return pending['identifier']

    def human_event(self, identifier, message, reply_to=None):
        if not isinstance(identifier, str) or not identifier or (not isinstance(message, str)):
            raise ValueError('Human event requires an ID and text')
        if reply_to is not None and not valid_id(reply_to):
            raise ValueError('Invalid human reply reference')
        with self.locked():
            ledger = self.load()
            if ledger['pending']:
                raise ContextConflict('Recover the action before delivering input')
            self.recover_human(ledger)
            if identifier in ledger['human']:
                if ledger['human'][identifier] != {'message': message, 'reply_to': reply_to}:
                    raise ValueError('Human message ID reused with changed text')
                return self.executor.call('read_state')
            state = self.executor.call('read_state')
            graph = ordered_load(state['graph'], state.get('base_iri'))
            node = URIRef('urn:bootstrap:human:' + hashlib.sha256(identifier.encode()).hexdigest())
            for key, value in [(X.origin, X.Human), (X.identifier, Literal(identifier)), (X.message, Literal(message))]:
                graph.set((node, key, value))
            if reply_to is not None:
                graph.set((node, X.replyTo, Literal(reply_to)))
            text = serialize(graph, self.stable, state.get('base_iri'))
            ledger['human_pending'] = {'identifier': identifier, 'message': message, 'reply_to': reply_to, 'base_revision': state['revision'], 'graph': text, 'digest': graph_digest(text)}
            self.persist(ledger)
            self.recover_human(ledger)
            return self.executor.call('read_state')

def fresh_input(state, stable=False):
    receipt = {'type': 'exchange_revision', 'revision': state['revision'],
               'presentation': 'stable' if stable else 'default',
               'policy': 'One graph round; previous transcript omitted. Read actual results and assess before your next proposal.'}
    reflection = pending_reflection(parse_graph(state['graph']))
    if reflection:
        receipt['reflection'] = {**reflection, 'instruction':
            'Address your self-authored prompt at this graph resource before choosing your next action. It is model-authored, not new human input.'}
    return [{'role': 'user', 'content': state['graph']}, {'role': 'user', 'content': json.dumps(receipt)}]
