"""Control-panel integration and fresh-context interaction contracts, without paid calls."""
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from unittest.mock import patch

from test_runtime import RequestModel

from bootstrap_graph.cli import main
from bootstrap_graph.interaction import Interaction
from bootstrap_graph.runtime import Journal, Limits, Runtime, load_resume
from bootstrap_graph.web import Panel, PanelServer, graph_error_page
from bootstrap_graph.viewer import render
from test_runtime import MemoryExecutor, ScriptedModel, response, tool, finish


def wait_for(predicate, seconds=5):
    deadline = time.monotonic()+seconds
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(.01)
    raise AssertionError('Timed out waiting for condition')


class InteractionTests(unittest.TestCase):
    def test_questions_match_ids_and_preserve_literal_answers(self):
        channel = Interaction()
        result = []
        thread = threading.Thread(target=lambda: result.append(channel.ask('Question?', 0)))
        thread.start()
        try:
            wait_for(lambda: channel.pending is not None)
            with self.assertRaises(ValueError):
                channel.answer('stale', 'wrong')
            channel.answer(channel.pending['id'], 'hello\n<script>literal</script>')
            thread.join(2)
            self.assertEqual(result, [{'status': 'answered', 'answer': 'hello\n<script>literal</script>'}])
            self.assertIsNone(channel.pending)
        finally:
            channel.stop(); thread.join(2)

    def test_timeout_typing_and_stop_unblock_question(self):
        channel = Interaction()
        self.assertEqual(channel.ask('Question?', .01), {'status': 'timeout', 'answer': None})
        result = []
        thread = threading.Thread(target=lambda: result.append(channel.ask('Wait?', .03)))
        thread.start()
        try:
            wait_for(lambda: channel.pending is not None)
            channel.answer(channel.pending['id'], typing=True)
            time.sleep(.05)
            self.assertTrue(thread.is_alive())
            channel.stop(); thread.join(2)
            self.assertEqual(result, [{'status': 'unavailable', 'answer': None}])
        finally:
            channel.stop(); thread.join(2)

    def test_message_delivery_status_and_bounded_snapshot(self):
        channel = Interaction()
        message = channel.enqueue('Remember this')
        self.assertEqual(channel.snapshot()['conversation'][0]['status'], 'queued')
        self.assertEqual(channel.drain()[0]['id'], message['id'])
        channel.observe({'event':'human_message_delivered','message_id':message['id']})
        self.assertEqual(channel.snapshot()['conversation'][0]['status'], 'delivered')
        snapshot = channel.snapshot()
        snapshot['conversation'][0]['text'] = 'changed'
        self.assertEqual(channel.snapshot()['conversation'][0]['text'], 'Remember this')
        self.assertEqual(channel.snapshot(after=channel.sequence)['events'], [])
        self.assertEqual(channel.drain(), [])
        with self.assertRaises(ValueError):
            channel.enqueue(' ')

    def test_input_enters_after_tool_results_and_is_not_automatically_retained(self):
        channel = Interaction()
        executor = MemoryExecutor()
        class Model(ScriptedModel):
            def respond(self, *args):
                if not self.requests:
                    channel.enqueue('New information')
                return super().respond(*args)
        model = Model([response(tool('shell', {'command':'one'})), response(finish(False))])
        with tempfile.TemporaryDirectory() as temp:
            result = Runtime(model, executor, 'fixed', Journal(Path(temp)/'records'),
                             Limits(min_call_interval=0), inbox=channel.drain,
                             emit=lambda _:None).run()
        self.assertEqual(result['reason'], 'model_requested_stop')
        inputs = model.requests[1]
        self.assertEqual(inputs[-2]['type'], 'function_call_output')
        self.assertEqual(inputs[-1]['role'],'user')
        self.assertEqual(json.loads(inputs[-1]['content'])['message'],'New information')
        self.assertEqual(executor.state['graph'], 'initial graph')

    def test_message_queued_during_spacing_reaches_the_upcoming_request(self):
        channel=Interaction()
        model=ScriptedModel([response(tool('read_state',{})),response(finish(False))])
        with tempfile.TemporaryDirectory() as temp:
            Runtime(model,MemoryExecutor(),'fixed',Journal(Path(temp)/'records'),
                    Limits(min_call_interval=10),inbox=channel.drain,
                    sleep=lambda _:channel.enqueue('Arrived during spacing'),emit=lambda _:None).run()
        self.assertEqual(json.loads(model.requests[1][-1]['content'])['message'],'Arrived during spacing')

    def test_fresh_cycle_does_not_automatically_retain_a_human_message(self):
        channel=Interaction();channel.enqueue('Transient human input')
        model=ScriptedModel([response(finish(True)),response(finish(False))])
        with tempfile.TemporaryDirectory() as temp:
            Runtime(model,MemoryExecutor(),'fixed',Journal(Path(temp)/'records'),
                    Limits(max_cycles=2,min_call_interval=0),inbox=channel.drain,
                    emit=lambda _:None).run()
        self.assertEqual(json.loads(model.requests[0][-1]['content'])['message'],'Transient human input')
        self.assertEqual(model.requests[1],[{'role':'user','content':'initial graph'}])

    def test_queued_input_does_not_change_retry_payload(self):
        import httpx
        from openai import APIConnectionError
        from bootstrap_graph.retries import RetryPolicy
        channel = Interaction()
        class Model(ScriptedModel):
            def respond(self, *args):
                if not self.requests:
                    channel.enqueue('Arrived during the failed request')
                return super().respond(*args)
        model = Model([APIConnectionError(request=httpx.Request('POST','https://example.test')),
                       response(tool('read_state',{})),response(finish(False))])
        with tempfile.TemporaryDirectory() as temp:
            result = Runtime(model,MemoryExecutor(),'fixed',Journal(Path(temp)/'records'),
                             Limits(min_call_interval=0),inbox=channel.drain,
                             retry_policy=RetryPolicy(api_retries=1),sleep=lambda _:None,
                             emit=lambda _:None).run()
        self.assertEqual(result['reason'],'model_requested_stop')
        self.assertEqual(model.requests[0],model.requests[1])
        self.assertEqual(json.loads(model.requests[2][-1]['content'])['message'],'Arrived during the failed request')

    def test_stop_preserves_completed_tool_and_resumes_without_replay(self):
        channel = Interaction()
        executor = MemoryExecutor(); executor.worker_user = None
        class Model(ScriptedModel):
            def respond(self, *args):
                channel.stop()
                return super().respond(*args)
        model = Model([response(tool('shell', {'command':'once'}))])
        with tempfile.TemporaryDirectory() as temp:
            journal = Journal(Path(temp)/'records')
            from bootstrap_graph.endpoints import DEFAULT_BASE_URL
            journal.event('configuration', model='test',local=True,worker_user=None,base_url=DEFAULT_BASE_URL)
            result = Runtime(model,executor,'fixed',journal,Limits(min_call_interval=0),
                             should_stop=channel.stopping.is_set,emit=lambda _:None).run()
            self.assertEqual(result['reason'], 'operator_stop')
            loaded = load_resume(journal.directory,executor,'test',True,base_url=DEFAULT_BASE_URL)
            following = Runtime(ScriptedModel([response(finish(False))]),executor,'fixed',
                                Journal(Path(temp)/'next'),Limits(min_call_interval=0),emit=lambda _:None).run(loaded)
            self.assertEqual(following['reason'], 'model_requested_stop')
        self.assertEqual(executor.shell_calls,1)

    def test_stop_during_spacing_prevents_another_api_call(self):
        channel=Interaction()
        model=ScriptedModel([response(tool('read_state', {}))])
        with tempfile.TemporaryDirectory() as temp:
            runtime=Runtime(model,MemoryExecutor(),'fixed',Journal(Path(temp)/'records'),
                            Limits(min_call_interval=10),sleep=lambda _:channel.stop(),
                            should_stop=channel.stopping.is_set,emit=lambda _:None)
            result=runtime.run()
        self.assertEqual(result['reason'],'operator_stop')
        self.assertEqual(result['calls'],1)


@unittest.skipIf(os.geteuid()==0,'Local mode refuses root')
class WebTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.panel=Panel(Path(self.temp.name)/'instance',local=True)
        self.server=PanelServer(self.panel)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.close)

    def close(self):
        self.panel.channel.stop()
        if self.panel.thread:
            self.panel.thread.join(5)
        self.server.shutdown();self.server.server_close();self.thread.join(2)

    def request(self,path='',data=None,headers=None):
        hdr={'X-Bootstrap-Token':self.server.token}
        if headers:
            hdr.update(headers)
        content=json.dumps(data).encode() if data is not None else None
        request=Request(self.server.url+path,data=content,headers=hdr)
        try:
            with urlopen(request,timeout=5) as result:
                return result.read(),result.headers
        except HTTPError as error:
            error.close()
            raise

    def post(self,path,data):
        return json.loads(self.request('api/'+path,data)[0])

    def test_assets_loopback_tokens_and_cross_origin_rejection(self):
        body,headers=self.request()
        self.assertIn(b'Bootstrap Graph',body)
        self.assertEqual(self.server.server_address[0],'127.0.0.1')
        self.assertEqual(headers['Cache-Control'],'no-store')
        self.assertIn(b'function refreshGraph',self.request('app.js')[0])
        asset,headers=self.request('activity-table.js')
        self.assertIn(b'class ActivityTable',asset)
        self.assertIn('text/javascript',headers['Content-Type'])
        for hdr in ({'X-Bootstrap-Token':'wrong'},{'Origin':'https://other.test'}, {'Host':'evil.test'}):
            with self.subTest(hdr=hdr),self.assertRaises(HTTPError) as caught:
                self.request('api/init',{},hdr)
            caught.exception.close()
        with self.assertRaises(HTTPError) as caught:
            urlopen(self.server.origin+'/api/status')
        caught.exception.close()

    def test_init_config_conflicts_and_worker_graph_preview(self):
        self.post('init',{'purpose':'Synthetic control panel check'})
        self.assertFalse((self.panel.home/'state/current').exists())
        graph,headers=self.request('api/graph')
        self.assertIn(b'Synthetic control panel check',graph)
        self.assertEqual(headers['Content-Type'],'text/html; charset=utf-8')
        configuration=json.loads(self.request('api/config')[0])
        saved=self.post('config',{'text':'model="test"\n[limits]\nmin_call_interval=0\n', 'digest':configuration['digest']})
        self.assertEqual(saved['digest'],self.panel.configuration()['digest'])
        with self.assertRaises(HTTPError):
            self.post('config',{'text':'model="other"','digest':configuration['digest']})
        with self.assertRaises(HTTPError):
            self.post('config',{'text':'unknown=1','digest':self.panel.configuration()['digest']})
        self.assertIn('model="test"',self.panel.configuration()['text'])

    def test_real_host_run_human_answer_logs_and_message_delivery(self):
        self.post('init',{})
        self.panel.save_configuration('model="test"\n[limits]\nmin_call_interval=0\n',self.panel.configuration()['digest'])
        self.post('message',{'text':'Hello from browser'})
        model=ScriptedModel([response(tool('ask_human',{'question':'Which fixture?'})),response(finish(False))])
        with patch.dict(os.environ,{'OPENAI_API_KEY':'dummy-secret'}),patch('bootstrap_graph.cli.OpenAIModel',return_value=model):
            self.post('start',{})
            wait_for(lambda:self.panel.channel.pending is not None)
            with self.assertRaises(HTTPError):
                self.post('select',{'home':str(Path(self.temp.name)/'other')})
            with self.assertRaises(HTTPError):
                self.post('config',{'text':'model="changed"','digest':self.panel.configuration()['digest']})
            pending=self.panel.channel.snapshot()['pending']
            self.post('answer',{'id':pending['id'],'text':'Fixture A'})
            self.panel.thread.join(5)
        self.assertEqual(self.panel.exit_code,0)
        self.assertEqual(self.panel.channel.result['reason'],'model_requested_stop')
        self.assertEqual(json.loads(model.requests[0][-1]['content'])['message'],'Hello from browser')
        tool_output=next(i for i in model.requests[1] if i.get('type')=='function_call_output')
        self.assertEqual(json.loads(tool_output['output'])['result'],{'status':'answered','answer':'Fixture A'})
        records=json.loads(self.request('api/records')[0])
        self.assertEqual(records[0]['status'], 'stopped')
        self.assertIsInstance(records[0]['created_at'], (int, float))
        from urllib.parse import quote
        events=json.loads(self.request('api/events?record='+quote(records[0]['path']))[0])
        self.assertTrue(any(e['event']=='human_message_delivered' for e in events))
        self.assertNotIn('dummy-secret',json.dumps(events))
        self.assertTrue(self.panel.state()['revision'])
        with self.assertRaises(HTTPError):
            self.request('api/events?record=/etc/passwd')

    def test_legacy_graph_error_is_readable_and_does_not_migrate_state(self):
        self.panel.initialize()
        state=self.panel.home/'state'
        revision=state/'revisions/old'
        revision.mkdir(parents=True)
        (revision/'metadata.json').write_text('{"revision":"old","parent":null}')
        (revision/'graph.ttl').write_text((self.panel.home/'initial-graph.ttl').read_text())
        (revision/'bootstrap.md').write_text('Historical bootstrap')
        (state/'current').symlink_to('revisions/old')
        before={p.name:p.read_bytes() for p in revision.iterdir()}
        try:
            urlopen(self.server.url+'api/graph',timeout=5)
            self.fail('Legacy graph should report an error')
        except HTTPError as error:
            with error:
                body=error.read().decode()
                self.assertIn('text/html',error.headers['Content-Type'])
                self.assertEqual(error.code,400)
        self.assertIn('Graph unavailable',body)
        self.assertIn('older state format',body)
        self.assertIn('directory tree',body)
        self.assertIn('New instance',body)
        self.assertNotIn('{"error":',body)
        self.assertEqual({p.name:p.read_bytes() for p in revision.iterdir()},before)
        self.assertEqual((state/'current').resolve(),revision)

    def test_saved_graph_revision_is_available_to_the_panel(self):
        self.panel.initialize()
        self.panel.save_configuration('model="test"\n[limits]\nmin_call_interval=0\n',self.panel.configuration()['digest'])
        class Model(RequestModel):
            count=0
            def respond(inner,instructions,messages,tools,max_output_tokens):
                inner.count+=1
                if inner.count==1:
                    return response(tool('read_state',{}))
                if inner.count==2:
                    state=json.loads(messages[-1]['output'])['result']
                    return response(tool('update_state',{'expected_revision':state['revision'],
                        'add_turtle':'<urn:fixture:new> <urn:fixture:label> "Added by test" .',
                        'remove_turtle':None,'graph_turtle':None,'reason':'Synthetic graph update'}))
                return response(finish(False))
        with patch.dict(os.environ,{'OPENAI_API_KEY':'dummy'}),patch('bootstrap_graph.cli.OpenAIModel',return_value=Model()):
            self.post('start',{})
            self.panel.thread.join(5)
        self.assertEqual(self.panel.exit_code,0)
        state=self.panel.state()
        self.assertIn('Added by test',state['graph'])
        self.assertEqual(self.panel.snapshot()['revision'],state['revision'])
        self.assertIn(b'Added by test',self.request('api/graph')[0])

    def test_cli_serve_dispatch_and_invalid_flag_combinations(self):
        with patch('bootstrap_graph.web.serve',return_value=0) as serve:
            self.assertEqual(main(['--serve','--port','12345']),0)
            self.assertTrue(serve.call_args.kwargs['local'])
            self.assertFalse(serve.call_args.kwargs['open_browser'])
        with patch('sys.stderr',io.StringIO()),self.assertRaises(SystemExit):
            main(['run','--serve'])
        with patch('sys.stderr',io.StringIO()),self.assertRaises(SystemExit):
            main(['init','--port','12345'])


class ViewerTests(unittest.TestCase):
    def test_graph_error_diagnostics_are_escaped(self):
        html=graph_error_page(ValueError('<script>alert(1)</script>'))
        self.assertNotIn('<script>',html)
        self.assertIn('&lt;script&gt;',html)

    def test_embedded_graph_cannot_end_the_script_element(self):
        graph='<urn:s> <urn:p> "</script><script>alert(1)</script>" .'
        html=render(graph,'Synthetic graph')
        self.assertNotIn('"</script><script>alert(1)</script>"',html)
        self.assertIn('\\u003c/script',html)
        self.assertNotIn('__GRAPH_DATA__',html)
