"""Research continuation conditions over a shared benchmark action body.

The graph condition reuses production framing, ordered edits, entry validation,
and self-prompt bookkeeping. Its benchmark dispatcher is a research extension,
not a new action supported by the shipped Host.
"""
from __future__ import annotations
import copy
from dataclasses import asdict, dataclass
import json
from pathlib import Path
from rdflib import Literal, Namespace, URIRef
from bootstrap_graph.graph_frame import BOUNDARY, parse_frame
from bootstrap_graph.graph_presentation import apply_edits, load, render
from bootstrap_graph.graph_reflection import pending_reflection, prepare_handoff
from bootstrap_graph.worker import validate
from bridge import Action, InvalidAction, View, parse_action

Q = Namespace('urn:bootstrap:')
X = Namespace('urn:bootstrap:exchange:')
STATE_FIELDS = ('customer', 'orders', 'products', 'constraints', 'completed', 'pending', 'uncertainties')

COMMON = '''You are the retail service agent. Follow the public policy and use only the listed actions.
The customer is simulated; respond sends a customer-facing message and receives the next reply.
Submit at most one environment action per model response. Its body is exactly one JSON object:
{"name":"ACTION_NAME","arguments":{"ARGUMENT_NAME":"VALUE"}}
Use the advertised argument schemas. Do not use Markdown fences, batch actions, or free-standing prose.
Use the environment's completion signal; your stop directive before that signal counts as an early stop.
Use state-only continuation only when useful work requires it. No external files or other tools are available.
'''

TRANSCRIPT = '''Return this frame:
Directive: execute
---BOOTSTRAP-BODY---
{"name":"ACTION_NAME","arguments":{}}
Alternatively use Directive: continue or Directive: stop with an empty body.
The conversation retains your accepted/rejected submissions and actual action results.
'''

FIXED = '''Maintain the supplied JSON execution state rather than a transcript. Its fixed top-level fields are:
customer, orders, products, constraints, completed, pending, uncertainties. Each holds an object.
Retain useful facts, confirmations, qualifications, and unfinished work in suitable fields.
Return Directive: execute (or continue or stop), then a State: line and a JSON dictionary patch,
then ---BOOTSTRAP-BODY--- and the shared action body (empty for continue/stop).
A patch replaces each supplied top-level field completely; null deletes that field.
Omitted fields are unchanged. Field names are fixed but their contents are yours to organize.
Example:
Directive: execute
State:
{"pending":{"next":"authenticate customer"}}
---BOOTSTRAP-BODY---
{"name":"respond","arguments":{"content":"What is your email address?"}}
Only the current state and latest request/result are supplied next time. Save what you will need.
'''

GRAPH = '''The user message is the complete editable Process graph. Enter through q:Process q:entryPoint.
Interpret its procedures, assess actual results, and retain useful facts and pending work.
You may revise its procedures, vocabulary, relationships, and retained information.
Return one GEP frame: Edit: set, add, remove, patch, or replace; then Turtle; then
---BOOTSTRAP-BODY--- on a complete line and the literal body. set replaces all values for
mentioned subject/predicate pairs. patch has remove triples then ---BOOTSTRAP-ADD--- then add triples.
Selective edits inherit the graph's prefix declarations. No anonymous nodes in selective edits.
Keep exactly one IRI entry on q:Process q:entryPoint, targeting a q:Operation with a nonempty q:procedure.
For a benchmark action, set x:Round x:directive x:execute ; x:action "benchmark" ; x:result q:ChosenResult .
The body is the shared JSON action object. The Host records the exact request and observation at that result.
No shell or read_file actions exist in this benchmark bridge.
For graph-only continuation or stop use x:continue or x:stop, clear active x:action/x:result,
and leave the body empty. Each accepted submission starts fresh context with the saved graph.
Optional self-prompt: select x:reflect with one x:result IRI, no x:action, and your prompt as the
literal body. It is recorded as model-authored and pending for your next fresh context; no environment action runs.
Address a pending self-prompt before choosing the next action. Keep evidence or qualifications you need.
Do not fabricate pendingReflection metadata. The Host consumes its pending marker on the next accepted submission.
'''


@dataclass
class Submission:
    directive: str
    action: Action | None
    text: str
    memory: object = None
    destination: URIRef | None = None


class Context:
    def __init__(self, condition: str, public: dict, initial_graph: str):
        if condition not in {'transcript', 'fixed', 'graph'}:
            raise ValueError('Unknown condition')
        self.condition = condition
        self.instructions = COMMON + '\n' + {'transcript': TRANSCRIPT, 'fixed': FIXED, 'graph': GRAPH}[condition]
        self.instructions += '\nPublic policy:\n' + public['policy']
        self.instructions += '\nAvailable actions:\n' + json.dumps(public['actions'], ensure_ascii=False)
        self.memory = {name: {} for name in STATE_FIELDS}
        self.graph = initial_graph
        self.history = []
        self.latest = None
        self.error = None
        self.sequence = 0

    def observe_initial(self, view: View):
        self.latest = {'request': None, **asdict(view)}
        self.history.append({'role': 'user', 'content': json.dumps(self.latest)})
        if self.condition == 'graph':
            self._record_graph('urn:tau:opening', self.latest)

    def _record_graph(self, resource, value):
        graph = load(self.graph)
        target = URIRef(resource)
        graph.set((target, X.request, Literal(json.dumps(value['request'], ensure_ascii=False))))
        graph.set((target, X.observation, Literal(value['observation'])))
        graph.set((target, X.source, Literal(value['source'])))
        graph.set((target, X.done, Literal(value['done'])))
        graph.set((X.Round, X.latestResult, target))
        self.graph = render(graph)

    def messages(self):
        if self.condition == 'transcript':
            return copy.deepcopy(self.history)
        if self.condition == 'fixed':
            content = json.dumps({'state': self.memory, 'latest': self.latest}, ensure_ascii=False)
        else:
            content = self.graph
        result = [{'role': 'user', 'content': content}]
        receipt = {}
        if self.condition == 'graph':
            focus = pending_reflection(load(self.graph))
            if focus:
                receipt['pending_self_prompt'] = focus
        if self.error:
            receipt['submission_error'] = self.error
        if receipt:
            result.append({'role': 'user', 'content': json.dumps(receipt)})
        return result

    def reject(self, text, message):
        self.error = message
        if self.condition == 'transcript':
            self.history += [{'role': 'assistant', 'content': text},
                             {'role': 'user', 'content': json.dumps({'submission_error': message})}]

    def propose(self, text: str) -> Submission:
        if self.condition == 'graph':
            frame = parse_frame(text)
            changed = apply_edits({'graph': self.graph}, frame.edits, stable=True)
            validate({'graph': changed})
            graph = load(changed)
            directives = list(graph.objects(X.Round, X.directive))
            if len(directives) != 1 or directives[0] not in {X.execute, X.reflect, X['continue'], X.stop}:
                raise InvalidAction('Expected one valid directive')
            directive = str(directives[0])[len(str(X)):]
            destinations = list(graph.objects(X.Round, X.result))
            actions = list(graph.objects(X.Round, X.action))
            for key in (X.request, X.command, X.arguments, X.path, X.replyTo):
                if list(graph.objects(X.Round, key)):
                    raise InvalidAction('Unsupported active field')
            destination = None
            if directive in {'execute', 'reflect'}:
                if len(destinations) != 1 or not isinstance(destinations[0], URIRef) or destinations[0] == X.Round:
                    raise InvalidAction('Expected one named result resource')
                destination = destinations[0]
            elif destinations or actions or frame.body:
                raise InvalidAction('Continue/stop require no action fields or body')
            action = None
            reflection = None
            if directive == 'execute':
                if actions != [Literal('benchmark')]:
                    raise InvalidAction('Expected benchmark action')
                action = parse_action(frame.body)
            elif directive == 'reflect':
                if actions or not frame.body.strip() or '\x00' in frame.body:
                    raise InvalidAction('Reflect requires a prompt and no action')
                reflection = {'destination': str(destination), 'prompt': frame.body}
            changed, _ = prepare_handoff({'graph': self.graph}, changed, reflection,
                                         f'tau-{self.sequence + 1}', True)
            return Submission(directive, action, text, changed, destination)
        header, marker, body = text.partition('\n' + BOUNDARY + '\n')
        if not marker:
            raise InvalidAction('Missing body boundary')
        first, _, remainder = header.partition('\n')
        if first not in {'Directive: execute', 'Directive: continue', 'Directive: stop'}:
            raise InvalidAction('Expected Directive line')
        directive = first.split(': ')[1]
        memory = None
        if self.condition == 'fixed':
            if not remainder.startswith('State:\n'):
                raise InvalidAction('Expected State JSON patch')
            # Reuse strict JSON parsing (including duplicate/nonfinite rejection).
            patch = parse_action('{"name":"state","arguments":' + remainder[len('State:\n'):] + '}').arguments
            if set(patch) - set(STATE_FIELDS):
                raise InvalidAction('Unknown state field')
            memory = copy.deepcopy(self.memory)
            for key, value in patch.items():
                if value is None:
                    memory.pop(key, None)
                elif isinstance(value, dict):
                    memory[key] = value
                else:
                    raise InvalidAction('State field must be an object or null')
        elif remainder:
            raise InvalidAction('Unexpected transcript header fields')
        if directive != 'execute' and body:
            raise InvalidAction('Non-execute body must be empty')
        return Submission(directive, parse_action(body) if directive == 'execute' else None, text, memory)

    def accept(self, submission: Submission, view: View | None):
        self.sequence += 1
        self.error = None
        request = None if submission.action is None else asdict(submission.action)
        if self.condition == 'fixed':
            self.memory = submission.memory
        elif self.condition == 'graph':
            self.graph = submission.memory
            graph = load(self.graph)
            graph.remove((X.Round, X.action, None))
            graph.remove((X.Round, X.result, None))
            graph.set((X.Round, X.directive, X['continue'] if view is not None else X[submission.directive]))
            # prepare_handoff already normalized a reflect submission to continue.
            if submission.directive == 'reflect':
                graph.set((X.Round, X.directive, X['continue']))
            self.graph = render(graph)
        if self.condition == 'transcript':
            self.history.append({'role': 'assistant', 'content': submission.text})
        if view is not None:
            self.latest = {'request': request, **asdict(view)}
            if self.condition == 'graph':
                self._record_graph(submission.destination, self.latest)
            elif self.condition == 'transcript':
                self.history.append({'role': 'user', 'content': json.dumps(self.latest)})

    def snapshot(self):
        return {'graph': self.graph} if self.condition == 'graph' else {'memory': self.memory} if self.condition == 'fixed' else {'history': self.history}


def initial_graph():
    # Keep the general editable topology. Adapt only workspace-specific actions
    # and purpose to this benchmark; expose no task identities or answers.
    from importlib.resources import files
    graph = load(files('bootstrap_graph').joinpath('templates/graph.ttl').read_text())
    graph.set((Q.Act, Q.procedure, Literal('Choose one advertised benchmark action using the shared action body. Retain useful current understanding and unfinished work for the next fresh graph context. Follow the exchange contract to submit it.')))
    graph.set((Q.Preserve, Q.procedure, Literal('Organize consequential findings, qualifications, confirmations and pending work as connected resources. You may revise procedures and vocabulary. Submit related graph edits and at most one benchmark action. Keep the continuation useful rather than recording unnecessary repetition.')))
    graph.set((Q.Purpose, URIRef('http://www.w3.org/2000/01/rdf-schema#comment'), Literal('Help the current retail customer according to the public policy and available benchmark actions.')))
    validate({'graph': render(graph)})
    return render(graph)
