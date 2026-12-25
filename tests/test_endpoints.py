import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx
from openai import OpenAI

from bootstrap_graph.cli import main
from bootstrap_graph.endpoints import DEFAULT_BASE_URL, normalize_base_url, resolve_base_url
from bootstrap_graph.runtime import Journal, Limits, OpenAIModel
from bootstrap_graph.graph_runtime import GraphRuntime as Runtime, load_graph_resume as load_resume
from graph_script import MemoryExecutor, ScriptedModel, finish, response, tool


class EndpointTests(unittest.TestCase):
    def test_normalization(self):
        for supplied, expected in (
            ('HTTPS://API.Example:443/v1///', 'https://api.example/v1'),
            ('http://localhost:80/v1/', 'http://localhost/v1'),
            ('http://localhost:8000/v1/', 'http://localhost:8000/v1'),
            ('http://[::1]:8000/v1/', 'http://[::1]:8000/v1'),
            ('https://example.test', 'https://example.test'),
            ('https://faß.example/v1', 'https://xn--fa-hia.example/v1'),
            ('https://example.test/CaseSensitive', 'https://example.test/CaseSensitive'),
        ):
            with self.subTest(supplied=supplied):
                self.assertEqual(normalize_base_url(supplied), expected)

    def test_invalid_urls_do_not_leak_url_credentials_in_errors(self):
        for value in (False, 7, '', '/v1', 'ftp://example.test/v1', 'https:///v1',
                      'https://user:secret@example.test/v1', 'https://example.test/v1?key=secret',
                      'https://example.test/v1#secret', 'https://example.test/v1?', 'https://example.test/v1#', 'https://example.test:bad/v1',
                      'https://example.test:65536/v1', 'https://example.test:0/v1',
                      'https://exa mple.test/v1', 'https://example.test/\nv1',
                      'https://example.test\\v1', 'https://exa\x7fmple.test/v1'):
            with self.subTest(value=value), self.assertRaises(ValueError) as raised:
                normalize_base_url(value)
            self.assertNotIn('secret', str(raised.exception))

    def test_explicit_configuration_overrides_environment_and_default(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(resolve_base_url(), DEFAULT_BASE_URL)
        with patch.dict(os.environ, {'OPENAI_BASE_URL': 'https://environment.test/v1/'}):
            self.assertEqual(resolve_base_url(), 'https://environment.test/v1')
            self.assertEqual(resolve_base_url('https://configured.test/v1/'), 'https://configured.test/v1')


class EndpointAPITests(unittest.TestCase):
    def test_sdk_routes_authenticated_stateless_tool_requests_and_retries(self):
        requests = []
        retained = {'type': 'reasoning', 'id': 'rs_fixture', 'summary': [],
                    'encrypted_content': 'opaque-fixture', 'signature': 'provider-fixture'}
        def handle(request):
            requests.append((str(request.url), request.headers['authorization'], json.loads(request.content)))
            if len(requests) == 1:
                return httpx.Response(503, json={'error': {'message': 'temporary'}})
            output = [retained, tool('shell', {'command': 'one'})] if len(requests) == 2 else [finish(False)]
            return httpx.Response(200, json={'id': 'resp_fixture', 'object': 'response',
                'created_at': 0, 'model': 'provider/test-model', 'status': 'completed',
                'output': output, 'usage': {'input_tokens': 1, 'output_tokens': 1, 'total_tokens': 2}})
        def sdk(**kwargs):
            return OpenAI(http_client=httpx.Client(transport=httpx.MockTransport(handle)), **kwargs)
        with patch('openai.OpenAI', side_effect=sdk):
            model = OpenAIModel('provider/test-model', 'dummy-router-key', base_url='https://router.test/api/v1/')
        self.addCleanup(model.client.close)
        self.assertEqual(model.client.max_retries, 0)
        executor = MemoryExecutor()
        with tempfile.TemporaryDirectory() as temp:
            journal = Journal(Path(temp)/'records')
            result = Runtime(model, executor, 'fixed', journal, Limits(max_cycles=8,min_call_interval=0),
                             sleep=lambda _: None, emit=lambda _: None,instance_home=Path(temp)).run()
            self.assertNotIn('dummy-router-key', journal.path.read_text())
        self.assertEqual(result['reason'], 'model_requested_stop')
        self.assertEqual(result['calls'], 3)
        self.assertEqual(len(requests), 3)
        self.assertEqual(executor.shell_calls, 1)
        self.assertTrue(all(url == 'https://router.test/api/v1/responses' for url, _, _ in requests))
        self.assertTrue(all(auth == 'Bearer dummy-router-key' for _, auth, _ in requests))
        self.assertEqual(requests[0][2], requests[1][2])
        self.assertNotIn(retained, requests[2][2]['input'])
        self.assertFalse(any(item.get('type') == 'function_call_output' for item in requests[2][2]['input']))
        self.assertIn('exact result',requests[2][2]['input'][0]['content'])
        for _, _, body in requests:
            self.assertFalse(body['store'])
            self.assertNotIn('parallel_tool_calls',body)
            self.assertEqual(body['include'], ['reasoning.encrypted_content'])

    def test_sdk_receives_resolved_default_or_environment_url(self):
        for environment, expected in (({}, DEFAULT_BASE_URL),
                                      ({'OPENAI_BASE_URL': 'https://environment.test/v1/'}, 'https://environment.test/v1')):
            with self.subTest(environment=environment), patch.dict(os.environ, environment, clear=True), \
                 patch('openai.OpenAI') as client:
                model = OpenAIModel('test-model', 'dummy')
                self.assertEqual(model.base_url, expected)
                self.assertEqual(client.call_args.kwargs['base_url'], expected)


class EndpointResumeTests(unittest.TestCase):
    def make_pause(self, folder, endpoint):
        executor = MemoryExecutor()
        executor.worker_user = None
        journal = Journal(Path(folder)/'paused')
        fields = {} if endpoint is None else {'base_url': endpoint}
        journal.event('configuration', model='test-model', local=True, worker_user=None, **fields)
        Runtime(ScriptedModel([response(tool('shell', {'command': 'one'}))]), executor,
                'fixed', journal, Limits(max_calls_per_cycle=1, min_call_interval=0),
                emit=lambda _: None,instance_home=Path(folder)).run()
        return executor, journal

    def test_resume_normalizes_equivalent_endpoints_and_rejects_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            executor, journal = self.make_pause(temp, 'https://ROUTER.test:443/api/v1/')
            loaded = load_resume(journal.directory, executor, 'test-model', True,
                                 base_url='https://router.test/api/v1')
            self.assertEqual(loaded['saved_state'], executor.state)
            for url in ('https://different.test/api/v1', 'https://router.test/different', 'http://router.test/api/v1'):
                with self.subTest(url=url), self.assertRaisesRegex(ValueError, 'same recorded API endpoint'):
                    load_resume(journal.directory, executor, 'test-model', True, base_url=url)
            self.assertEqual(executor.shell_calls, 1)

    def test_unknown_endpoint_blocks_resume_even_with_an_openai_default(self):
        with tempfile.TemporaryDirectory() as temp:
            executor, journal = self.make_pause(temp, None)
            with self.assertRaisesRegex(ValueError, 'same recorded API endpoint'):
                load_resume(journal.directory, executor, 'test-model', True, base_url=DEFAULT_BASE_URL)


@unittest.skipIf(os.geteuid() == 0, 'Local mode refuses root')
class EndpointCLITests(unittest.TestCase):
    def test_cli_uses_selected_key_and_records_effective_url(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            (home/'runtime.toml').write_text('model="provider/test-model"\nexecution_protocol="graph"\n'
                'base_url="https://ROUTER.test:443/api/v1/"\napi_key_env="ROUTER_KEY"\n'
                '[limits]\nmin_call_interval=0\n')
            stdout, stderr = io.StringIO(), io.StringIO()
            model = ScriptedModel([response(finish(False))])
            with patch('sys.stdout', stdout), patch('sys.stderr', stderr), \
                 patch.dict(os.environ, {'ROUTER_KEY': 'dummy-router-key', 'OPENAI_API_KEY': 'unused-key',
                                         'OPENAI_BASE_URL': 'https://unused.test/v1'}), \
                 patch('bootstrap_graph.cli.OpenAIModel', return_value=model) as client:
                self.assertEqual(main(['init', '--local', '--home', temp]), 0)
                stdout.seek(0); stdout.truncate()
                self.assertEqual(main(['run', '--local', '--home', temp, '--json']), 0)
            client.assert_called_once_with('provider/test-model', 'dummy-router-key', None,
                                           base_url='https://router.test/api/v1')
            result = json.loads(stdout.getvalue())
            events = (Path(result['records'])/'events.jsonl').read_text()
            config = next(json.loads(line) for line in events.splitlines()
                          if json.loads(line)['event'] == 'configuration')
            self.assertEqual(config['base_url'], 'https://router.test/api/v1')
            self.assertNotIn('dummy-router-key', events)
            self.assertNotIn('unused-key', events)

    def test_cli_blocks_endpoint_change_before_resuming_or_creating_a_client(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            config = home/'runtime.toml'
            settings = ('model="test-model"\nexecution_protocol="graph"\nbase_url="https://first.test/v1/"\n'
                        '[limits]\nmin_call_interval=0\nmax_calls=1\n')
            config.write_text(settings)
            stdout, stderr = io.StringIO(), io.StringIO()
            with patch('sys.stdout', stdout), patch('sys.stderr', stderr), \
                 patch.dict(os.environ, {'OPENAI_API_KEY': 'dummy'}), \
                 patch('bootstrap_graph.cli.OpenAIModel', return_value=ScriptedModel([
                     response(tool('shell', {'command': 'printf once >> marker'}))])):
                self.assertEqual(main(['init', '--local', '--home', temp]), 0)
                stdout.seek(0); stdout.truncate()
                self.assertEqual(main(['run', '--local', '--home', temp, '--json']), 2)
            paused = json.loads(stdout.getvalue())
            config.write_text(settings.replace('first.test', 'second.test'))
            with patch('sys.stdout', io.StringIO()) as errors, patch('sys.stderr', stderr), \
                 patch.dict(os.environ, {'OPENAI_API_KEY': 'dummy'}), \
                 patch('bootstrap_graph.cli.OpenAIModel') as client:
                self.assertEqual(main(['run', '--local', '--home', temp,
                                       '--resume', paused['records'], '--json']), 1)
                client.assert_not_called()
            self.assertIn('same recorded API endpoint', json.loads(errors.getvalue())['error']['message'])
            self.assertEqual((home/'work/marker').read_text(), 'once')

    def test_cli_rejects_invalid_url_before_client_creation(self):
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp)/'runtime.toml').write_text('base_url="https://user:secret@example.test/v1"')
            stderr = io.StringIO()
            with patch('sys.stderr', stderr), patch('bootstrap_graph.cli.OpenAIModel') as client:
                self.assertEqual(main(['inspect', '--local', '--home', temp]), 1)
            client.assert_not_called()
            self.assertIn('base_url', stderr.getvalue())
            self.assertNotIn('secret', stderr.getvalue())
