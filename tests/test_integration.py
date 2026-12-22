import io
import json
import os
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from test_runtime import RequestModel

from bootstrap_graph.cli import main
from bootstrap_graph.executor import Executor
from bootstrap_graph.host_graph import compile_host_graph
from bootstrap_graph.runtime import Journal, Limits, OpenAIModel, Runtime
from bootstrap_graph.worker import parse_graph
from graph_fixture import initialize_instance, process_graph

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT/'src/bootstrap_graph/templates'


@unittest.skipIf(os.geteuid() == 0, 'Local mode deliberately refuses root')
class IntegrationTests(unittest.TestCase):
    def test_real_state_and_worker_across_two_fresh_cycles(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            executor = Executor(folder, folder/'state', local=True)
            initial = executor.call('initialize', graph_path=str(TEMPLATES/'graph.ttl'))
            class Model(RequestModel):
                requests = []
                def respond(self, instructions, messages, tools, max_output_tokens):
                    self.requests.append(messages)
                    index = len(self.requests)
                    if index == 1:
                        name = 'update_state'
                        args = {'expected_revision': initial['revision'],
                                'graph_turtle': process_graph('urn:New', '<urn:New> <urn:retained> "fixture observation" .'), 'reason': 'mechanics test'}
                    else:
                        name = 'finish_cycle'
                        args = {'summary': 'mechanics checked', 'continue_running': index == 2}
                    return {'status': 'completed', 'output': [{'type': 'function_call',
                        'name': name, 'call_id': f'call{index}', 'arguments': json.dumps(args)}]}
            model = Model()
            runtime = Runtime(model, executor, 'fixed', Journal(folder/'logs'),
                              Limits(max_cycles=2, min_call_interval=0), emit=lambda t: None)
            result = runtime.run()
            self.assertEqual(result['cycles'], 2)
            self.assertEqual(len(model.requests[-1]), 1)
            self.assertIn('fixture observation', model.requests[-1][0]['content'])
            self.assertEqual(model.requests[-1][0]['content'], executor.call('read_state')['graph'])
            active = folder/'state/current'
            self.assertTrue(active.is_symlink())
            self.assertEqual(len(parse_graph((active/'graph.ttl').read_text())), 4)
            self.assertFalse(list(active.glob('bootstrap.*')))

    def test_concurrent_updates_from_same_revision_commit_only_one_graph(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            executor = Executor(folder, folder/'state', local=True)
            initial = executor.call('initialize', graph_path=str(TEMPLATES/'graph.ttl'))
            start = threading.Barrier(2, timeout=5)

            def update(label):
                start.wait()
                return executor.call('update_state', {
                    'expected_revision': initial['revision'],
                    'graph_turtle': process_graph(f'urn:{label}', f'<urn:{label}> <urn:state> <urn:updated> .'), 'reason': label,
                })

            committed = []
            rejected = []
            with ThreadPoolExecutor(max_workers=2) as pool:
                attempts = [(label, pool.submit(update, label)) for label in ('First', 'Second')]
                for label, attempt in attempts:
                    try:
                        committed.append((label, attempt.result()))
                    except ValueError as error:
                        rejected.append(str(error))

            self.assertEqual(len(committed), 1)
            self.assertEqual(rejected, ['ValueError: Revision conflict: read_state before retrying'])
            label, winner = committed[0]
            self.assertEqual(winner['parent'], initial['revision'])
            self.assertIn(f'<urn:{label}> <urn:state> <urn:updated> .', winner['graph'])
            self.assertEqual(executor.call('read_state'), winner)
            self.assertEqual(len(list((folder/'state/revisions').iterdir())), 2)

    def test_init_prepares_inputs_and_inspect_reads_explicitly_created_state(self):
        with tempfile.TemporaryDirectory() as temp:
            args = ['--local', '--home', str(Path(temp)/'instance'), '--workspace', str(ROOT), '--state-dir', str(Path(temp)/'state')]
            output = io.StringIO()
            with patch('sys.stdout', output):
                self.assertEqual(main(['init', *args]), 0)
                self.assertFalse((Path(temp)/'state/current').exists())
                initialize_instance(Path(temp)/'instance', workspace=ROOT, state_dir=Path(temp)/'state')
                output.seek(0); output.truncate()
                self.assertEqual(main(['inspect', *args]), 0)
            state = json.loads(output.getvalue())
            self.assertIn('q:entryPoint', state['graph'])
            self.assertNotIn('seed', state)
            self.assertGreater(len(parse_graph(state['graph'])), 0)


class APITests(unittest.TestCase):
    def test_official_sdk_posts_stateless_tool_request(self):
        import httpx
        from openai import OpenAI
        requests = []
        def respond(request):
            requests.append(json.loads(request.content))
            return httpx.Response(200, json={
                'id': 'resp_test', 'object': 'response', 'created_at': 0,
                'model': 'test-model', 'status': 'completed', 'output': [],
                'usage': {'input_tokens': 2, 'output_tokens': 3, 'total_tokens': 5},
            })
        model = OpenAIModel('test-model', 'dummy-not-a-key')
        model.client.close()
        model.client = OpenAI(api_key='dummy-not-a-key', max_retries=0,
                              http_client=httpx.Client(transport=httpx.MockTransport(respond)))
        self.addCleanup(model.client.close)
        instructions = compile_host_graph((TEMPLATES/'system.ttl').read_text())
        result = model.respond(instructions, [{'role': 'user', 'content': 'graph'}], [], 1024)
        self.assertEqual(requests[0]['instructions'], instructions)
        self.assertEqual(requests[0]['input'], [{'role': 'user', 'content': 'graph'}])
        self.assertEqual(result['usage']['total_tokens'], 5)
        self.assertFalse(requests[0]['store'])
        self.assertFalse(requests[0]['parallel_tool_calls'])
        self.assertNotIn('previous_response_id', requests[0])
        self.assertEqual(requests[0]['max_output_tokens'], 1024)
