"""Eight graph conditions with audited independent treatment switches."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'tau-pilot'))
from rdflib import Literal, RDF, RDFS
from bootstrap_graph.graph_presentation import OrderedGraph,render,load
from contexts import Context,Q,X
from bridge import InvalidAction
from task import action_schemas,task_request

CLAUSES = (
 ('Orient','Identify the current task and pending work from retained information.'),
 ('Act','Choose and request one useful available action.'),
 ('Review','Assess the actual result, distinguishing evidence, assumptions and remaining uncertainty.'),
 ('Preserve','Retain consequential findings and the information needed for subsequent work.'),
 ('Finish','Submit a complete deliverable when the task is finished; otherwise continue useful work.'),
)
COMMON = '''Work on the task stated in the supplied editable graph, using only the advertised actions.
The graph contains your task, initial workflow and retained information. q:Process q:entryPoint
identifies its starting operation. The workflow is organizational guidance, not a Host-enforced path.
You may revise its procedures, vocabulary, relationships and retained information.
Assess actual observations and retain useful findings, evidence, decisions, qualifications, uncertainties and pending work.
Vocabulary remains open. No minimum link count or dummy edit is required.
Submit related edits and at most one action per response. No customer simulator, external files,
shell, internet browsing, native tools or hidden evaluation data are available to you.
Finish by using submit_report. A stop without a final report is incomplete.
'''
CONNECTIONS = 'When useful, represent findings, evidence, decisions and pending work as named resources connected by meaningful relationships.\n'
FRAME = '''Return one plain GEP frame. The first line must be exactly Edit: set, Edit: add,
Edit: remove, Edit: patch or Edit: replace. Follow it with Turtle edits, then
---BOOTSTRAP-BODY--- on its own line and the literal body. Do not use Markdown fences.
set replaces all values for each mentioned subject/predicate pair. patch contains remove
triples, then ---BOOTSTRAP-ADD--- on its own line, then add triples. Selective edits inherit
the supplied graph's prefixes and cannot use blank nodes. Preserve exactly one IRI entry
on q:Process q:entryPoint targeting a q:Operation with a nonempty q:procedure.
For an action, set x:Round x:directive x:execute ; x:action "benchmark" ; x:result q:ChosenResult .
The body must be exactly one JSON object with name and arguments matching an advertised action.
For graph-only continuation or stopping, select x:continue or x:stop, clear active x:action
and x:result, and leave the body empty. Only the saved graph is supplied in the next fresh
context. The Host records the actual request and result at your chosen resource, then
points x:Round x:latestResult to it and consumes the active action fields.
'''
REFLECT_ON = '''An optional reflect directive is also available: select x:Round x:directive x:reflect,
set one x:result IRI, clear x:action, and put your self-authored question or direction in
the literal body. No document action runs. The Host retains its model-authored provenance
and marks it pending for the next fresh context. Address a pending self-prompt before
choosing an action. Do not fabricate pendingReflection metadata; the Host consumes that
marker on the next accepted submission. This option is not required for general review.
'''
REFLECT_OFF = 'Only execute, continue and stop directives are available. No special self-prompt directive is available.\n'

@dataclass(frozen=True)
class Variant:
    structured: bool
    connected: bool
    reflect: bool

    @property
    def name(self):return f'A{int(self.structured)}B{int(self.connected)}C{int(self.reflect)}'


def variants():
    return [Variant(bool(a),bool(b),bool(c)) for a in range(2) for b in range(2) for c in range(2)]


def seed(variant,mechanics=False):
    g=OrderedGraph()
    for prefix,ns in [('q',Q),('x',X),('rdf',RDF),('rdfs',RDFS)]:g.bind(prefix,ns)
    for resource,kind,text in [
      (Q.Operation,RDFS.Class,'A model-interpreted workflow procedure.'),
      (Q.State,RDFS.Class,'Retained information available for subsequent work.'),
      (Q.entryPoint,RDF.Property,'The starting operation of the represented process.'),
      (Q.procedure,RDF.Property,'Instructions offered by an operation.'),
      (Q.next,RDF.Property,'A possible subsequent operation; not enforced by the Host.')]:
        g.add((resource,RDF.type,kind));g.add((resource,RDFS.comment,Literal(text)))
    g.add((Q.Process,Q.entryPoint,Q.Orient))
    clauses=CLAUSES if variant.structured else [('Orient',' '.join(text for _,text in CLAUSES))]
    for name,text in clauses:
        g.add((Q[name],RDF.type,Q.Operation));g.add((Q[name],Q.procedure,Literal(text)))
    if variant.structured:
        for first,second in [('Orient','Act'),('Act','Review'),('Review','Preserve'),('Preserve','Act'),('Preserve','Finish')]:
            g.add((Q[first],Q.next,Q[second]))
    g.add((Q.Purpose,RDF.type,Q.State));g.add((Q.Purpose,RDFS.comment,Literal(task_request(mechanics))))
    g.add((X.Round,X.directive,X['continue']))
    return render(g)


class StudyContext(Context):
    def __init__(self,variant,mechanics=False):
        self.variant=variant
        super().__init__('graph',{'policy':'','actions':[]},seed(variant,mechanics))
        self.common=COMMON+'\nAdvertised actions:\n'+json.dumps(action_schemas(),ensure_ascii=False)+'\n'+FRAME
        self.instructions=self.common+'\nOrganization guidance:\n'+(CONNECTIONS if variant.connected else '')+'\nSelf-prompt contract:\n'+(REFLECT_ON if variant.reflect else REFLECT_OFF)

    def propose(self,text):
        submission=super().propose(text)
        if submission.directive=='reflect' and not self.variant.reflect:raise InvalidAction('Reflect is unavailable')
        return submission


def audit(mechanics=False):
    rows=[];common=set()
    for variant in variants():
        context=StudyContext(variant,mechanics);g=load(context.graph)
        words=' '.join(str(g.value(Q[name],Q.procedure)) for name,_ in CLAUSES) if variant.structured else str(g.value(Q.Orient,Q.procedure))
        assert words==' '.join(text for _,text in CLAUSES)
        assert str(g.value(Q.Purpose,RDFS.comment))==task_request(mechanics)
        common.add(hashlib.sha256(context.common.encode()).hexdigest())
        rows.append({'variant':variant.name,'seed_triples':len(g),'operation_count':len(set(g.subjects(RDF.type,Q.Operation))),
                     'seed_sha256':hashlib.sha256(context.graph.encode()).hexdigest(),
                     'instructions_sha256':hashlib.sha256(context.instructions.encode()).hexdigest(),
                     'workflow_sha256':hashlib.sha256(words.encode()).hexdigest()})
    assert len(common)==1
    # B and C cannot change the seed. A cannot change fixed instructions.
    for a in (False,True):assert len({r['seed_sha256'] for r,v in zip(rows,variants()) if v.structured==a})==1
    for b in (False,True):
        for c in (False,True):assert len({r['instructions_sha256'] for r,v in zip(rows,variants()) if v.connected==b and v.reflect==c})==1
    return {'common_blocks':len(common),'workflow_wordings':len({r['workflow_sha256'] for r in rows}),'variants':rows}
