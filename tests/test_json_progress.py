import io
import json
import os
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_runtime import RequestModel

from bootstrap_graph.cli import main
from bootstrap_graph.progress import JSONProgress
from bootstrap_graph.runtime import Journal
from test_runtime import ScriptedModel, finish, response, tool


def model_text():
    return {"type": "message", "role": "assistant", "content": [
        {"type": "output_text", "text": 'Public contribution: "hello"\nSecond line.'}]}


class JSONProgressTests(unittest.TestCase):
    def test_complete_events_round_trip_as_single_lines_after_journaling(self):
        stream = io.StringIO()
        with tempfile.TemporaryDirectory() as temp:
            journal = Journal(Path(temp)/"records", observer=JSONProgress(stream))
            journal.event("tool_result", result={"text": 'café\n"quoted"\x1b' + 'x'*5000})
            journal.event("stopped", reason="model_requested_stop", calls=1)
            self.assertEqual([json.loads(line) for line in stream.getvalue().splitlines()],
                             [json.loads(line) for line in journal.path.read_text().splitlines()])
        self.assertEqual(len(stream.getvalue().splitlines()), 2)
        self.assertNotIn('\x1b', stream.getvalue())

    def test_closed_output_does_not_interrupt_journaling(self):
        class BrokenStream:
            def write(self, text):
                raise BrokenPipeError("viewer closed")
            def flush(self):
                pass
        closed = io.StringIO()
        closed.close()
        for stream in (closed, BrokenStream()):
            with self.subTest(stream=type(stream).__name__), tempfile.TemporaryDirectory() as temp:
                progress = JSONProgress(stream)
                journal = Journal(Path(temp)/"records", observer=progress)
                journal.event("example", value=1)
                journal.event("example", value=2)
                progress.result({"status": "stopped"}, streaming=True)
                self.assertFalse(progress.enabled)
                self.assertEqual(len(journal.path.read_text().splitlines()), 2)

    def test_disconnected_pipe_does_not_fail_during_python_shutdown(self):
        code = ('from bootstrap_graph.progress import JSONProgress; '
                'p=JSONProgress(); p({"event":"sample", "value":"x"*10000})')
        process = subprocess.Popen([sys.executable, '-c', code], stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE)
        try:
            process.stdout.close()
            self.assertEqual(process.wait(timeout=10), 0)
            self.assertEqual(process.stderr.read(), b'')
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            process.stderr.close()

    def test_final_result_is_labeled_only_in_streaming_mode(self):
        for streaming in (False, True):
            stream = io.StringIO()
            JSONProgress(stream).result({"status": "paused", "reason": "api_error"}, streaming)
            result = json.loads(stream.getvalue())
            self.assertEqual(result["status"], "paused")
            self.assertEqual(result.get("event"), "result" if streaming else None)
            self.assertEqual("time" in result, streaming)


@unittest.skipIf(os.geteuid() == 0, "Local mode refuses root")
class JSONConsoleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)/"instance"
        self.home.mkdir()
        (self.home/"runtime.toml").write_text(
            'model="test-model"\n[limits]\nmin_call_interval=0\n')
        with patch('sys.stdout', io.StringIO()), patch('sys.stderr', io.StringIO()):
            self.assertEqual(main(['init', '--local', '--home', str(self.home)]), 0)

    def run_cli(self, model, flags, stdin=None):
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'dummy-not-a-key'}), \
             patch('bootstrap_graph.cli.OpenAIModel', return_value=model), \
             patch('sys.stdout', stdout), patch('sys.stderr', stderr), \
             patch('sys.stdin', stdin if stdin is not None else io.StringIO()):
            code = main(['run', '--local', '--home', str(self.home), *flags])
        return code, stdout.getvalue(), stderr.getvalue()

    def events(self, result):
        return [json.loads(line) for line in
                (Path(result['records'])/'events.jsonl').read_text().splitlines()]

    def test_all_flag_combinations_keep_their_output_contract(self):
        for verbose, as_json in ((False, False), (True, False), (False, True), (True, True)):
            with self.subTest(verbose=verbose, as_json=as_json):
                flags = (['--verbose'] if verbose else []) + (['--json'] if as_json else [])
                model = ScriptedModel([response(model_text(), finish(False))])
                code, stdout, stderr = self.run_cli(model, flags)
                self.assertEqual(code, 0)
                result = json.loads(stdout.splitlines()[-1])
                self.assertEqual(result['reason'], 'model_requested_stop')
                saved = self.events(result)
                if as_json:
                    lines = [json.loads(line) for line in stdout.splitlines()]
                    if verbose:
                        self.assertEqual(lines[:-1], saved)
                        self.assertEqual(lines[-1]['event'], 'result')
                        self.assertTrue(all('event' in event for event in lines))
                    else:
                        self.assertEqual(len(lines), 1)
                        self.assertNotIn('event', result)
                elif verbose:
                    self.assertEqual(len(stdout.splitlines()), 1)
                    self.assertIn('Public contribution', stderr)
                else:
                    self.assertIn('Public contribution', stdout)
                self.assertEqual('[Cycle 1]' in stderr, verbose and not as_json)
                self.assertIn('Records:', stderr)
                self.assertNotIn('dummy-not-a-key', stdout + stderr)
                self.assertFalse(any(event['event'] == 'result' for event in saved))

    def test_human_question_does_not_pollute_json_output(self):
        for flags in (['--json'], ['--verbose', '--json']):
            with self.subTest(flags=flags):
                model = ScriptedModel([
                    response(tool('ask_human', {'question': 'Which topic should we use?'})),
                    response(finish(False)),
                ])
                code, stdout, stderr = self.run_cli(model, flags)
                lines = [json.loads(line) for line in stdout.splitlines()]
                self.assertEqual(code, 0)
                self.assertIn('Which topic should we use?', stderr)
                outcomes = [event for event in self.events(lines[-1]) if event['event'] == 'tool_result']
                self.assertEqual(outcomes[0]['result']['result']['status'], 'unavailable')

    def test_answered_human_question_preserves_answer_in_json_tool_result(self):
        answer = 'First line\n"second line"'
        def human(question, timeout, stdout):
            print(question, file=stdout)
            return {'status': 'answered', 'answer': answer}
        with patch('bootstrap_graph.cli.ask_human', side_effect=human):
            code, stdout, stderr = self.run_cli(ScriptedModel([
                response(tool('ask_human', {'question': 'Your answer?'})),
                response(finish(False)),
            ]), ['--verbose', '--json'])
        self.assertEqual(code, 0)
        lines = [json.loads(line) for line in stdout.splitlines()]
        outcome = next(event for event in lines if event['event'] == 'tool_result')
        self.assertEqual(outcome['result']['result']['answer'], answer)
        self.assertIn('Your answer?', stderr)

    def test_pause_has_a_final_result_event(self):
        code, stdout, _ = self.run_cli(ScriptedModel([RuntimeError('failed')]), ['--verbose', '--json'])
        lines = [json.loads(line) for line in stdout.splitlines()]
        self.assertEqual(code, 2)
        self.assertEqual(lines[-1]['event'], 'result')
        self.assertEqual(lines[-1]['status'], 'paused')
        self.assertEqual(lines[-1]['reason'], 'api_error')
        self.assertEqual(lines[-2]['event'], 'paused')

    def test_interruption_is_json_without_a_prose_footer(self):
        class InterruptingModel(RequestModel):
            def respond(self, *args):
                raise KeyboardInterrupt()
        for flags in (['--json'], ['--verbose', '--json']):
            with self.subTest(flags=flags):
                code, stdout, _ = self.run_cli(InterruptingModel(), flags)
                lines = [json.loads(line) for line in stdout.splitlines()]
                self.assertEqual(code, 130)
                self.assertEqual(lines[-1]['status'], 'interrupted')
                if '--verbose' in flags:
                    self.assertEqual(lines[-2]['event'], 'interrupted')
                    self.assertEqual(lines[-1]['event'], 'result')

    def test_json_resume_keeps_completed_tool_results_without_replaying(self):
        (self.home/'runtime.toml').write_text(
            'model="test-model"\n[limits]\nmin_call_interval=0\nmax_calls=1\n')
        first = ScriptedModel([response(tool('shell', {'command': 'printf once >> marker'}))])
        code, stdout, _ = self.run_cli(first, ['--verbose', '--json'])
        paused = json.loads(stdout.splitlines()[-1])
        self.assertEqual(code, 2)
        self.assertEqual(paused['reason'], 'run_call_limit')
        resumed = ScriptedModel([response(finish(False))])
        code, stdout, _ = self.run_cli(resumed, ['--verbose', '--json', '--resume', paused['records']])
        events = [json.loads(line) for line in stdout.splitlines()]
        self.assertEqual(code, 0)
        self.assertEqual(events[-1]['reason'], 'model_requested_stop')
        self.assertTrue(any(event['event'] == 'cycle_resumed' for event in events))
        self.assertTrue(any(item.get('type') == 'function_call_output' for item in resumed.requests[0]))
        self.assertEqual((self.home/'work/marker').read_text(), 'once')

    def test_closed_stdout_does_not_repeat_tools_or_prevent_completion(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        class ClosingModel(ScriptedModel):
            def respond(self, *args, **kwargs):
                if len(self.requests) == 1:
                    stdout.close()
                return super().respond(*args, **kwargs)
        model = ClosingModel([
            response(tool('shell', {'command': 'printf once >> marker'})),
            response(finish(False)),
        ])
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'dummy-not-a-key'}), \
             patch('bootstrap_graph.cli.OpenAIModel', return_value=model), \
             patch('sys.stdout', stdout), patch('sys.stderr', stderr):
            code = main(['run', '--local', '--home', str(self.home), '--verbose', '--json'])
        self.assertEqual(code, 0)
        self.assertEqual((self.home/'work/marker').read_text(), 'once')
        records = next((self.home/'records').glob('*/events.jsonl')).parent
        events = [json.loads(line) for line in (records/'events.jsonl').read_text().splitlines()]
        self.assertTrue(any(event['event'] == 'cycle_finished' for event in events))
        self.assertEqual(json.loads((records/'record.json').read_text())['status'], 'stopped')
