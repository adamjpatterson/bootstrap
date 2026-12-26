"""Graph-resident self-prompts: validation, atomic saves, recovery and fresh input."""
import json
import tempfile
import unittest
from pathlib import Path

import httpx
from openai import APIConnectionError
from rdflib import Graph, Literal, URIRef

from bootstrap_graph.graph_exchange import Exchange, RejectedProposal, TicketConflict, X, fresh_input, materialize
from bootstrap_graph.graph_presentation import load
from bootstrap_graph.graph_runtime import load_graph_resume
from bootstrap_graph.runtime import Limits
from test_graph_candidate import Journal, SEED, Worker, edits
import test_graph_runtime as runtime_fixtures
from test_graph_runtime import frame, response

TARGET = URIRef('urn:reflection:one')


def reflection(prompt, target=TARGET):
    return frame(body=prompt, directive='reflect', extra=f'x:Round x:result <{target}> .')


def candidate(state, prompt='What remains uncertain?', target=TARGET):
    return materialize(state, edits(set_turtle=f'@prefix x: <{X}> . x:Round x:directive x:reflect ; x:result <{target}> .'), prompt, True)


class ReflectionExchangeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.worker = Worker(self.temp.name)
        self.journal = Journal()
        self.directory = Path(self.temp.name)/'ledger'
        self.exchange = Exchange(self.directory, self.worker, self.journal, stable=True)

    def submit(self, prompt='What remains uncertain?', ticket='first'):
        state = self.worker.call('read_state')
        return self.exchange.submit(candidate(state, prompt), 'self-prompt', state['revision'], submission_id=ticket, body=prompt)

    def test_prompt_and_pending_marker_share_one_atomic_commit(self):
        before = self.worker.call('read_state')
        prompt = '\n  Consider "alternatives" and C:\\work\\new.\r\n\n'
        state, directive = self.submit(prompt)
        graph = load(state['graph'])
        self.assertEqual(directive, 'reflect')
        self.assertEqual(state['parent'], before['revision'])
        self.assertEqual(self.worker.calls, [])
        self.assertEqual(graph.value(TARGET, X.prompt), Literal(prompt))
        self.assertEqual(graph.value(TARGET, X.origin), X.Model)
        self.assertEqual(graph.value(TARGET, X.status), Literal('pending'))
        self.assertEqual(graph.value(X.Round, X.pendingReflection), TARGET)
        self.assertEqual(graph.value(X.Round, X.directive), X['continue'])
        self.assertIsNone(graph.value(X.Round, X.result))
        messages = fresh_input(state, True)
        self.assertEqual(len(messages), 2)
        receipt = json.loads(messages[1]['content'])
        self.assertEqual(receipt['reflection']['resource'], str(TARGET))
        self.assertNotIn(prompt, messages[1]['content'])
        self.assertEqual(receipt['reflection']['authored_by'], 'model')

    def test_invalid_prompts_and_mixed_action_fields_do_not_save(self):
        state = self.worker.call('read_state')
        good = candidate(state)
        for text, body in [(good, ''), (good, ' \n'), (good, 'bad\x00text'),
                (good + f'\n<{X.Round}> <{X.action}> "shell" .', 'Question?'),
                (good + f'\n<{X.Round}> <{X.path}> "file" .', 'Question?')]:
            with self.subTest(body=body), self.assertRaises(RejectedProposal):
                self.exchange.submit(text, 'test', state['revision'], submission_id='invalid', body=body)
        for target in (X.Round,):
            with self.assertRaises(ValueError):candidate(state, target=target)
        for extra in ('', 'x:result "not an IRI" ;', 'x:result <urn:a>, <urn:b> ;'):
            text = SEED + f'\n@prefix x: <{X}> . x:Round {extra} x:directive x:reflect .'
            with self.assertRaises(RejectedProposal):
                self.exchange.submit(text, 'test', state['revision'], submission_id='invalid', body='Question?')
        self.assertEqual(self.worker.call('read_state')['revision'], state['revision'])
        self.assertEqual(self.worker.calls, [])

    def test_replay_binds_the_exact_prompt_and_does_not_requeue(self):
        before = self.worker.call('read_state'); text = candidate(before)
        state, _ = self.submit()
        again, directive = self.exchange.submit(text, 'self-prompt', before['revision'], submission_id='first', body='What remains uncertain?')
        self.assertEqual(again['revision'], state['revision'])
        self.assertEqual(directive, 'reflect')
        with self.assertRaises(TicketConflict):
            self.exchange.submit(text, 'self-prompt', before['revision'], submission_id='first', body='Different question')

    def test_recovery_after_commit_preserves_pending_without_execution(self):
        def crash(phase):
            if phase == 'after_model_commit':raise RuntimeError('crash')
        self.exchange.fault = crash
        with self.assertRaises(RuntimeError):self.submit()
        recovered, directive = Exchange(self.directory,self.worker,self.journal,stable=True).recover()
        self.assertEqual(directive, 'reflect')
        self.assertIn('reflection', json.loads(fresh_input(recovered, True)[1]['content']))
        self.assertEqual(self.worker.calls, [])

    def test_accepted_response_consumes_focus_without_forcing_history(self):
        state, _ = self.submit()
        replacement = SEED + f'\n@prefix x: <{X}> . x:Round x:directive x:stop .'
        state, directive = self.exchange.submit(replacement,'prune',state['revision'],submission_id='next')
        graph = load(state['graph'])
        self.assertEqual(directive,'stop')
        self.assertNotIn(TARGET,set(graph.subjects()))
        self.assertNotIn('reflection',json.loads(fresh_input(state,True)[1]['content']))

    def test_reusing_an_action_result_keeps_domain_links_but_clears_outcome(self):
        state = self.worker.call('read_state')
        text = materialize(state, edits(set_turtle=f'@prefix x: <{X}> . x:Round x:directive x:execute ; x:action "shell" ; x:result <{TARGET}> . <{TARGET}> <urn:about> <urn:evidence> .'), 'printf checked', True)
        state, _ = self.exchange.submit(text,'action',state['revision'],submission_id='action',body='printf checked')
        state, _ = self.submit()
        graph = load(state['graph'])
        self.assertIsNone(graph.value(TARGET,X.executedCommand))
        self.assertIsNone(graph.value(TARGET,X.outcome))
        self.assertEqual(graph.value(TARGET,URIRef('urn:about')),URIRef('urn:evidence'))
        self.assertEqual(graph.value(TARGET,X.origin),X.Model)
        text = materialize(state, edits(set_turtle=f'@prefix x: <{X}> . x:Round x:directive x:execute ; x:action "shell" ; x:result <{TARGET}> .'), 'printf checked', True)
        state, _ = self.exchange.submit(text,'reuse',state['revision'],submission_id='reuse',body='printf checked')
        self.assertIsNone(load(state['graph']).value(TARGET,X.prompt))
        self.assertEqual(load(state['graph']).value(TARGET,X.origin),X.Host)

    def test_stale_submission_cannot_install_reflection(self):
        state = self.worker.call('read_state'); text = candidate(state)
        newer = self.worker.call('update_state',{'expected_revision':state['revision'],'graph_turtle':SEED,'reason':'outside revision'})
        from bootstrap_graph.graph_exchange import ContextConflict
        with self.assertRaises(ContextConflict):
            self.exchange.submit(text,'stale',state['revision'],submission_id='stale',body='What remains uncertain?')
        self.assertEqual(self.worker.call('read_state')['revision'],newer['revision'])
        self.assertNotIn('reflection',json.loads(fresh_input(self.worker.call('read_state'))[1]['content']))

    def test_cannot_invent_a_pending_marker_without_reflect(self):
        state = self.worker.call('read_state')
        text = SEED + f'\n@prefix x: <{X}> . x:Round x:directive x:stop ; x:pendingReflection <urn:fake> .'
        with self.assertRaises(RejectedProposal):
            self.exchange.submit(text,'invented marker',state['revision'],submission_id='fake')
        self.assertEqual(state['revision'],self.worker.call('read_state')['revision'])


class ReflectionRuntimeTests(unittest.TestCase):
    setUp = runtime_fixtures.GraphRuntimeTests.setUp
    build = runtime_fixtures.GraphRuntimeTests.build
    graph = runtime_fixtures.GraphRuntimeTests.graph

    def test_fresh_context_recognizes_self_prompt_and_continues_with_action(self):
        def answer(request):
            graph = load(request['input'][0]['content'])
            self.assertEqual(graph.value(TARGET,X.prompt),Literal('Which check should I run next?'))
            self.assertEqual(json.loads(request['input'][1]['content'])['reflection']['resource'],str(TARGET))
            self.assertEqual(len(request['input']),2)
            self.assertNotIn('tools',request)
            return response(frame('shell','printf checked'))
        runtime, model, journal = self.build([reflection('Which check should I run next?'),answer,frame()])
        self.assertEqual(runtime.run()['reason'],'model_requested_stop')
        self.assertEqual(len(self.worker.calls),1)
        self.assertEqual(self.graph().value(TARGET,X.status),Literal('presented'))
        self.assertNotIn('reflection',json.loads(model.requests[2]['input'][1]['content']))
        events=[json.loads(line) for line in journal.path.read_text().splitlines()]
        self.assertEqual(sum(e['event']=='reflection_pending' for e in events),1)
        self.assertEqual(sum(e['event']=='reflection_consumed' for e in events),1)
        self.assertTrue(next(e for e in events if e['event']=='cycle_finished')['continue_running'])

    def test_deliberate_repeated_reflections_can_reuse_a_resource(self):
        runtime,model,_=self.build([reflection('First?'),reflection('Second?'),frame()])
        self.assertEqual(runtime.run()['calls'],3)
        self.assertEqual(self.graph().value(TARGET,X.prompt),Literal('Second?'))
        first=json.loads(model.requests[1]['input'][1]['content'])['reflection']['execution']
        second=json.loads(model.requests[2]['input'][1]['content'])['reflection']['execution']
        self.assertNotEqual(first,second)
        self.assertIsNone(self.graph().value(X.Round,X.pendingReflection))

    def test_call_and_cycle_limit_resumes_preserve_pending_focus(self):
        for limits,reason in [(Limits(max_cycles=4,max_calls=1,min_call_interval=0),'run_call_limit'),
                              (Limits(max_cycles=1,max_calls=4,min_call_interval=0),'cycle_limit')]:
            with self.subTest(reason=reason):
                runtime,_,journal=self.build([reflection('Resume this question?')],limits)
                self.assertEqual(runtime.run()['reason'],reason)
                saved=load_graph_resume(journal.directory,self.worker,'test-model',True)
                runtime,model,_=self.build([frame()])
                self.assertEqual(runtime.run(saved)['reason'],'model_requested_stop')
                self.assertEqual(json.loads(model.requests[0]['input'][1]['content'])['reflection']['status'],'pending')

    def test_input_size_pause_keeps_pending_until_fresh_start(self):
        runtime,_,_=self.build([reflection('Keep the pending focus?')],Limits(max_cycles=1,max_calls=4,min_call_interval=0))
        runtime.run()
        runtime,model,_=self.build([],Limits(max_cycles=4,max_calls=4,min_call_interval=0,max_input_bytes=1))
        self.assertEqual(runtime.run()['reason'],'input_size_limit')
        self.assertEqual(model.requests,[])
        self.assertEqual(self.graph().value(TARGET,X.status),Literal('pending'))

    def test_malformed_pending_metadata_pauses_before_any_api_call(self):
        runtime,_,_=self.build([reflection('Keep this prompt?')],Limits(max_cycles=1,max_calls=4,min_call_interval=0))
        runtime.run(); state=self.worker.call('read_state'); graph=load(state['graph'])
        graph.set((TARGET,X.origin,X.Host))
        self.worker.call('update_state',{'expected_revision':state['revision'],'graph_turtle':graph.serialize(format='turtle'),'reason':'invalid pending origin'})
        runtime,model,_=self.build([])
        self.assertEqual(runtime.run()['reason'],'exchange_error')
        self.assertEqual(model.requests,[])

    def test_api_error_does_not_consume_pending_reflection(self):
        error=APIConnectionError(request=httpx.Request('POST','https://example.test'))
        runtime,_,_=self.build([reflection('Keep this question?'),error])
        self.assertEqual(runtime.run()['reason'],'api_error')
        self.assertEqual(self.graph().value(TARGET,X.status),Literal('pending'))
        runtime,model,_=self.build([frame()])
        runtime.run()
        self.assertIn('reflection',json.loads(model.requests[0]['input'][1]['content']))

    def test_invalid_response_retains_focus_until_a_submission_is_accepted(self):
        runtime,model,_=self.build([reflection('Still pending?'),'invalid frame',frame()])
        self.assertEqual(runtime.run()['reason'],'model_requested_stop')
        self.assertIn('reflection',json.loads(model.requests[2]['input'][1]['content']))
        self.assertEqual(self.graph().value(TARGET,X.status),Literal('presented'))

    def test_operator_pause_after_reflect_retains_focus(self):
        stopped=[False]
        runtime,model,journal=self.build([reflection('Return here?')],should_stop=lambda:stopped[0])
        runtime.exchange.fault=lambda phase:stopped.__setitem__(0,True) if phase=='after_completion' else None
        self.assertEqual(runtime.run()['reason'],'operator_stop')
        saved=load_graph_resume(journal.directory,self.worker,'test-model',True)
        runtime,model,_=self.build([frame()])
        runtime.run(saved)
        self.assertIn('reflection',json.loads(model.requests[0]['input'][1]['content']))


if __name__=='__main__':unittest.main()
