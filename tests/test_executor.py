import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bootstrap_graph.executor import Executor
from bootstrap_graph.human import ask_human
from bootstrap_graph.worker import shell_action
from graph_fixture import process_graph


class ExecutorTests(unittest.TestCase):
    def test_local_mode_refuses_root(self):
        with patch('os.geteuid', return_value=0), self.assertRaisesRegex(ValueError, 'root'):
            Executor('/tmp', '/tmp/state', local=True)

    def test_separated_mode_requires_root_and_worker(self):
        with patch('os.geteuid', return_value=1000), self.assertRaisesRegex(ValueError, 'requires root'):
            Executor('/tmp', '/tmp/state', worker_user='worker')

    @unittest.skipIf(os.geteuid() == 0, 'Same-user mode deliberately refuses root')
    def test_real_worker_has_clean_environment_and_edits_real_state(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {'BOOTSTRAP_SECRET_CANARY': 'do-not-inherit'}):
            root = Path(temp)
            (root / 'graph.ttl').write_text(process_graph())
            executor = Executor(root, root / 'state', local=True)
            state = executor.call('initialize', graph_path=str(root/'graph.ttl'))
            result = executor.call('shell', {'command': 'test -z "${BOOTSTRAP_SECRET_CANARY+x}" && printf clean'})
            self.assertEqual(result['stdout'], 'clean')
            new = executor.call('update_state', {'expected_revision': state['revision'], 'add_turtle': '<urn:status> <urn:value> \"Resume\" .', 'reason': 'test'})
            self.assertIn('Resume', executor.call('read_state')['graph'])
            self.assertNotEqual(new['revision'], state['revision'])

    def test_shell_timeout_and_output_limit(self):
        with tempfile.TemporaryDirectory() as temp:
            request = {'workspace': temp, 'timeout': 0.05, 'output_limit': 4,
                       'arguments': {'command': 'printf 123456789; sleep 5'}}
            result = shell_action(request)
            self.assertTrue(result['timed_out'])
            self.assertEqual(result['stdout'], '1234')
            self.assertTrue(result['stdout_truncated'])

    def test_nonterminal_human_input_is_unavailable(self):
        result = ask_human('question', stdin=io.StringIO(), stdout=io.StringIO())
        self.assertEqual(result['status'], 'unavailable')

    def test_no_api_client_retries(self):
        from bootstrap_graph.runtime import OpenAIModel
        with patch('openai.OpenAI') as client:
            OpenAIModel('model', 'dummy')
            self.assertEqual(client.call_args.kwargs['max_retries'], 0)

    def test_privileged_dispatch_uses_fixed_user_and_isolated_python(self):
        from types import SimpleNamespace
        account = SimpleNamespace(pw_uid=12345, pw_name="worker", pw_dir="/srv/worker")
        with patch('os.geteuid', return_value=0), patch('pwd.getpwnam', return_value=account):
            executor = Executor('/tmp', '/tmp/state', worker_user='worker')
        self.assertEqual(executor.command[:4], ['/usr/bin/runuser', '-u', 'worker', '--'])
        self.assertIn('-I', executor.command)
        self.assertNotIn('OPENAI_API_KEY', executor.environment)

    def test_debian_runuser_path_is_supported_without_using_worker_path(self):
        from types import SimpleNamespace
        account = SimpleNamespace(pw_uid=12345, pw_name="worker", pw_dir="/srv/worker")
        with patch('os.geteuid', return_value=0), patch('pwd.getpwnam', return_value=account), \
             patch('bootstrap_graph.executor.Path.is_file', lambda path: str(path) == '/usr/sbin/runuser'):
            executor = Executor('/tmp', '/tmp/state', worker_user='worker')
        self.assertEqual(executor.command[:4], ['/usr/sbin/runuser', '-u', 'worker', '--'])
        with patch('os.geteuid', return_value=0), patch('pwd.getpwnam', return_value=account), \
             patch('bootstrap_graph.executor.Path.is_file', return_value=False):
            with self.assertRaisesRegex(ValueError, 'Install util-linux'):
                Executor('/tmp', '/tmp/state', worker_user='worker')

    def test_unknown_worker_is_a_configuration_error(self):
        with patch('os.geteuid', return_value=0), patch('pwd.getpwnam', side_effect=KeyError):
            with self.assertRaisesRegex(ValueError, 'Unknown worker'):
                Executor('/tmp', '/tmp/state', worker_user='missing')

    @unittest.skipIf(os.geteuid() == 0, 'Same-user mode deliberately refuses root')
    def test_shell_python_uses_host_environment_and_imports_rdflib(self):
        import rdflib
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {'OPENAI_API_KEY': 'dummy-canary'}):
            executor = Executor(temp, Path(temp)/'state', local=True)
            result = executor.call('shell', {'command': "python -c 'import json, os, sys, rdflib; print(json.dumps(dict(executable=sys.executable, prefix=sys.prefix, rdflib=rdflib.__version__, inherited_key=\"OPENAI_API_KEY\" in os.environ)))'"})
        self.assertEqual(result['returncode'], 0, result['stderr'])
        observed = json.loads(result['stdout'])
        self.assertEqual(Path(observed['executable']), Path(sys.executable))
        self.assertEqual(observed['prefix'], sys.prefix)
        self.assertEqual(observed['rdflib'], rdflib.__version__)
        self.assertFalse(observed['inherited_key'])
