import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bootstrap_graph.cli import main
from bootstrap_graph.progress import Progress
from bootstrap_graph.runtime import Journal, Limits, Runtime
from test_runtime import MemoryExecutor, ScriptedModel, finish, response, tool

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

    def test_progress_does_not_change_model_inputs_or_show_graphs_and_reasoning(self):
        message = {'type':'reasoning','encrypted_content':'PRIVATE_REASONING_SENTINEL','summary':[]}
        responses = [
            response(message, tool('update_state', {'graph_turtle':'RETAINED_GRAPH_SENTINEL','reason':'Retain the finding'})),
            response(finish()), response(finish(False)),
        ]
        requests = []
        with tempfile.TemporaryDirectory() as temp:
            for verbose in (False, True):
                stream = io.StringIO()
                journal = Journal(Path(temp)/str(verbose), observer=Progress(stream) if verbose else None)
                model = ScriptedModel(responses)
                result = Runtime(model, MemoryExecutor(), 'fixed', journal,
                    Limits(max_cycles=2,min_call_interval=0),emit=lambda t:None).run()
                self.assertEqual(result['cycles'], 2)
                # Invocation record paths legitimately differ; verbosity must not
                # change the remaining model input.
                requests.append(json.dumps(model.requests).replace(str(journal.directory.absolute()), 'RECORDS_DIRECTORY'))
                if verbose:
                    output = stream.getvalue()
                    self.assertIn('[Cycle 1] Started', output)
                    self.assertIn('[Cycle 2] Started', output)
                    self.assertIn('Retain the finding', output)
                    self.assertIn('model_requested_stop', output)
                    self.assertNotIn('RETAINED_GRAPH_SENTINEL', output)
                    self.assertNotIn('PRIVATE_REASONING_SENTINEL', output)
            self.assertEqual(requests[0], requests[1])

    def test_shell_output_is_bounded_and_escapes_terminal_controls(self):
        stream=io.StringIO()
        progress=Progress(stream)
        progress({'event':'tool_requested','cycle':1,'tool':tool('shell', {'command':'printf result'},'s')})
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

    def test_errors_resumes_and_pauses_are_visible(self):
        stream=io.StringIO()
        progress=Progress(stream)
        progress({'event':'cycle_resumed','cycle':1,'revision':'123456789'})
        malformed=tool('shell',{})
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
    def test_closed_verbose_stream_preserves_response_and_cycle_completion(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp) / "instance"
            home.mkdir()
            (home / "runtime.toml").write_text('model="test-model"\n[limits]\nmin_call_interval=0\n')
            stdout, stderr = io.StringIO(), io.StringIO()
            message = {"type": "message", "role": "assistant",
                       "content": [{"type": "output_text", "text": "Public contribution"}]}

            class ClosingModel(ScriptedModel):
                def respond(self, *args, **kwargs):
                    stderr.close()
                    return super().respond(*args, **kwargs)

            model = ClosingModel([response(message, finish(False))])
            with patch.dict(os.environ, {"OPENAI_API_KEY": "dummy-not-a-key"}), \
                 patch("bootstrap_graph.cli.OpenAIModel", return_value=model), \
                 patch("sys.stdout", stdout), patch("sys.stderr", stderr):
                self.assertEqual(main(["init", "--local", "--home", str(home),
                                       "--graph", str(TEMPLATES / "graph.ttl"),
                                       "--instructions", str(LEGACY_INSTRUCTIONS)]), 0)
                stdout.seek(0); stdout.truncate()
                self.assertEqual(main(["run", "--local", "--verbose", "--home", str(home)]), 0)
            result = json.loads(stdout.getvalue())
            self.assertEqual(result["reason"], "model_requested_stop")
            records = Path(result["records"])
            events = [json.loads(line) for line in (records / "events.jsonl").read_text().splitlines()]
            self.assertTrue(any(event["event"] == "cycle_finished" for event in events))
            self.assertIn("Public contribution", (records / "events.jsonl").read_text())

    def test_verbose_cli_keeps_final_json_on_stdout_and_progress_on_stderr(self):
        with tempfile.TemporaryDirectory() as temp:
            for verbose in (False,True):
                home=Path(temp)/str(verbose)
                home.mkdir()
                (home/'runtime.toml').write_text('model="test-model"\n[limits]\nmin_call_interval=0\n')
                model=ScriptedModel([response(tool('shell',{'command':'printf worker-output'})),response(finish(False))])
                stdout,stderr=io.StringIO(),io.StringIO()
                args=['run','--local','--home',str(home),'--graph',str(TEMPLATES/'graph.ttl'),
                      '--instructions',str(LEGACY_INSTRUCTIONS)]
                if verbose: args.append('--verbose')
                with patch.dict(os.environ,{'OPENAI_API_KEY':'dummy-not-a-key'}), \
                     patch('bootstrap_graph.cli.OpenAIModel',return_value=model), \
                     patch('sys.stdout',stdout),patch('sys.stderr',stderr):
                    self.assertEqual(main(['init', *args[1:]]),0)
                    stdout.seek(0); stdout.truncate()
                    run_args=['run','--local','--home',str(home)]
                    if verbose: run_args.append('--verbose')
                    self.assertEqual(main(run_args),0)
                result=json.loads(stdout.getvalue())
                self.assertEqual(result['reason'],'model_requested_stop')
                self.assertEqual(result['calls'],2)
                self.assertEqual('[Cycle 1]' in stderr.getvalue(),verbose)
                if verbose:
                    self.assertIn('worker-output',stderr.getvalue())
                    self.assertIn('exit 0',stderr.getvalue())
                self.assertNotIn('dummy-not-a-key',stderr.getvalue())
                events=[json.loads(x) for x in (Path(result['records'])/'events.jsonl').read_text().splitlines()]
                outcomes=[e for e in events if e['event']=='tool_result']
                self.assertTrue(all(e['duration_seconds']>=0 for e in outcomes))
