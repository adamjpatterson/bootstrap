import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bootstrap.cli import main
from bootstrap.executor import Executor
from test_runtime import ScriptedModel, finish, response, tool

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipIf(os.geteuid() == 0, 'Local mode deliberately refuses root')
class EntityHomeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def invoke(self, command, home, *extra):
        args = [command, '--local', '--home', str(home), *extra]
        output = io.StringIO()
        with patch('sys.stdout', output), patch('sys.stderr', io.StringIO()):
            code = main(args)
        return code, output.getvalue()

    def initial_inputs(self):
        return ['--graph', str(ROOT/'graph.ttl'), '--seed', str(ROOT/'bootstrap.txt'),
                '--instructions', str(ROOT/'instructions.md')]

    def config(self, home, extra=''):
        home.mkdir(parents=True, exist_ok=True)
        (home/'runtime.toml').write_text('model="test-model"\n' + extra +
            '\n[limits]\nmax_calls_per_cycle=1\nmin_call_interval=0\n')

    def test_two_homes_have_independent_revisions_and_workspaces(self):
        homes = [self.root/'first', self.root/'second']
        for home in homes:
            code, _ = self.invoke('init', home, *self.initial_inputs())
            self.assertEqual(code, 0)
            self.assertTrue((home/'work').is_dir())
            self.assertTrue((home/'instructions.md').is_file())
        first = Executor(homes[0]/'work', homes[0]/'state', local=True)
        second = Executor(homes[1]/'work', homes[1]/'state', local=True)
        before = second.call('read_state')
        state = first.call('read_state')
        first.call('update_state', {'expected_revision': state['revision'],
                                   'seed': 'Changed first entity.', 'reason': 'test'})
        self.assertEqual(second.call('read_state'), before)
        self.assertNotEqual(state['revision'], before['revision'])

    def test_run_uses_entity_config_instructions_and_local_records(self):
        home = self.root/'entity'
        self.config(home)
        model = ScriptedModel([response(finish(False))])
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'dummy-not-a-key'}), \
             patch('bootstrap.cli.OpenAIModel', return_value=model), \
             patch('pathlib.Path.home', side_effect=AssertionError('No global state directory')):
            code, output = self.invoke('run', home, *self.initial_inputs())
        self.assertEqual(code, 0)
        result = json.loads(output.splitlines()[-1])
        self.assertEqual(Path(result['records']).parent, home/'records')
        self.assertTrue((home/'state/current/graph.ttl').is_file())
        self.assertEqual((home/'instructions.md').read_text(), (ROOT/'instructions.md').read_text())
        # The model is instructed to revise the graph; the runtime does not enforce an edit.
        self.assertEqual(len(list((home/'state/revisions').iterdir())), 1)

    def test_workspace_setting_is_relative_to_entity_configuration(self):
        home = self.root/'entity'
        self.config(home, 'workspace="task-files"\n')
        code, _ = self.invoke('init', home, *self.initial_inputs())
        self.assertEqual(code, 0)
        self.assertTrue((home/'task-files').is_dir())
        self.assertFalse((home/'work').exists())

    def test_relocated_home_can_resume_without_replaying_tools(self):
        home = self.root/'original'
        self.config(home)
        model = ScriptedModel([response(tool('shell', {'command': 'printf once >> marker'}))])
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'dummy-not-a-key'}), \
             patch('bootstrap.cli.OpenAIModel', return_value=model):
            code, output = self.invoke('run', home, *self.initial_inputs())
        self.assertEqual(code, 2)
        old_records = Path(json.loads(output.splitlines()[-1])['records'])
        moved = self.root/'relocated'
        shutil.move(str(home), moved)
        records = moved/'records'/old_records.name
        model = ScriptedModel([response(finish(False))])
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'dummy-not-a-key'}), \
             patch('bootstrap.cli.OpenAIModel', return_value=model):
            code, _ = self.invoke('run', moved, '--resume', str(records))
        self.assertEqual(code, 0)
        self.assertEqual((moved/'work/marker').read_text(), 'once')
        self.assertIn('once', json.dumps(model.requests[0]))

    def test_old_flat_state_is_not_silently_replaced(self):
        home = self.root/'legacy'
        home.mkdir()
        executor = Executor(self.root, home, local=True)
        state = executor.call('initialize', graph_path=str(ROOT/'graph.ttl'), seed_path=str(ROOT/'bootstrap.txt'))
        code, _ = self.invoke('init', home, *self.initial_inputs())
        self.assertEqual(code, 1)
        self.assertEqual(executor.call('read_state'), state)
        self.assertFalse((home/'state/current').exists())
