"""Offline gates for the controlled follow-up; no provider calls."""
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from bridge import InvalidAction
from controlled import ControlledContext, WORKFLOW, seed, opening, schedule, make_env, evidence
from contexts import Q
from bootstrap_graph.graph_presentation import load

class ControlledTests(unittest.TestCase):
    def test_common_instructions_and_workflow_once(self):
        public={'policy':'same policy','actions':[]}
        contexts=[ControlledContext(c,public) for c in ('transcript','fixed','graph')]
        self.assertEqual(len({c.shared for c in contexts}),1)
        for c in contexts:
            self.assertEqual(sum(m['content'].count(WORKFLOW) for m in c.messages()),1)
            self.assertNotIn('What is your email',c.instructions)
            if c.condition!='graph':self.assertIn('exactly Directive: execute',c.instructions)

    def test_openings_differ_only_by_question(self):
        self.assertEqual(opening(True),opening(False)+' Is there anything else I can try?')

    def test_reflect_rejected_before_commit(self):
        c=ControlledContext('graph',{'policy':'','actions':[]});before=c.graph
        with self.assertRaises(InvalidAction):
            c.propose('Edit: set\nx:Round x:directive x:reflect ; x:result q:Question .\n---BOOTSTRAP-BODY---\nQuestion')
        self.assertEqual(c.graph,before)
        self.assertNotIn('reflect directive with',c.graph)
        self.assertEqual(len(list(load(seed()).objects(Q.Process,Q.entryPoint))),1)

    def test_schedule_is_complete_and_balanced(self):
        for phase,count in [('decisions',60),('episodes',30)]:
            rows=list(schedule(phase));self.assertEqual(len(rows),count);self.assertEqual(len(set(rows)),count)
            for condition in ('transcript','fixed','graph'):
                positions=[i%3 for i,row in enumerate(rows) if row[-1]==condition]
                self.assertLessEqual(max(positions.count(i) for i in range(3))-min(positions.count(i) for i in range(3)),1)

    @unittest.skipUnless(os.environ.get('TAU_BENCH_SOURCE'),'requires pinned upstream')
    def test_fixture_equivalence_and_no_customer_calls(self):
        sys.path.insert(0,os.environ['TAU_BENCH_SOURCE'])
        with patch('socket.socket.connect',side_effect=AssertionError('No network')):
            env=make_env(None,False);env.reset(4)
            rows=evidence(env,False,'authenticated');self.assertGreater(len(rows),3)
        for condition in ('transcript','fixed','graph'):
            c=ControlledContext(condition,{'policy':'','actions':[]});c.install_evidence(rows)
            if condition=='graph':
                from contexts import X
                from rdflib import URIRef
                g=load(c.graph)
                observed=[]
                for i in range(len(rows)-1):
                    target=URIRef(f'urn:tau:fixture:{i}')
                    observed.append(str(g.value(target,X.observation)))
                observed.append(str(g.value(URIRef('urn:tau:fixture:latest'),X.observation)))
            elif condition=='fixed':observed=[r['observation'] for r in c.memory['completed']['observations']]+[c.latest['observation']]
            else:observed=[json.loads(m['content'])['observation'] for m in c.history]
            self.assertEqual(observed,[r['observation'] for r in rows])

if __name__=='__main__':unittest.main()
