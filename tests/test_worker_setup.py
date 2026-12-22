"""Explicit worker defaults preserve prepared configuration and local behavior."""
import io
import json
import os
from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from bootstrap_graph.cli import main, prepare_worker_directories
from bootstrap_graph.defaults import runtime_text
from bootstrap_graph.web import Panel


class WorkerSetupTests(unittest.TestCase):
    def test_default_worker_is_a_top_level_setting(self):
        default = runtime_text()
        selected = tomllib.loads(runtime_text('bootstrap-worker'))
        self.assertEqual(selected['worker_user'], 'bootstrap-worker')
        self.assertNotIn('worker_user', selected['limits'])
        self.assertEqual(runtime_text(), default)
        with self.assertRaises(ValueError):
            runtime_text(' ')

    def test_panel_default_does_not_replace_existing_configuration(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            panel = Panel(home, local=False, worker_user='bootstrap-worker')
            self.assertEqual(panel.configuration()['values']['worker_user'], 'bootstrap-worker')
            (home/'runtime.toml').write_text('worker_user="other-worker"\n')
            self.assertEqual(panel.configuration()['values']['worker_user'], 'other-worker')
            self.assertEqual((home/'runtime.toml').read_text(), 'worker_user="other-worker"\n')
        with self.assertRaises(ValueError):
            Panel(None, local=True, worker_user='bootstrap-worker')

    def test_existing_cli_configuration_requires_an_explicit_edit(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            text = 'worker_user="other-worker"\n'
            (home/'runtime.toml').write_text(text)
            output = io.StringIO()
            with patch('sys.stdout', output), patch('bootstrap_graph.cli.Executor') as executor:
                self.assertEqual(main(['init','--home',temp,'--worker-user','bootstrap-worker','--json']),1)
                executor.assert_not_called()
            self.assertIn('different worker', json.loads(output.getvalue())['error']['message'])
            self.assertEqual((home/'runtime.toml').read_text(), text)

    def test_worker_default_is_not_a_run_override_or_local_mode(self):
        for options in (['run'], ['init','--local']):
            output = io.StringIO()
            with patch('sys.stdout', output), patch('bootstrap_graph.cli.Executor') as executor:
                self.assertEqual(main([*options,'--worker-user','bootstrap-worker','--json']),1)
                executor.assert_not_called()
            self.assertEqual(json.loads(output.getvalue())['status'],'error')

    def test_serve_passes_the_explicit_default(self):
        with patch('bootstrap_graph.web.serve', return_value=0) as serve:
            self.assertEqual(main(['--serve','--worker-user','bootstrap-worker']),0)
        self.assertEqual(serve.call_args.kwargs['worker_user'],'bootstrap-worker')

    @unittest.skipIf(os.geteuid()==0, 'Test expects an unprivileged temporary home')
    def test_privileged_preparation_rejects_a_worker_owned_home(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as temp, patch('bootstrap_graph.cli.os.geteuid', return_value=0), \
             patch('bootstrap_graph.cli.pwd.getpwnam', return_value=SimpleNamespace(pw_uid=10001,pw_gid=10001)):
            home = Path(temp)
            executor = SimpleNamespace(worker_user='bootstrap-worker', state_dir=home/'state',workspace=home/'work')
            with self.assertRaises(ValueError):
                prepare_worker_directories(home,executor)
            self.assertEqual(list(home.iterdir()),[])
