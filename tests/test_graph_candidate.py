"""Exact framing, RDF presentation, and persisted execution/recovery contracts."""
import json
import tempfile
import unittest
from pathlib import Path
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.compare import isomorphic
from bootstrap_graph.worker import state_action, save_state
from bootstrap_graph.graph_frame import parse_frame, response_text, EDIT_FIELDS, BOUNDARY
from bootstrap_graph.graph_presentation import load, render, apply_edits
from bootstrap_graph.graph_exchange import Exchange, X, ContextConflict, TicketConflict, RejectedProposal, materialize, fresh_input

Q=Namespace('urn:bootstrap:')
SEED='@prefix q: <urn:bootstrap:> . q:Process q:entryPoint q:Orient . q:Orient a q:Operation ; q:procedure "Inspect." .'

def edits(**values):
    result=dict.fromkeys(EDIT_FIELDS);result.update(values);return result

def graph(directive='execute',target='urn:result:one',action='shell'):
    g=Graph().parse(data=SEED,format='turtle')
    g.add((X.Round,X.directive,X[directive]))
    if directive=='execute':
        g.add((X.Round,X.action,Literal(action)))
        g.add((X.Round,X.result,URIRef(target)))
        if action=='read_file':g.add((X.Round,X.path,Literal('note.txt')))
    return g.serialize(format='turtle')

class Worker:
    def __init__(self,root):
        self.state_dir=Path(root)/'state';self.state_dir.mkdir()
        self.workspace=Path(root)/'work';self.workspace.mkdir()
        self.calls=[];self.failure=None;self.ack_failure=False
        save_state(self.state_dir,SEED,None,'initial')
    def call(self,action,arguments=None):
        if action=='shell':
            self.calls.append(arguments)
            if self.failure:raise self.failure
            return {'returncode':0,'stdout':'exact result\n','stderr':'','timed_out':False}
        result=state_action({'action':action,'arguments':arguments or {},'state_dir':str(self.state_dir)})
        if action=='update_state' and self.ack_failure:
            self.ack_failure=False;raise RuntimeError('lost acknowledgement')
        return result
class Journal:
    def __init__(self):self.events=[]
    def event(self,kind,**values):self.events.append((kind,values))

class Framing(unittest.TestCase):
    def test_exact_body_variants(self):
        for body in ['ls -la project/','\n  printf "é\\x"\n',"python <<'PY'\nprint(\"a'\\b\")\nPY\n",'\r\ntext\r\n',BOUNDARY+'\nsecond boundary remains\n']:
            with self.subTest(body=body):
                frame=parse_frame('Edit: set\n'+SEED+'\n'+BOUNDARY+'\n'+body)
                self.assertEqual(frame.body,body)
    def test_crlf_header(self):
        self.assertEqual(parse_frame('Edit: set\r\n'+SEED+'\r\n'+BOUNDARY+'\r\nbody\r\n').body,'body\r\n')
    def test_empty_body_eof(self):
        self.assertEqual(parse_frame('Edit: set\n'+SEED+'\n'+BOUNDARY).body,'')
    def test_marker_must_be_complete_line(self):
        for bad in [BOUNDARY+'x',' '+BOUNDARY]:
            with self.assertRaises(ValueError):parse_frame('Edit: set\n'+SEED+'\n'+bad+'\nbody')
    def test_bad_headers(self):
        for text in ['```text\nEdit: set','Edit: unknown\n','Edit: set', 'Edit: set\n'+BOUNDARY]:
            with self.assertRaises(ValueError):parse_frame(text)
    def test_atomic_patch_sections(self):
        f=parse_frame('Edit: patch\n<urn:a> <urn:p> "old" .\n---BOOTSTRAP-ADD---\n<urn:a> <urn:p> "new" .\n'+BOUNDARY+'\n')
        self.assertIn('"old"',f.edits['remove_turtle']);self.assertIn('"new"',f.edits['add_turtle'])
    def test_response_extraction(self):
        self.assertEqual(response_text({'output':[{'type':'reasoning'},{'type':'message','role':'assistant','content':[{'type':'output_text','text':'a'},{'type':'output_text','text':'b'}]}]}),'ab')
    def test_reject_response_shapes(self):
        for output in [[],[{'type':'function_call'}],[{'type':'message','role':'user'}],[{'type':'message','role':'assistant','content':[{'type':'refusal'}]}]]:
            with self.assertRaises(ValueError):response_text({'output':output})

class Presentation(unittest.TestCase):
    def state(self,text):return {'graph':text,'base_iri':'https://example.test/base/'}
    def test_named_order_and_new_append(self):
        s=self.state('@prefix t: <urn:t:> . t:z t:p "z" . t:a t:p "a" .')
        out=apply_edits(s,edits(set_turtle='@prefix t: <urn:t:> . t:z t:p "changed" . t:y t:p "new" . t:b t:p "last" .'),True)
        subjects=[str(x) for x in dict.fromkeys(s for s,p,o in load(out).order)]
        self.assertEqual(subjects,['urn:t:z','urn:t:a','urn:t:y','urn:t:b'])
    def test_unrelated_block_unchanged(self):
        original=render(load('<urn:z> <urn:p> "z" . <urn:a> <urn:p> "a" .'))
        out=apply_edits(self.state(original),edits(set_turtle='<urn:z> <urn:p> "new" .'),True)
        self.assertEqual(original[original.index('<urn:a>'):],out[out.index('<urn:a>'):])
    def test_full_replacement_controls_order(self):
        out=apply_edits(self.state(SEED),edits(graph_turtle='<urn:z> <urn:p> "z" . <urn:a> <urn:p> "a" .'),True)
        self.assertLess(out.index('<urn:z>'),out.index('<urn:a>'))
    def test_relative_iri(self):
        out=apply_edits(self.state(SEED),edits(add_turtle='<next> <urn:p> "new" .'),True)
        self.assertIn(URIRef('https://example.test/base/next'),set(load(out).subjects()))
    def test_remove_absent_atomic(self):
        s=self.state(SEED)
        with self.assertRaises(ValueError):apply_edits(s,edits(remove_turtle='<urn:missing> <urn:p> "absent" .',add_turtle='<urn:a> <urn:p> "new" .'),True)
        self.assertEqual(s['graph'],SEED)
    def test_anonymous_replacement_semantics(self):
        text='<urn:a> <urn:p> [ <urn:q> "anonymous" ] .'
        self.assertTrue(isomorphic(load(text),load(apply_edits(self.state(SEED),edits(graph_turtle=text),True))))
        with self.assertRaises(ValueError):apply_edits(self.state(text),edits(add_turtle='<urn:a> <urn:p> "extra" .'),True)
    def test_namespace_changes_do_not_rebind_existing(self):
        out=apply_edits(self.state('@prefix t: <urn:old:> . t:a t:p "old" .'),edits(add_turtle='@prefix t: <urn:new:> . t:b t:p "new" .'),True)
        self.assertIn((URIRef('urn:old:a'),URIRef('urn:old:p'),Literal('old')),load(out))
        self.assertIn((URIRef('urn:new:b'),URIRef('urn:new:p'),Literal('new')),load(out))

class Mechanics(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.worker=Worker(self.temp.name);self.journal=Journal();self.directory=Path(self.temp.name)/'ledger'
    def exchange(self,stable=False,fault=None):return Exchange(self.directory,self.worker,self.journal,fault,stable=stable)
    def submit(self,ex=None,body='printf exact',**options):
        state=self.worker.call('read_state')
        return (ex or self.exchange()).submit(graph(**options),'model frame',state['revision'],submission_id='ticket',body=body)
    def test_self_contained_result(self):
        body='  printf "quoted\\text"\n'
        state,directive=self.submit(body=body);g=load(state['graph']);target=URIRef('urn:result:one')
        self.assertEqual(directive,'continue');self.assertEqual(str(g.value(target,X.executedCommand)),body)
        self.assertEqual(str(g.value(target,X.stdout)),'exact result\n');self.assertEqual(int(g.value(target,X.exitCode)),0)
        self.assertEqual(g.value(X.Round,X.latestResult),target);self.assertIsNone(g.value(X.Round,X.action))
        self.assertEqual(self.worker.calls,[{'command':body}]);self.assertEqual(len(fresh_input(state)),2)
    def test_ticket_replay_and_changed_body(self):
        ex=self.exchange();base=self.worker.call('read_state')['revision'];text=graph()
        first,_=ex.submit(text,'reason',base,submission_id='ticket',body='first')
        again,_=ex.submit(text,'reason',base,submission_id='ticket',body='first')
        self.assertEqual(first['revision'],again['revision']);self.assertEqual(len(self.worker.calls),1)
        with self.assertRaises(TicketConflict):ex.submit(text,'reason',base,submission_id='ticket',body='changed')
    def test_invalid_envelope_no_effect(self):
        for body,options in [('',{}),('body',{'directive':'stop'}),('body',{'target':str(X.Round)}),('body',{'action':'unsupported'}),('body',{'action':'read_file'})]:
            with self.subTest(options=options):
                with self.assertRaises(RejectedProposal):self.submit(body=body,**options)
                self.assertEqual(self.worker.calls,[])
    def test_graph_only_stops(self):
        state,directive=self.submit(body='',directive='stop');self.assertEqual(directive,'stop');self.assertEqual(self.worker.calls,[])
    def test_consumed_action_not_reissued(self):
        ex=self.exchange();state,_=self.submit(ex)
        text=materialize(state,edits(set_turtle='<urn:bootstrap:Orient> <urn:bootstrap:procedure> "Assess." .'))
        ex.submit(text,'graph only',state['revision'],submission_id='second')
        self.assertEqual(len(self.worker.calls),1)
    def test_old_result_retained_when_latest_changes(self):
        ex=self.exchange();state,_=self.submit(ex)
        g=load(state['graph']);g.set((X.Round,X.directive,X.execute));g.set((X.Round,X.action,Literal('shell')));g.set((X.Round,X.result,URIRef('urn:result:two')))
        state,_=ex.submit(render(g),'second',state['revision'],submission_id='second',body='second')
        g=load(state['graph']);self.assertIsNotNone(g.value(URIRef('urn:result:one'),X.executedCommand))
        self.assertEqual(g.value(X.Round,X.latestResult),URIRef('urn:result:two'))
    def test_reused_destination_preserves_model_relationship(self):
        ex=self.exchange();state,_=self.submit(ex);g=load(state['graph']);target=URIRef('urn:result:one')
        g.add((target,Q.inquiry,Q.Question));g.set((X.Round,X.directive,X.execute));g.set((X.Round,X.action,Literal('shell')));g.set((X.Round,X.result,target))
        state,_=ex.submit(render(g),'second',state['revision'],submission_id='second',body='new command')
        g=load(state['graph']);self.assertEqual(g.value(target,Q.inquiry),Q.Question);self.assertEqual(list(g.objects(target,X.executedCommand)),[Literal('new command')])
    def test_stale_context(self):
        with self.assertRaises(ContextConflict):self.exchange().submit(graph(),'reason','not-current',submission_id='ticket',body='body')
        self.assertEqual(self.worker.calls,[])
    def test_lost_model_acknowledgement_pauses(self):
        ex=self.exchange();self.worker.ack_failure=True
        with self.assertRaises(RuntimeError):self.submit(ex)
        with self.assertRaises(RuntimeError):ex.recover()
        self.assertEqual(self.worker.calls,[])
    def test_recovery_boundaries(self):
        for phase in ['after_model_commit','before_execution','after_execution','before_result_commit','after_result_commit','after_completion']:
            with self.subTest(phase=phase),tempfile.TemporaryDirectory() as root:
                worker=Worker(root);journal=Journal()
                def fault(where):
                    if where==phase:raise KeyboardInterrupt('crash')
                ex=Exchange(Path(root)/'ledger',worker,journal,fault)
                with self.assertRaises(KeyboardInterrupt):ex.submit(graph(),'reason',worker.call('read_state')['revision'],submission_id='ticket',body='body')
                ex=Exchange(Path(root)/'ledger',worker,journal)
                state,directive=ex.recover()
                self.assertLessEqual(len(worker.calls),1)
                if phase in ['before_execution','after_execution']:self.assertEqual(directive,'uncertain')
                elif phase=='after_completion':self.assertEqual(directive,'idle')
                else:self.assertEqual(directive,'continue')
    def test_unknown_effect_not_invented(self):
        self.worker.failure=RuntimeError('unknown effect');state,directive=self.submit()
        g=load(state['graph']);self.assertEqual(directive,'uncertain');self.assertIsNone(g.value(URIRef('urn:result:one'),X.exitCode))
    def test_stable_order_across_host_delivery_and_restart(self):
        ex=self.exchange(True);state,_=self.submit(ex)
        subjects=list(dict.fromkeys(s for s,p,o in load(state['graph']).order))
        self.assertLess(subjects.index(X.Round),subjects.index(URIRef('urn:result:one')))
        text=materialize(state,edits(add_turtle='<urn:new> <urn:p> "last" .'),stable=True)
        new=Exchange(self.directory,self.worker,self.journal,stable=True)
        state,_=new.submit(text,'append',state['revision'],submission_id='second')
        self.assertEqual(list(dict.fromkeys(s for s,p,o in load(state['graph']).order))[-1],URIRef('urn:new'))

if __name__=='__main__':unittest.main()
