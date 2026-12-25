"""Supplemental replay checks; not part of the experimental payload."""
import tempfile, unittest
from pathlib import Path
from rdflib import URIRef
from test_graph_candidate import Worker, Journal, graph, edits
from bootstrap_graph.graph_exchange import Exchange, TicketConflict, ContextConflict, materialize, X
from bootstrap_graph.graph_presentation import load, render
class Recovery(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.worker=Worker(self.temp.name);self.directory=Path(self.temp.name)/'ledger'
    def exchange(self,stable=False):return Exchange(self.directory,self.worker,Journal(),stable=stable)
    def test_lost_result_ack_recognized_under_both_presentations(self):
        for stable in [False,True]:
            with self.subTest(stable=stable),tempfile.TemporaryDirectory() as folder:
                worker=Worker(folder);original=worker.call;updates=0
                def call(action,arguments=None):
                    nonlocal updates
                    if action=='update_state':
                        updates+=1
                        if updates==2:worker.ack_failure=True
                    return original(action,arguments)
                worker.call=call
                ex=Exchange(Path(folder)/'ledger',worker,Journal(),stable=stable)
                with self.assertRaises(RuntimeError):ex.submit(graph(),'reason',worker.call('read_state')['revision'],submission_id='ticket',body='body')
                state,directive=Exchange(Path(folder)/'ledger',worker,Journal(),stable=stable).recover()
                self.assertEqual(directive,'continue');self.assertEqual(len(worker.calls),1)
                self.assertEqual(str(load(state['graph']).value(URIRef('urn:result:one'),X.executedCommand)),'body')
    def test_stable_ticket_binds_subject_order(self):
        ex=self.exchange(True);base=self.worker.call('read_state')['revision'];text=graph()
        ex.submit(text,'reason',base,submission_id='ticket',body='body')
        g=load(text);g.order.reverse();reordered=render(g)
        with self.assertRaises(TicketConflict):ex.submit(reordered,'reason',base,submission_id='ticket',body='body')
        self.assertEqual(len(self.worker.calls),1)
    def test_default_ticket_semantic_reordering_does_not_repeat(self):
        ex=self.exchange();base=self.worker.call('read_state')['revision'];text=graph()
        state,_=ex.submit(text,'reason',base,submission_id='ticket',body='body')
        g=load(text);g.order.reverse()
        again,_=ex.submit(render(g),'reason',base,submission_id='ticket',body='body')
        self.assertEqual(state['revision'],again['revision']);self.assertEqual(len(self.worker.calls),1)
    def test_late_ticket_cannot_rewind(self):
        ex=self.exchange();base=self.worker.call('read_state')['revision'];text=graph()
        state,_=ex.submit(text,'reason',base,submission_id='ticket',body='body')
        candidate=materialize(state,edits(set_turtle='<urn:bootstrap:Orient> <urn:bootstrap:procedure> "Updated." .'))
        ex.submit(candidate,'next',state['revision'],submission_id='second')
        with self.assertRaises(ContextConflict):ex.submit(text,'reason',base,submission_id='ticket',body='body')
        self.assertEqual(len(self.worker.calls),1)
if __name__=='__main__':unittest.main()
