import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bootstrap_graph.cli import main
from bootstrap_graph.executor import Executor
from graph_fixture import configure_graph_exchange, initialize_instance
from graph_script import ScriptedModel, finish, response, tool

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT/'src/bootstrap_graph/templates'
LEGACY_INSTRUCTIONS = ROOT/'tests/fixtures/instructions.md'


@unittest.skipIf(os.geteuid() == 0, 'Local mode deliberately refuses root')
class InstanceHomeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def invoke(self, command, home, *extra):
        if (command == 'init' and '--instructions' in extra and not (home/'runtime.toml').exists()
                and not (self.root/'runtime.example.toml').exists()):
            configure_graph_exchange(home)
        args = [command, '--local', '--home', str(home), *extra]
        output = io.StringIO()
        with patch('sys.stdout', output), patch('sys.stderr', io.StringIO()):
            code = main(args)
        return code, output.getvalue()

    def initial_inputs(self):
        return ['--graph', str(TEMPLATES/'graph.ttl'), '--instructions', str(LEGACY_INSTRUCTIONS)]

    def config(self, home, extra=''):
        home.mkdir(parents=True, exist_ok=True)
        (home/'runtime.toml').write_text('model="test-model"\nexecution_protocol="graph"\n' + extra +
            '\n[limits]\nmax_calls_per_cycle=1\nmin_call_interval=0\n')
        self.assertEqual(self.invoke('init', home, *self.initial_inputs())[0], 0)

    def test_interrupted_instruction_install_can_be_retried(self):
        from bootstrap_graph.cli import instruction_text

        home = self.root / "instance"
        home.mkdir()
        target = home / "instructions.md"
        original_replace = os.replace

        def fail_install(source, destination):
            if Path(destination) == target:
                self.assertEqual(Path(source).read_text(), LEGACY_INSTRUCTIONS.read_text())
                raise OSError("simulated interrupted installation")
            return original_replace(source, destination)

        with patch("bootstrap_graph.cli.os.replace", side_effect=fail_install):
            with self.assertRaisesRegex(OSError, "interrupted installation"):
                instruction_text(home, LEGACY_INSTRUCTIONS)
        self.assertFalse(target.exists())
        self.assertEqual(list(home.iterdir()), [])
        text = instruction_text(home, LEGACY_INSTRUCTIONS)
        self.assertEqual(text, LEGACY_INSTRUCTIONS.read_text())
        self.assertEqual(target.read_text(), text)
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)

    def test_two_homes_have_independent_revisions_and_workspaces(self):
        homes = [self.root/'first', self.root/'second']
        for home in homes:
            code, _ = self.invoke('init', home, *self.initial_inputs())
            self.assertEqual(code, 0)
            self.assertFalse((home/'state/current').exists())
            initialize_instance(home)
            self.assertTrue((home/'work').is_dir())
            self.assertTrue((home/'instructions.md').is_file())
        first = Executor(homes[0]/'work', homes[0]/'state', local=True)
        second = Executor(homes[1]/'work', homes[1]/'state', local=True)
        before = second.call('read_state')
        state = first.call('read_state')
        first.call('update_state', {'expected_revision': state['revision'],
                                   'add_turtle': '<urn:instance> <urn:changed> true .', 'reason': 'test'})
        self.assertEqual(second.call('read_state'), before)
        self.assertNotEqual(state['revision'], before['revision'])

    def test_run_uses_instance_config_instructions_and_local_records(self):
        home = self.root/'instance'
        self.config(home)
        model = ScriptedModel([response(finish(False))])
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'dummy-not-a-key'}), \
             patch('bootstrap_graph.cli.OpenAIModel', return_value=model), \
             patch('pathlib.Path.home', side_effect=AssertionError('No global state directory')):
            code, output = self.invoke('run', home)
        self.assertEqual(code, 0)
        result = json.loads(output.splitlines()[-1])
        self.assertEqual(Path(result['records']).parent, home/'records')
        self.assertTrue((home/'state/current/graph.ttl').is_file())
        self.assertEqual((home/'instructions.md').read_text(), LEGACY_INSTRUCTIONS.read_text())
        # The model is instructed to revise the graph; the runtime does not enforce an edit.
        self.assertEqual(len(list((home/'state/revisions').iterdir())), 2)

    def test_workspace_setting_is_relative_to_instance_configuration(self):
        home = self.root/'instance'
        self.config(home, 'workspace="task-files"\n')
        model = ScriptedModel([response(finish(False))])
        with patch.dict(os.environ, {'OPENAI_API_KEY':'dummy'}), \
             patch('bootstrap_graph.cli.OpenAIModel', return_value=model):
            code, _ = self.invoke('run', home)
        self.assertEqual(code, 0)
        self.assertTrue((home/'task-files').is_dir())
        self.assertFalse((home/'work').exists())

    def test_relocated_home_can_resume_without_replaying_tools(self):
        home = self.root/'original'
        self.config(home)
        model = ScriptedModel([response(tool('shell', {'command': 'printf once >> marker'}))])
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'dummy-not-a-key'}), \
             patch('bootstrap_graph.cli.OpenAIModel', return_value=model):
            code, output = self.invoke('run', home)
        self.assertEqual(code, 2)
        old_records = Path(json.loads(output.splitlines()[-1])['records'])
        moved = self.root/'relocated'
        shutil.move(str(home), moved)
        records = moved/'records'/old_records.name
        model = ScriptedModel([response(finish(False))])
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'dummy-not-a-key'}), \
             patch('bootstrap_graph.cli.OpenAIModel', return_value=model):
            code, _ = self.invoke('run', moved, '--resume', str(records))
        self.assertEqual(code, 0)
        self.assertEqual((moved/'work/marker').read_text(), 'once')
        self.assertIn('once', json.dumps(model.requests[0]))

    def test_old_flat_state_is_not_silently_replaced(self):
        home = self.root/'legacy'
        home.mkdir()
        executor = Executor(self.root, home, local=True)
        state = executor.call('initialize', graph_path=str(TEMPLATES/'graph.ttl'))
        code, _ = self.invoke('init', home, *self.initial_inputs())
        self.assertEqual(code, 1)
        self.assertEqual(executor.call('read_state'), state)
        self.assertFalse((home/'state/current').exists())

    def test_init_copies_template_then_run_preserves_existing_files(self):
        template = self.root/'runtime.example.toml'
        template.write_text('model="test-model"\nexecution_protocol="graph"\n[limits]\nmax_calls_per_cycle=1\nmin_call_interval=0\n')
        home = self.root/'new-instance'
        with patch('bootstrap_graph.cli.Path.cwd', return_value=self.root), \
             patch.dict(os.environ, {'OPENAI_API_KEY': 'dummy-not-a-key'}):
            self.assertEqual(self.invoke('init', home, *self.initial_inputs())[0], 0)
            model = ScriptedModel([response(finish(False))])
            with patch('bootstrap_graph.cli.OpenAIModel', return_value=model):
                code, _ = self.invoke('run', home)
            self.assertEqual(code, 0)
            self.assertEqual(len(model.requests), 1)
            self.assertEqual((home/'runtime.toml').read_bytes(), template.read_bytes())
            graph = (home/'state/current/graph.ttl').read_bytes()
            instructions = (home/'instructions.md').read_bytes()
            config = (home/'runtime.toml').read_bytes()
            revision = (home/'state/current').readlink()
            template.write_text('invalid replacement template')
            model = ScriptedModel([response(finish(False))])
            with patch('bootstrap_graph.cli.OpenAIModel', return_value=model):
                code, _ = self.invoke('run', home)
            self.assertEqual(code, 0)
            self.assertEqual((home/'runtime.toml').read_bytes(), config)
            self.assertEqual((home/'instructions.md').read_bytes(), instructions)
            self.assertEqual((home/'state/current/graph.ttl').read_bytes(), graph)
            self.assertEqual((home/'state'/revision/'graph.ttl').read_bytes(), graph)

    def test_missing_explicit_configuration_is_not_created(self):
        home = self.root/'instance'
        config = self.root/'missing.toml'
        with patch('bootstrap_graph.cli.OpenAIModel') as model:
            code, _ = self.invoke('run', home, '--config', str(config))
        self.assertEqual(code, 1)
        self.assertFalse(config.exists())
        self.assertFalse((home/'runtime.toml').exists())
        model.assert_not_called()

    def test_missing_local_template_uses_packaged_default(self):
        home = self.root/'instance'
        class GraphModel(ScriptedModel):
            def respond_request(inner, request):
                inner.requests.append(request['input'])
                return next(inner.responses)
        model = GraphModel([{'status':'completed','output':[{'type':'message','role':'assistant','content':[{'type':'output_text','text':'# stop\n'}]}]}])
        with patch('bootstrap_graph.cli.Path.cwd', return_value=self.root), \
             patch.dict(os.environ, {'OPENAI_API_KEY':'dummy-not-a-key'}), \
             patch('bootstrap_graph.cli.OpenAIModel', return_value=model):
            self.assertEqual(self.invoke('init', home)[0], 0)
            code, _ = self.invoke('run', home)
        self.assertEqual(code, 0)
        self.assertEqual((home/'runtime.toml').read_bytes(), (TEMPLATES/'runtime.example.toml').read_bytes())
        self.assertEqual(len(model.requests), 1)

    def test_resume_does_not_create_a_configuration_from_the_template(self):
        home = self.root/'instance'
        with patch('bootstrap_graph.cli.OpenAIModel') as model:
            code, _ = self.invoke('run', home, '--resume', str(self.root/'old-records'))
        self.assertEqual(code, 1)
        self.assertFalse((home/'runtime.toml').exists())
        model.assert_not_called()

    def test_run_without_init_creates_no_inputs_or_model_calls(self):
        template = self.root/'runtime.example.toml'
        template.write_text('model="test-model"\nexecution_protocol="graph"\n')
        home = self.root/'instance'
        with patch('bootstrap_graph.cli.Path.cwd', return_value=self.root), \
             patch.dict(os.environ, {}, clear=True), patch('bootstrap_graph.cli.OpenAIModel') as model:
            code, _ = self.invoke('run', home)
        self.assertEqual(code, 1)
        self.assertFalse(home.exists())
        model.assert_not_called()

    def test_broken_configuration_symlink_is_preserved(self):
        home = self.root/'instance'
        home.mkdir()
        (home/'runtime.toml').symlink_to('missing.toml')
        with patch('bootstrap_graph.cli.OpenAIModel') as model:
            code, _ = self.invoke('run', home)
        self.assertEqual(code, 1)
        self.assertTrue((home/'runtime.toml').is_symlink())
        self.assertEqual((home/'runtime.toml').readlink(), Path('missing.toml'))
        model.assert_not_called()
