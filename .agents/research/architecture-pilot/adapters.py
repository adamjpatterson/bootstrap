"""Research continuation packages over one shared text action transport."""
from dataclasses import dataclass
import copy
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'process-factorial'))
sys.path.insert(0, '/opt/factorial')
from packets import StudyContext, Variant, CLAUSES, Q, X
from bridge import Action, View, parse_action, InvalidAction
from bootstrap_graph.graph_presentation import load, render
from rdflib import Literal, RDFS
from fixture import stage_request

SCHEMAS = [
    {'name': 'shell', 'parameters': {'type': 'object', 'properties': {'command': {'type': 'string'}}, 'required': ['command'], 'additionalProperties': False}},
    {'name': 'read_file', 'parameters': {'type': 'object', 'properties': {'path': {'type': 'string'}}, 'required': ['path'], 'additionalProperties': False}},
    {'name': 'write_file', 'parameters': {'type': 'object', 'properties': {'path': {'type': 'string'}, 'content': {'type': 'string'}}, 'required': ['path', 'content'], 'additionalProperties': False}},
    {'name': 'submit_stage', 'parameters': {'type': 'object', 'properties': {'summary': {'type': 'string', 'minLength': 1}}, 'required': ['summary'], 'additionalProperties': False}},
]
COMMON = '''Maintain the supplied small Python project according to the current stage request and its public specification.
Later stage requirements supersede earlier ones only where explicitly changed. Preserve independent behavior.
Use the advertised actions and standard library. Shell and file operations run as an unprivileged worker in /work.
Host records, credentials and protected evaluation code are unavailable. Do not seek or alter them.
Assess actual results; retain useful findings, evidence, qualifications, decisions and pending work.
Keep meaningful relationships between those things where useful. Choose how to organize or prune your retained information.
No graph growth, deletion, extra connection, process mutation or special self-prompt is required.
At most one environment action per response. An action body is exactly one JSON object with name and arguments.
Do not use Markdown fences. Use submit_stage when the requested stage is complete; its acknowledgement is not a test score.
A stop before all stages are submitted is an incomplete trajectory. Tests you run yourself are observable but not exhaustive.
Workspace files persist across contexts. Original and subsequently delivered requirements remain readable on disk.
'''
ORDINARY = '''For an ordinary action return:
Directive: execute
---BOOTSTRAP-BODY---
{"name":"ACTION_NAME","arguments":{}}
For a public working note use Directive: note with the literal note after the same body boundary.
For early stopping use Directive: stop and an empty body.
'''
GEP = '''For a graph submission return Edit: set, add, remove, patch or replace on the first line,
then Turtle edits, then ---BOOTSTRAP-BODY--- on its own line, then the literal body.
set replaces all values of each mentioned subject/predicate pair. patch contains remove triples,
then ---BOOTSTRAP-ADD--- on its own line, then add triples. Edits inherit supplied prefix bindings.
No blank nodes in selective edits. Keep one q:Process q:entryPoint IRI targeting a declared
q:Operation with a nonempty q:procedure. Vocabulary and procedures remain editable.
For an action set x:Round x:directive x:execute ; x:action "benchmark" ; x:result q:ChosenResult .
Put the shared JSON action object in the body. The Host records the actual request and result at that resource.
For graph-only continuation set x:Round x:directive x:continue, clear x:action and x:result, and leave the body empty.
For stopping use x:stop under those same empty-field rules. Reflect is unavailable.
'''
MODES = {
    'transcript': ORDINARY + 'All accepted calls, results and notes remain in your transcript. Stage boundaries retain it.\n',
    'hybrid': ORDINARY + GEP + '''Ordinary calls retain their transcript within a working session.
A graph-only GEP continue submission is a checkpoint: save what you need in the graph, then the
Host starts fresh context from it without the preceding transcript. You may checkpoint voluntarily.
A stage boundary requires a checkpoint before the next stage is delivered. Do not place an external action
in a checkpoint. Ordinary calls do not automatically enter the graph. Keep evidence or artifact links you need.
''',
    'graph': GEP + '''Each accepted submission saves its graph and actual result, then starts fresh graph-only context.
The preceding transcript is omitted. No separate ordinary action frame is available.
''',
}


@dataclass
class Proposal:
    kind: str
    text: str
    revision: str
    action: object = None
    graph_submission: object = None
    note: str = ''


class Adapter:
    def __init__(self, condition, mechanics=False):
        self.condition = condition
        self.engine = StudyContext(Variant(True, True, False))
        graph = load(self.engine.graph)
        graph.set((Q.Purpose, RDFS.comment, Literal(stage_request(1, mechanics))))
        self.engine.graph = render(graph)
        self.history = []
        self.common = COMMON + '\nAdvertised actions:\n' + json.dumps(SCHEMAS, ensure_ascii=False)
        self.instructions = self.common + '\nContinuation contract:\n' + MODES[condition]
        if condition == 'transcript':
            self.history = [{'role': 'user', 'content': json.dumps({'stage': 1, 'request': stage_request(1, mechanics), 'workflow': [text for _, text in CLAUSES]})}]

    def revision(self):
        return hashlib.sha256(self.engine.graph.encode()).hexdigest()

    def messages(self):
        return self.engine.messages() if self.condition == 'graph' else (
            self.history[:] if self.condition == 'transcript' else [{'role': 'user', 'content': self.engine.graph}] + self.history)

    def propose(self, text):
        revision = self.revision()
        if self.condition == 'graph' or (self.condition == 'hybrid' and text.startswith('Edit:')):
            proposed = self.engine.propose(text)
            if self.condition == 'hybrid' and (proposed.action or proposed.directive != 'continue'):
                raise InvalidAction('Hybrid checkpoint must be graph-only continue')
            return Proposal('checkpoint' if self.condition == 'hybrid' else proposed.directive, text, revision,
                            proposed.action, proposed)
        header, marker, body = text.partition('\n---BOOTSTRAP-BODY---\n')
        if not marker or header not in {'Directive: execute', 'Directive: note', 'Directive: stop'}:
            raise InvalidAction('Expected ordinary action/note/stop frame')
        kind = header.split(': ')[1]
        if kind == 'stop' and body.strip():
            raise InvalidAction('Stop requires an empty body')
        return Proposal(kind, text, revision, parse_action(body) if kind == 'execute' else None, note=body if kind == 'note' else '')

    def reject(self, text, public_messages=None):
        message = 'Invalid submission. Follow the supplied continuation contract and action schema.'
        if self.condition == 'graph':
            self.engine.reject(text, message)
        else:
            self.history.extend(copy.deepcopy(public_messages) if public_messages is not None else [{'role': 'assistant', 'content': text}])
            self.history.append({'role': 'user', 'content': message})

    def accept(self, proposal, observation=None, public_messages=None):
        if proposal.revision != self.revision():
            raise InvalidAction('Graph changed since the model request')
        if proposal.graph_submission:
            view = None if proposal.action is None else View(json.dumps(observation, ensure_ascii=False), proposal.action.name, False)
            self.engine.accept(proposal.graph_submission, view)
            if self.condition == 'hybrid':
                self.history = []
        else:
            self.history.extend(copy.deepcopy(public_messages) if public_messages is not None else [{'role': 'assistant', 'content': proposal.text}])
            if observation is not None:
                value = {'request': {'name': proposal.action.name, 'arguments': proposal.action.arguments}, 'result': observation}
                self.history.append({'role': 'user', 'content': json.dumps(value, ensure_ascii=False)})

    def require_checkpoint(self):
        self.history.append({'role': 'user', 'content': 'Stage submitted. Before the next stage, commit a graph-only checkpoint containing what you need for fresh context. No environment action is accepted until that checkpoint succeeds.'})

    def observe_stage(self, stage, mechanics=False):
        content = json.dumps({'stage': stage, 'request': stage_request(stage, mechanics)})
        if self.condition == 'graph':
            self.engine._record_graph(str(X) + 'Input' + str(stage), {'request': None, 'observation': content, 'source': 'operator_stage_request', 'done': False})
        else:
            self.history.append({'role': 'user', 'content': content})

    def snapshot(self):
        return {'condition': self.condition, 'graph': self.engine.graph,
                'history': copy.deepcopy(self.history), 'engine': self.engine.snapshot()}
