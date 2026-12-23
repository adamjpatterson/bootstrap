"""A durable graph save activates its next revision only in fresh context."""
import json
import tempfile
import unittest
from pathlib import Path
from bootstrap_graph.endpoints import resolve_base_url
from bootstrap_graph.runtime import Runtime,Journal,Limits,load_resume,EXECUTION_POLICY
from test_runtime import MemoryExecutor,ScriptedModel,response,tool,finish


def save(text='revised graph',identifier='save'):
    return tool('update_state',{'graph_turtle':text,'reason':'Retain next work'},identifier)


class CommitCycleTests(unittest.TestCase):
    def play(self,outputs,executor=None,limits=None,should_stop=None):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        journal=Journal(Path(folder.name)/'records')
        journal.event('configuration',model='test-model',base_url=resolve_base_url(),local=True,worker_user=None)
        model=ScriptedModel(outputs);executor=executor or MemoryExecutor()
        runtime=Runtime(model,executor,'Operator instructions',journal,
                        limits or Limits(max_cycles=2,min_call_interval=0),emit=lambda _:None,should_stop=should_stop)
        result=runtime.run()
        events=[json.loads(line) for line in journal.path.read_text().splitlines()]
        return result,model,executor,journal,events

    def test_save_immediately_starts_fresh_context_with_a_receipt(self):
        result,model,_,_,events=self.play([
            response(tool('shell',{'command':'inspect'})),response(save()),response(finish(False))])
        self.assertEqual(result['reason'],'model_requested_stop')
        self.assertEqual(result['cycles'],2)
        fresh=model.requests[2]
        self.assertEqual(fresh[0],{'role':'user','content':'revised graph'})
        self.assertEqual(json.loads(fresh[1]['content']),{'type':'graph_revision','revision':'r1','status':'saved','reason':'Retain next work'})
        self.assertEqual(len(fresh),2)
        self.assertNotIn('TRANSIENT_TOOL_RESULT',json.dumps(fresh))
        boundary=next(e for e in events if e['event']=='cycle_finished')
        self.assertEqual(boundary['cause'],'graph_commit')

    def test_failed_save_stays_in_context_until_a_repair_commits(self):
        class Flaky(MemoryExecutor):
            failed=False
            def call(inner,name,args=None):
                if name=='update_state' and not inner.failed:
                    inner.failed=True
                    raise ValueError('Malformed Turtle fixture')
                return super().call(name,args)
        result,model,_,_,_=self.play([response(save('bad')),response(save()),response(finish(False))],Flaky())
        self.assertIn('Malformed Turtle fixture',json.dumps(model.requests[1]))
        self.assertEqual(model.requests[1][0]['content'],'initial graph')
        self.assertNotIn('Malformed Turtle fixture',json.dumps(model.requests[2]))
        self.assertEqual(result['cycles'],2)

    def test_tools_after_a_successful_save_never_execute(self):
        result,model,executor,_,events=self.play([
            response(save(),tool('shell',{'command':'must not run'},'late'),save('must not replace','second'),finish(False)),
            response(finish(False))])
        self.assertEqual(executor.shell_calls,0)
        self.assertEqual(executor.state['graph'],'revised graph')
        skipped=[e for e in events if e['event']=='tool_result' and not e['result']['ok']]
        self.assertEqual(len(skipped),3)
        self.assertTrue(all('already ended' in e['result']['error'] for e in skipped))
        self.assertEqual(result['calls'],2)
        self.assertFalse(any(item.get('type')=='function_call' for item in model.requests[1]))

    def test_tools_before_the_save_run_but_their_results_do_not_cross(self):
        _,model,executor,_,_=self.play([response(tool('shell',{'command':'inspect'},'early'),save()),response(finish(False))])
        self.assertEqual(executor.shell_calls,1)
        self.assertNotIn('TRANSIENT_TOOL_RESULT',json.dumps(model.requests[1]))

    def test_reflection_cannot_be_queued_alongside_a_save(self):
        reflection=tool('reflect',{'prompt':'OLD_PROMPT','role':'user'},'reflection')
        for batch in [(reflection,save()),(save(),reflection)]:
            with self.subTest(order=[item['name'] for item in batch]):
                _,model,_,_,events=self.play([response(*batch),response(finish(False))])
                self.assertFalse(any(e['event']=='reflection_queued' for e in events))
                self.assertNotIn('OLD_PROMPT',json.dumps(model.requests[1]))

    def test_budget_pause_after_commit_contains_only_fresh_context_and_resumes(self):
        result,model,executor,journal,_=self.play([response(save())],limits=Limits(max_cycles=2,max_calls=1,min_call_interval=0))
        self.assertEqual(result['reason'],'run_call_limit')
        self.assertEqual(len(model.requests),1)
        checkpoint=json.loads((journal.directory/'checkpoint.json').read_text())
        self.assertEqual(checkpoint['execution_policy'],EXECUTION_POLICY)
        self.assertEqual(checkpoint['messages'][0]['content'],'revised graph')
        self.assertFalse(any(item.get('type')=='function_call' for item in checkpoint['messages']))
        resumed=load_resume(journal.directory,executor,'test-model',True)
        next_model=ScriptedModel([response(finish(False))]);next_journal=Journal(journal.directory.parent/'resumed')
        Runtime(next_model,executor,'unused',next_journal,Limits(min_call_interval=0),emit=lambda _:None).run(resume=resumed)
        self.assertEqual(next_model.requests[0],checkpoint['messages'])

    def test_cycle_limit_removes_the_precommit_transcript_from_checkpoint(self):
        result,_,executor,journal,_=self.play([response(save())],limits=Limits(max_cycles=1,min_call_interval=0))
        self.assertEqual(result['reason'],'cycle_limit')
        checkpoint=json.loads((journal.directory/'checkpoint.json').read_text())
        self.assertEqual(checkpoint['status'],'between_cycles')
        self.assertEqual(checkpoint['messages'],[])
        self.assertEqual(executor.state['graph'],'revised graph')

    def test_operator_stop_after_save_pauses_new_context(self):
        executor=MemoryExecutor()
        result,_,_,journal,_=self.play([response(save())],executor,should_stop=lambda:executor.state['revision']=='r1')
        self.assertEqual(result['reason'],'operator_stop')
        checkpoint=json.loads((journal.directory/'checkpoint.json').read_text())
        self.assertEqual(checkpoint['messages'][0]['content'],'revised graph')

    def test_retention_warning_is_a_successful_commit_and_reaches_receipt(self):
        class Warning(MemoryExecutor):
            def call(inner,name,args=None):
                result=super().call(name,args)
                if name=='update_state':result['retention_warning']='Cleanup fixture warning'
                return result
        result,model,_,_,_=self.play([response(save()),response(finish(False))],Warning())
        self.assertEqual(result['reason'],'model_requested_stop')
        self.assertEqual(json.loads(model.requests[1][1]['content'])['retention_warning'],'Cleanup fixture warning')

    def test_old_policy_pause_is_not_resumed_with_new_semantics(self):
        _,_,executor,journal,_=self.play([response(tool('shell',{'command':'inspect'}))],limits=Limits(max_calls_per_cycle=1,min_call_interval=0))
        path=journal.directory/'checkpoint.json';checkpoint=json.loads(path.read_text());checkpoint.pop('execution_policy');path.write_text(json.dumps(checkpoint))
        with self.assertRaisesRegex(ValueError,'older cycle semantics'):
            load_resume(journal.directory,executor,'test-model',True)

    def test_changed_revision_observed_by_a_read_starts_fresh_context(self):
        class External(MemoryExecutor):
            reads=0
            def call(inner,name,args=None):
                if name=='read_state':
                    inner.reads+=1
                    if inner.reads==2:inner.state={'revision':'external','graph':'external graph'}
                return super().call(name,args)
        result,model,_,_,events=self.play([response(tool('read_state',{})),response(finish(False))],External())
        self.assertEqual(result['cycles'],2)
        self.assertEqual(model.requests[1][0]['content'],'external graph')
        self.assertEqual(json.loads(model.requests[1][1]['content'])['status'],'reloaded')
        self.assertEqual(next(e for e in events if e['event']=='cycle_finished')['cause'],'graph_changed')

    def test_lost_acknowledgement_after_commit_recovers_fresh_graph(self):
        class Lost(MemoryExecutor):
            def call(inner,name,args=None):
                result=super().call(name,args)
                if name=='update_state':raise RuntimeError('Acknowledgement lost')
                return result
        result,model,executor,_,events=self.play([response(save(),tool('shell',{'command':'must not run'},'late')),response(finish(False))],Lost())
        self.assertEqual(result['reason'],'model_requested_stop')
        self.assertEqual(executor.shell_calls,0)
        self.assertEqual(model.requests[1][0]['content'],'revised graph')
        self.assertTrue(json.loads(model.requests[1][1]['content'])['save_error'])
        self.assertTrue(any(e['event']=='tool_result' and not e['result']['ok'] for e in events))

    def test_unverifiable_save_pauses_without_any_further_execution(self):
        class Unavailable(MemoryExecutor):
            uncertain=False
            def call(inner,name,args=None):
                if inner.uncertain:raise RuntimeError('Worker unavailable')
                if name=='update_state':inner.uncertain=True;raise RuntimeError('Worker unavailable')
                return super().call(name,args)
        result,model,executor,journal,_=self.play([response(save(),tool('shell',{'command':'must not run'},'late'))],Unavailable())
        self.assertEqual(result['reason'],'uncertain_graph_commit')
        self.assertEqual(len(model.requests),1)
        self.assertEqual(executor.shell_calls,0)
        with self.assertRaisesRegex(ValueError,'cannot be resumed'):
            load_resume(journal.directory,executor,'test-model',True)
