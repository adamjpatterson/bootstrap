"""Offline design, protocol and checker gates. No network or model required."""
from copy import deepcopy
from dataclasses import asdict
import json
from pathlib import Path
import tempfile
import unittest
from packets import StudyContext,Variant,variants,audit,seed,CLAUSES,Q,X
from task import score,Documents,action_schemas
from bridge import Action,InvalidAction,View
from run import graph_changes,order
from bootstrap_graph.graph_presentation import load
from rdflib import RDF,Literal
from jsonschema import Draft7Validator

# Independently authored expected answer fixture; not generated from the answer key.
def correct_report():
    statuses=['supported','unresolved','contradicted','contradicted','contradicted','supported','supported','unresolved']
    docs=['D03','D04','D06','D05','D06','D06','D03','D08']
    return {'claims':[{'id':f'C{i+1}','status':status,'evidence':['D01',doc],'explanation':'Candidate and scope checked.'} for i,(status,doc) in enumerate(zip(statuses,docs))]}

def frame(action,destination='Result'):
    return f'Edit: set\nx:Round x:directive x:execute ; x:action "benchmark" ; x:result q:{destination} .\n---BOOTSTRAP-BODY---\n'+json.dumps(asdict(action))

class StudyTests(unittest.TestCase):
    def test_factor_independence_and_common_wording(self):
        result=audit();self.assertEqual(result['common_blocks'],1);self.assertEqual(result['workflow_wordings'],1)
        self.assertEqual({r['operation_count'] for r in result['variants']},{1,5})
        for structured in (False,True):
            group=[StudyContext(v) for v in variants() if v.structured==structured]
            self.assertEqual(len({c.graph for c in group}),1)

    def test_eight_condition_scripted_end_to_end_mechanics(self):
        for v in variants():
            c=StudyContext(v,True);backend=Documents(True)
            action=Action('read_document',{'id':'K01'});s=c.propose(frame(action))
            result,done,_=backend.execute(action);c.accept(s,View(json.dumps(result),action.name,done))
            report={'claims':[{'id':'K1','status':'supported','evidence':['K01'],'explanation':'Read the readiness record.'}]}
            action=Action('submit_report',report);s=c.propose(frame(action,'Final'))
            result,done,outcome=backend.execute(action);c.accept(s,View(json.dumps(result),action.name,done))
            self.assertTrue(done);self.assertTrue(outcome['success']);self.assertNotIn('success',result)

    def test_reflect_switch_does_not_change_review_clause(self):
        text='Edit: set\nx:Round x:directive x:reflect ; x:result q:SelfPrompt .\n---BOOTSTRAP-BODY---\nWhich claims still need evidence?'
        for structured in (False,True):
            for connected in (False,True):
                off=StudyContext(Variant(structured,connected,False));before=off.graph
                with self.assertRaises(InvalidAction):off.propose(text)
                self.assertEqual(off.graph,before)
                on=StudyContext(Variant(structured,connected,True));s=on.propose(text);on.accept(s,None)
                self.assertIn('pending_self_prompt',on.messages()[-1]['content'])
                self.assertEqual(graph_changes(before,s.memory)[0]['domain_added'],0)

    def test_real_domain_edges_separated_from_host_and_process(self):
        c=StudyContext(Variant(False,False,False));before=c.graph
        s=c.propose(frame(Action('catalog',{})).replace('\n---BOOTSTRAP-BODY---','\nq:Claim q:supportedBy q:Evidence .\nq:Orient q:uses q:Claim .\n---BOOTSTRAP-BODY---'))
        changes,added,removed=graph_changes(before,s.memory)
        self.assertEqual(changes['domain_added'],1);self.assertEqual(changes['process_added'],1)
        c.accept(s,View('catalog','catalog',False))
        self.assertEqual(graph_changes(s.memory,c.graph)[0]['domain_added'],0)
        repeated=c.propose('Edit: set\nq:Claim q:supportedBy q:Evidence .\nx:Round x:directive x:continue .\n---BOOTSTRAP-BODY---\n')
        self.assertEqual(graph_changes(c.graph,repeated.memory)[0]['domain_added'],0)
        self.assertEqual(graph_changes(c.graph,repeated.memory)[0]['domain_retained'],1)

    def test_checker_accepts_scoped_answer_and_rejects_tempting_errors(self):
        report=correct_report();self.assertTrue(score(report)['success'])
        for index,wrong in [(0,'contradicted'),(1,'supported'),(1,'contradicted'),(2,'supported'),(3,'supported'),(4,'supported'),(7,'supported')]:
            altered=deepcopy(report);altered['claims'][index]['status']=wrong
            self.assertFalse(score(altered)['success'])
        altered=deepcopy(report);altered['claims'][0]['evidence']=['D01','D07']
        self.assertFalse(score(altered)['success'])
        altered=deepcopy(report);altered['claims'][0]['evidence']=['D03']
        self.assertFalse(score(altered)['success'])

    def test_missing_duplicate_unknown_claims_and_unknown_citations(self):
        report=correct_report()
        for bad in [report['claims'][:-1],report['claims']+[report['claims'][0]]]:self.assertFalse(score({'claims':bad})['success'])
        altered=deepcopy(report);altered['claims'][0]['evidence'].append('SECRET')
        self.assertFalse(score(altered)['success'])
        altered=deepcopy(report);altered['claims'][0]['id']='C99'
        self.assertFalse(score(altered)['success'])

    def test_more_citations_not_automatically_wrong_or_a_better_score(self):
        report=correct_report();report['claims'][0]['evidence'].append('D04')
        result=score(report);self.assertTrue(result['success'])
        self.assertEqual(result['claims'][0]['citations_outside_expected_relevance'],['D04'])
        self.assertEqual(result['correct_statuses'],8)

    def test_backend_exposes_no_key_or_score_and_requires_read_sources(self):
        backend=Documents(True)
        output,done,key=backend.execute(Action('read_document',{'id':'../task.py'}))
        self.assertEqual(output,{'error':'Unknown document ID'})
        report={'claims':[{'id':'K1','status':'supported','evidence':['K01'],'explanation':'Claim'}]}
        output,done,key=backend.execute(Action('submit_report',report));self.assertTrue(done)
        self.assertFalse(key['success']);self.assertEqual(key['unread_citations'],['K01'])
        self.assertNotIn('success',output);self.assertNotIn('expected',json.dumps(output))

    def test_actions_schema_and_order(self):
        for a in action_schemas():Draft7Validator.check_schema(a['parameters'])
        for trial in range(3):
            rows=order(trial);self.assertEqual(len({v.name for v in rows}),8)
            for factor in ('structured','connected','reflect'):
                positions=[i+1 for i,v in enumerate(rows) if getattr(v,factor)]
                self.assertEqual(sum(positions),18)

if __name__=='__main__':unittest.main()
