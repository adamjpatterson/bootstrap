"""Graph contracts at the actual SDK and saved-checkpoint boundaries."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from openai import OpenAI

from bootstrap_graph.graph_runtime import GraphRuntime, load_graph_resume
from bootstrap_graph.runtime import Journal, Limits, OpenAIModel
from test_graph_candidate import Worker
from test_graph_runtime import Model, frame, response
from bootstrap_graph.endpoints import resolve_base_url


class GraphBoundaryTests(unittest.TestCase):
    def test_actual_sdk_body_equals_durable_request(self):
        sent = []
        outputs = iter([frame('shell', 'printf exact'), frame()])
        def handle(request):
            self.assertEqual(str(request.url), 'https://provider.test/v1/responses')
            sent.append(json.loads(request.content))
            return httpx.Response(200, json={
                'id': 'resp_fixture', 'object': 'response', 'created_at': 0,
                'model': 'test-model', **response(next(outputs)),
            })
        credential = 'graph-boundary-private-credential'
        model = OpenAIModel('test-model', credential, reasoning_effort='medium',
                            base_url='https://provider.test/v1/')
        model.client.close()
        model.client = OpenAI(api_key=credential, base_url='https://provider.test/v1/',
            max_retries=0, http_client=httpx.Client(transport=httpx.MockTransport(handle)))
        self.addCleanup(model.client.close)
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            worker = Worker(home)
            journal = Journal(home/'records')
            runtime = GraphRuntime(model, worker, 'Fixed instructions', journal,
                Limits(max_cycles=4, min_call_interval=0, max_output_tokens=1234),
                instance_home=home, emit=lambda _: None)
            result = runtime.run()
            text = journal.path.read_text()
            events = [json.loads(line) for line in text.splitlines()]
            self.assertEqual(len(worker.calls), 1)
        self.assertEqual(result['reason'], 'model_requested_stop')
        self.assertEqual([event['request'] for event in events if event['event']=='api_request'], sent)
        self.assertEqual([event['call'] for event in events if event['event']=='api_response'], [1,2])
        for body in sent:
            self.assertNotIn('tools', body)
            self.assertNotIn('parallel_tool_calls', body)
            self.assertFalse(body['store'])
            self.assertEqual(body['include'], ['reasoning.encrypted_content'])
            self.assertEqual(body['reasoning'], {'effort':'medium'})
            self.assertEqual(body['max_output_tokens'],1234)
            self.assertEqual(len(body['input']),2)
            self.assertTrue(all(item['role']=='user' for item in body['input']))
        self.assertIn('exact result', sent[1]['input'][0]['content'])
        self.assertNotIn(credential,text)

    def test_saved_graph_pause_rejects_changed_execution_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            home=Path(directory); worker=Worker(home); journal=Journal(home/'records')
            journal.start(home)
            journal.event('configuration', model='test-model', base_url=resolve_base_url(),
                          local=True, worker_user=None)
            runtime=GraphRuntime(Model([frame('shell','once')]),worker,'Fixed',journal,
                Limits(max_cycles=4,max_calls=1,min_call_interval=0),instance_home=home)
            self.assertEqual(runtime.run()['reason'],'run_call_limit')
            self.assertEqual(load_graph_resume(journal.directory,worker,'test-model',True)['execution_policy'],
                             'graph_exchange_v1')
            for model,local,url in [('other',True,None),('test-model',False,None),
                                    ('test-model',True,'https://other.test/v1/')]:
                with self.subTest(model=model,local=local,url=url),self.assertRaises(ValueError):
                    load_graph_resume(journal.directory,worker,model,local,base_url=url)
            checkpoint=journal.directory/'checkpoint.json'
            saved=json.loads(checkpoint.read_text())
            for policy in ('fresh_context_on_commit','unknown'):
                checkpoint.write_text(json.dumps({**saved,'execution_policy':policy}))
                with self.assertRaises(ValueError):
                    load_graph_resume(journal.directory,worker,'test-model',True)
            self.assertEqual(len(worker.calls),1)

    def test_incomplete_response_does_not_commit_or_execute(self):
        with tempfile.TemporaryDirectory() as directory:
            home=Path(directory);worker=Worker(home);initial=worker.call('read_state')
            model=Model([lambda request:{**response(frame('shell','never')), 'status':'incomplete'}])
            result=GraphRuntime(model,worker,'Fixed',Journal(home/'records'),
                Limits(min_call_interval=0),instance_home=home).run()
            self.assertEqual(result['status'],'paused')
            self.assertEqual(worker.calls,[])
            self.assertEqual(worker.call('read_state')['revision'],initial['revision'])


class GraphMessageBoundaryTests(unittest.TestCase):
    from test_graph_runtime import GraphRuntimeTests as _Fixture
    setUp = _Fixture.setUp
    build = _Fixture.build

    def test_reply_reference_survives_runtime_restart_without_human_text(self):
        identifier='a'*32
        runtime,_,_=self.build([frame('request_message','Question?'),frame()],
            request=lambda *args:{'status':'answered','answer':'Private answer','message_id':identifier})
        self.assertEqual(runtime.run()['status'],'stopped')
        # Clear all model-authored content; only the Host's ID index supplies scope.
        from test_graph_candidate import SEED
        state=self.worker.call('read_state')
        self.worker.call('update_state',{'expected_revision':state['revision'],'graph_turtle':SEED,'reason':'prune'})
        import shutil
        moved=self.home.with_name(self.home.name+'-relocated')
        shutil.move(str(self.home),moved)
        self.addCleanup(shutil.rmtree,moved,True)
        self.home=moved
        self.worker.state_dir=moved/'state';self.worker.workspace=moved/'work'
        shutil.rmtree(moved/'records')
        sent=[]
        runtime,model,_=self.build([frame('send_message','Acknowledged',
            'x:Round x:replyTo "'+identifier+'" .'),frame()],send=sent.append)
        self.assertEqual(runtime.run()['status'],'stopped')
        self.assertEqual(sent,['Acknowledged'])
        self.assertNotIn('Private answer',model.requests[0]['input'][0]['content'])

    def test_unknown_and_other_instance_references_never_send(self):
        for identifier in ('b'*32,'not-an-id'):
            with self.subTest(identifier=identifier):
                sent=[]
                runtime,_,journal=self.build([frame('send_message','Never send',
                    'x:Round x:replyTo "'+identifier+'" .'),frame()],send=sent.append)
                runtime.run()
                self.assertEqual(sent,[])
                self.assertIn('proposal_rejected',journal.path.read_text())

    def test_acceptance_is_durable_before_display_and_display_failure_is_not_replayed(self):
        journal_holder=[]
        def display(text):
            events=[json.loads(line) for line in journal_holder[0].path.read_text().splitlines()]
            self.assertEqual(sum(e['event']=='message_sent' for e in events),1)
            raise BrokenPipeError('closed display')
        runtime,_,journal=self.build([frame('send_message','Visible update'),frame()],send=display)
        journal_holder.append(journal)
        self.assertEqual(runtime.run()['status'],'stopped')
        events=[json.loads(line) for line in journal.path.read_text().splitlines()]
        self.assertEqual(sum(e['event']=='message_sent' for e in events),1)
        self.assertTrue(any(e['event']=='message_output_unavailable' for e in events))

    def test_empty_answer_is_a_valid_identified_reply(self):
        runtime,_,journal=self.build([frame('request_message','Question?'),frame()],
            request=lambda *args:{'status':'answered','answer':''})
        runtime.run()
        reply=next(json.loads(line) for line in journal.path.read_text().splitlines()
                   if json.loads(line)['event']=='human_reply_received')
        self.assertEqual(reply['answer'],'')
        self.assertTrue(reply['message_id'])

    def test_timeout_and_unavailable_have_no_human_reply_identifier(self):
        for status in ('timeout','unavailable'):
            with self.subTest(status=status):
                runtime,_,journal=self.build([frame('request_message','Question?'),frame()],
                    request=lambda *args:{'status':status})
                runtime.run()
                events=[json.loads(line) for line in journal.path.read_text().splitlines()]
                self.assertFalse(any(e['event']=='human_reply_received' for e in events))
                result=next(e['result']['result'] for e in events if e['event']=='tool_result')
                self.assertEqual(result['status'],status)
                self.assertIsNone(result['message_id'])
