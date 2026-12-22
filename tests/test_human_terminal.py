"""Exercise real CLI prompts and readline editing without making API requests."""
import json
import os
from pathlib import Path
import pty
import select
import signal
import subprocess
import sys
import tempfile
import termios
import time
import unittest


CHILD = '''
import contextlib, io, json, sys
from pathlib import Path
from unittest.mock import patch
from bootstrap_graph.cli import main
from bootstrap_graph.runtime import OpenAIModel

home = Path(sys.argv[1])
home.mkdir()
(home/'runtime.toml').write_text('model="test-model"\\n[limits]\\nmin_call_interval=0\\nhuman_timeout='+sys.argv[2]+'\\n')
with contextlib.redirect_stdout(io.StringIO()):
    assert main(['init', '--local', '--home', str(home)]) == 0
class Model:
    model = "test-model"
    reasoning_effort = None
    prepare_request = OpenAIModel.prepare_request
    def respond_request(self, request):
        return self.respond(request)
    count = 0
    def respond(self, *args):
        self.count += 1
        if self.count == 1:
            name, identifier, args = 'ask_human', 'human', {'question': 'Which topic?'}
        else:
            name, identifier, args = 'finish_cycle', 'finish', {'summary': 'Checked input', 'continue_running': False}
        return {'status': 'completed', 'output': [{'type': 'function_call', 'name': name,
            'call_id': identifier, 'arguments': json.dumps(args)}]}
with patch('bootstrap_graph.cli.OpenAIModel', return_value=Model()):
    raise SystemExit(main(['run', '--local', '--home', str(home), *sys.argv[3:]]))
'''


@unittest.skipIf(os.geteuid() == 0, 'Local mode refuses root')
class HumanTerminalTests(unittest.TestCase):
    def run_terminal(self, flags, payload, timeout=0, interrupt=False, new_tool=False):
        with tempfile.TemporaryDirectory() as temp:
            master, slave = pty.openpty()
            original = termios.tcgetattr(slave)
            environment = {**os.environ, 'OPENAI_API_KEY': 'dummy-not-a-key',
                           'TERM': 'xterm', 'INPUTRC': '/dev/null'}
            script = CHILD.replace("'ask_human', 'human', {'question': 'Which topic?'}",
                                   "'request_message', 'human', {'message': 'Which topic?'}") if new_tool else CHILD
            process = subprocess.Popen(
                [sys.executable, '-c', script, str(Path(temp)/'instance'), str(timeout), *flags],
                stdin=slave, stderr=slave, stdout=subprocess.PIPE if '--json' in flags else slave,
                env=environment)
            terminal, output = bytearray(), bytearray()
            readers = {master: terminal}
            if process.stdout is not None:
                readers[process.stdout.fileno()] = output
            sent = False
            try:
                deadline = time.monotonic()+15
                while readers and time.monotonic() < deadline:
                    ready, _, _ = select.select(list(readers), [], [], 0.1)
                    for fd in ready:
                        try:
                            chunk = os.read(fd, 65536)
                        except OSError:
                            chunk = b''
                        if chunk:
                            readers[fd].extend(chunk)
                        else:
                            del readers[fd]
                    if payload is not None and not sent and b'> ' in terminal:
                        if interrupt:
                            process.send_signal(signal.SIGINT)
                        else:
                            os.write(master, payload)
                        sent = True
                    # The parent keeps the slave open to check its termios state,
                    # so the master need not signal EOF after the child exits.
                    if process.poll() is not None and not ready:
                        break
                self.assertEqual(process.wait(timeout=2), 130 if interrupt else 0,
                                 terminal.decode(errors='replace'))
                self.assertEqual(termios.tcgetattr(slave), original)
                if payload is not None:
                    self.assertTrue(sent, terminal.decode(errors='replace'))
                if '--json' in flags:
                    lines = [json.loads(line) for line in output.decode().splitlines()]
                    result = lines[-1]
                    if '--verbose' in flags:
                        self.assertEqual(result['event'], 'result')
                    else:
                        self.assertEqual(len(lines), 1)
                else:
                    text = terminal.decode()
                    start = text.rfind('{"status": "stopped"')
                    self.assertGreaterEqual(start, 0, text)
                    result = json.JSONDecoder().raw_decode(text[start:])[0]
                if interrupt:
                    self.assertEqual(result['status'], 'interrupted')
                    return result
                events = [json.loads(line) for line in
                          (Path(result['records'])/'events.jsonl').read_text().splitlines()]
                returned = next(event['result']['result'] for event in events
                                if event['event'] == 'tool_result' and event['call_id'] == 'human')
                return returned
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
                if process.stdout is not None:
                    process.stdout.close()
                os.close(master)
                os.close(slave)

    def test_new_request_tool_uses_terminal_reader_and_returns_ids(self):
        returned=self.run_terminal(['--verbose','--json'],b'Fixture A\n',new_tool=True)
        self.assertEqual(returned['status'],'answered')
        self.assertEqual(returned['answer'],'Fixture A')
        from bootstrap_graph.messaging import valid_id
        self.assertTrue(valid_id(returned['request_id']))
        self.assertTrue(valid_id(returned['message_id']))

    def test_arrow_editing_in_normal_and_json_modes(self):
        for flags in ([], ['--json'], ['--verbose', '--json']):
            with self.subTest(flags=flags):
                self.assertEqual(self.run_terminal(flags, b'ac\x1b[Db\n'),
                                 {'status': 'answered', 'answer': 'abc'})

    def test_blank_answer_and_eof_in_normal_and_json_modes(self):
        for flags in ([], ['--json'], ['--verbose', '--json']):
            for payload, expected in ((b'\n', {'status': 'answered', 'answer': ''}),
                                      (b'\x04', {'status': 'unavailable', 'answer': None})):
                with self.subTest(flags=flags, payload=payload):
                    self.assertEqual(self.run_terminal(flags, payload), expected)

    def test_unicode_and_shell_syntax_are_literal_answers(self):
        answer = 'café $(touch injected); "quoted" \\ path'
        self.assertEqual(self.run_terminal(['--verbose', '--json'], (answer+'\n').encode()),
                         {'status': 'answered', 'answer': answer})

    def test_timeout_keeps_json_clean_and_restores_terminal(self):
        self.assertEqual(self.run_terminal(['--verbose', '--json'], None, timeout=0.05),
                         {'status': 'timeout', 'answer': None})

    def test_interrupted_json_prompt_restores_terminal(self):
        for flags in (['--json'], ['--verbose', '--json']):
            with self.subTest(flags=flags):
                self.run_terminal(flags, b'', interrupt=True)
