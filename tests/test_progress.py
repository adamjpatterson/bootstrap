from graph_fixture import configure_graph_exchange
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bootstrap_graph.cli import main
from bootstrap_graph.progress import Progress
from bootstrap_graph.runtime import Journal, Limits
from bootstrap_graph.graph_runtime import GraphRuntime as Runtime
from graph_script import ScriptedModel, finish, response, tool

def event_tool(name,args,identifier="t1"):
    return {"name":name,"arguments":json.dumps(args),"call_id":identifier}

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT/'src/bootstrap_graph/templates'
LEGACY_INSTRUCTIONS = ROOT/'tests/fixtures/instructions.md'


class ProgressTests(unittest.TestCase):
    def test_observer_receives_already_saved_event_without_mutating_record(self):
        with tempfile.TemporaryDirectory() as temp:
            observed = []
            journal = None
            def observe(event):
                saved = json.loads(journal.path.read_text().splitlines()[-1])
                self.assertEqual(event, saved)
                observed.append(event['event'])
                event['data']['value'] = 'mutated'
            journal = Journal(Path(temp)/'records', observer=observe)
            journal.event('example', data={'value':'original'})
            self.assertEqual(observed, ['example'])
            self.assertEqual(json.loads(journal.path.read_text())['data']['value'], 'original')


    def test_shell_output_is_bounded_and_escapes_terminal_controls(self):
        stream=io.StringIO()
        progress=Progress(stream)
        progress({'event':'tool_requested','cycle':1,'tool':event_tool('shell', {'command':'printf result'},'s')})
        progress({'event':'tool_result','cycle':1,'call_id':'s','duration_seconds':0.125,
            'result':{'ok':True,'result':{'returncode':1,'timed_out':True,
                'stdout':'\x1b[2J'+'x'*5000,'stderr':'failure details','stdout_truncated':True}}})
        output=stream.getvalue()
        self.assertIn('exit 1',output)
        self.assertIn('timed out',output)
        self.assertIn('failure details',output)
        self.assertIn('display truncated',output)
        self.assertIn('stdout truncated by worker',output)
        self.assertIn('\\x1b[2J',output)
        self.assertNotIn('\x1b',output)
        self.assertLess(len(output),2400)

    def test_revision_cleanup_warning_is_visible(self):
        stream=io.StringIO()
        Progress(stream)({'event':'revision_retention_warning','cycle':2,
                          'revision':'saved-revision','warning':'Cannot remove old snapshot'})
        self.assertIn('Revision cleanup warning',stream.getvalue())
        self.assertIn('saved-revision',stream.getvalue())
        self.assertIn('Cannot remove old snapshot',stream.getvalue())

    def test_errors_resumes_and_pauses_are_visible(self):
        stream=io.StringIO()
        progress=Progress(stream)
        progress({'event':'cycle_resumed','cycle':1,'revision':'123456789'})
        malformed=event_tool('shell',{})
        malformed['arguments']='not JSON'
        progress({'event':'tool_requested','cycle':1,'tool':malformed})
        progress({'event':'tool_result','cycle':1,'call_id':malformed['call_id'],
                  'result':{'ok':False,'error':'Invalid arguments'}})
        progress({'event':'api_error','error_type':'APIConnectionError'})
        progress({'event':'api_error','error_type':'BadRequestError',
                  'request_id':'req_fixture','error_message':'Invalid input role'})
        progress({'event':'paused','cycle':1,'calls':1,'reason':'api_error'})
        output=stream.getvalue()
        for value in ('Resumed','shell failed','Invalid arguments','APIConnectionError','req_fixture','Invalid input role','Paused'):
            self.assertIn(value,output)

    def test_closed_progress_stream_does_not_interrupt_journaling(self):
        stream=io.StringIO()
        stream.close()
        with tempfile.TemporaryDirectory() as temp:
            journal=Journal(Path(temp)/'records',observer=Progress(stream))
            journal.event('cycle_started',cycle=1,revision='r0')
            journal.event('stopped',reason='model_requested_stop',calls=1)
            self.assertEqual(len(journal.path.read_text().splitlines()),2)


@unittest.skipIf(os.geteuid()==0,'Local mode refuses root')
class ProgressCLITests(unittest.TestCase):
    def test_verbose_cli_keeps_final_json_on_stdout_and_progress_on_stderr(self):
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp)/'instance';out=io.StringIO();err=io.StringIO()
            model=ScriptedModel([response(tool('shell',{'command':'printf worker-output'})),response(finish(False))])
            with patch('sys.stdout',out),patch('sys.stderr',err),patch.dict(os.environ,{'OPENAI_API_KEY':'dummy'}):
                configure_graph_exchange(home)
                self.assertEqual(main(['init','--local','--home',str(home)]),0)
                config=home/'runtime.toml'
                config.write_text('model="test-model"\nexecution_protocol="graph"\n[limits]\nmax_cycles=8\nmin_call_interval=0\n')
                out.seek(0);out.truncate()
                with patch('bootstrap_graph.cli.OpenAIModel',return_value=model):
                    self.assertEqual(main(['run','--local','--verbose','--home',str(home)]),0)
            result=json.loads(out.getvalue());self.assertEqual(result['reason'],'model_requested_stop')
            self.assertIn('worker-output',err.getvalue());self.assertIn('[Cycle 1]',err.getvalue())

    def test_closed_verbose_stream_preserves_response_and_cycle_completion(self):
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp)/'instance';out=io.StringIO();err=io.StringIO()
            class ClosingModel(ScriptedModel):
                def respond(self,*args,**kwargs):
                    err.close()
                    return super().respond(*args,**kwargs)
            model=ClosingModel([response(finish(False))])
            with patch('sys.stdout',out),patch('sys.stderr',err),patch.dict(os.environ,{'OPENAI_API_KEY':'dummy'}):
                configure_graph_exchange(home)
                self.assertEqual(main(['init','--local','--home',str(home)]),0)
                out.seek(0);out.truncate()
                with patch('bootstrap_graph.cli.OpenAIModel',return_value=model):
                    self.assertEqual(main(['run','--local','--verbose','--home',str(home)]),0)
            result=json.loads(out.getvalue());self.assertEqual(result['reason'],'model_requested_stop')
            self.assertIn('cycle_finished',(Path(result['records'])/'events.jsonl').read_text())
