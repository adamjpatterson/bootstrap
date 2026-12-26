"""Live event transport: snapshots recover state; commands stay on HTTP."""
import json
import unittest
from urllib.request import urlopen, Request
from urllib.error import HTTPError
import test_web


class StreamTests(unittest.TestCase):
    setUp = test_web.WebTests.setUp
    close = test_web.WebTests.close
    request = test_web.WebTests.request
    post = test_web.WebTests.post
    def connect(self, last=None, headers=None):
        return urlopen(Request(self.server.url+'api/stream',headers={**({'Last-Event-ID':last} if last else {}),**(headers or {})}),timeout=3)

    def frame(self, stream):
        lines=[]
        while True:
            raw=stream.readline()
            if not raw:raise EOFError('Event stream closed before a frame arrived')
            line=raw.decode().rstrip('\r\n')
            if not line: return lines
            lines.append(line)

    def snapshot_frame(self, stream):
        while True:
            lines=self.frame(stream)
            data=next((line[6:] for line in lines if line.startswith('data: ')),None)
            if data is not None:return lines,json.loads(data)

    def test_initial_snapshot_and_reconnect_after_buffer_gap(self):
        with self.connect() as stream:
            self.assertEqual(stream.headers['Content-Type'],'text/event-stream; charset=utf-8')
            lines,value=self.snapshot_frame(stream)
            identifier=next(line[4:] for line in lines if line.startswith('id: '))
            self.assertEqual(value['home'],str(self.panel.home))
        for index in range(1005):self.panel.channel.observe({'event':'probe','time':index})
        with self.connect(identifier) as stream:
            _,value=self.snapshot_frame(stream)
            self.assertEqual(value['sequence'],1005)
            self.assertEqual(len(value['events']),1000)
        self.assertFalse(self.panel.running)

    def test_two_viewers_receive_messages_without_journal_events(self):
        with self.connect() as first,self.connect() as second:
            self.snapshot_frame(first);self.snapshot_frame(second)
            self.panel.channel.emit('Visible commentary')
            for stream in (first,second):
                _,value=self.snapshot_frame(stream)
                self.assertEqual(value['conversation'][-1]['text'],'Visible commentary')
            self.panel.channel.enqueue('Queued input')
            _,value=self.snapshot_frame(first)
            self.assertEqual(value['queued'],1)
        self.assertFalse(self.panel.running)

    def test_heartbeat_and_shutdown_release_stream(self):
        self.server.heartbeat_interval=0.01
        stream=self.connect();self.snapshot_frame(stream)
        self.assertEqual(self.frame(stream),[': heartbeat'])
        self.server.shutdown()
        self.assertEqual(stream.read(),b'')
        stream.close()

    def test_selection_notifies_existing_viewer(self):
        with self.connect() as stream:
            self.snapshot_frame(stream)
            self.post('select',{'home':str(self.panel.home.parent/'other')})
            _,value=self.snapshot_frame(stream)
            self.assertTrue(value['home'].endswith('/other'))

    def test_stream_enforces_origin_and_capability(self):
        for headers in ({'Origin':'https://other.test'},{'Host':'evil.test'}):
            with self.assertRaises(HTTPError) as caught:self.connect(headers=headers)
            caught.exception.close()
        with self.assertRaises(HTTPError) as caught:urlopen(self.server.origin+'/api/stream',timeout=2)
        caught.exception.close()

    def test_connection_limit_does_not_block_http_commands(self):
        for _ in range(16):self.server.stream_slots.acquire()
        try:
            with self.assertRaises(HTTPError) as caught:self.connect()
            self.assertEqual(caught.exception.code,503)
            caught.exception.close()
            self.post('message',{'text':'Still available'})
            self.assertEqual(self.panel.channel.snapshot()['queued'],1)
        finally:
            for _ in range(16):self.server.stream_slots.release()

    def test_disconnect_does_not_stop_waiting_host(self):
        import os
        from unittest.mock import patch
        test_web.configure_graph_exchange(self.panel.home)
        self.post('init',{})
        self.panel.save_configuration('model="test"\nexecution_protocol="graph"\n[limits]\nmax_cycles=8\nmin_call_interval=0\n',self.panel.configuration()['digest'])
        model=test_web.ScriptedModel([
            test_web.response(test_web.tool('request_message',{'message':'Continue?'})),
            test_web.response(test_web.finish(False))])
        with patch.dict(os.environ,{'OPENAI_API_KEY':'dummy'}),patch('bootstrap_graph.cli.OpenAIModel',return_value=model):
            stream=self.connect();self.snapshot_frame(stream)
            self.post('start',{})
            test_web.wait_for(lambda:self.panel.channel.pending is not None)
            stream.close()
            self.assertTrue(self.panel.running)
            with self.connect() as reconnected:
                _,value=self.snapshot_frame(reconnected)
                self.assertTrue(value['active'])
                self.assertEqual(value['pending']['question'],'Continue?')
                self.post('answer',{'id':value['pending']['id'],'text':'Yes'})
            self.panel.thread.join(5)
            self.assertFalse(self.panel.running)
            self.assertEqual(len(model.requests),2)
