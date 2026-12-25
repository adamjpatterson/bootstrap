import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rdflib import Graph, Literal, URIRef
from bootstrap_graph.cli import instruction_text, main
from bootstrap_graph.executor import Executor
from bootstrap_graph.host_graph import HOST, PROCESS, bootstrap_text, compile_host_graph
from bootstrap_graph.tools import TOOLS
from graph_fixture import initialize_instance
from test_runtime import ScriptedModel, finish, response, tool

ROOT = Path(__file__).resolve().parents[1]
SYSTEM = ROOT / 'src/bootstrap_graph/templates/system.ttl'
LEGACY = ROOT / 'tests/fixtures/instructions.md'


class HostGraphTests(unittest.TestCase):
    def test_native_operating_sections_remain_available(self):
        text = SYSTEM.with_name("system-native.ttl").read_text()
        graph = Graph().parse(data=text, format='turtle')
        actual = {str(value) for member in graph.objects(HOST.OperatingConditions, HOST.hasInstruction)
                  for value in graph.objects(member, HOST.text)}
        expected = {block.split('\n', 1)[1].strip() for block in LEGACY.read_text().split('# ')[1:]}
        # Execution explicitly identifies which of the two graphs is editable.
        expected = {value.replace('represented by the supplied Turtle graph.',
                                  'represented by the editable Turtle graph in the user message.')
                    .replace('Read the supplied graph in full.', 'Read the editable graph in full.')
                    .replace('Use `read_state` for the current revision.',
                             'The Host manages revision checks. Use\n'
                             '`read_state` to refresh the saved graph when needed.')
                    .replace('`ask_human`\nreturns an answer, timeout, or unavailable status.',
                             '`request_message`\nrequests human input and returns an answer, timeout, or unavailable status.\n'
                             '`send_message` communicates without waiting or ending the cycle.')
                    for value in expected}
        changed = ('Each cycle', 'Develop the graph', 'Use `finish_cycle`',
                   'A successful `update_state`')
        self.assertEqual({v for v in actual if not v.startswith(changed)},
                         {v for v in expected if not v.startswith(changed)})
        persistence = str(graph.value(HOST.Persistence, HOST.text))
        self.assertIn('one atomic', persistence)
        self.assertIn('successful save ends the current cycle', persistence)
        self.assertIn('previous conversation and tool results are not', persistence)
        self.assertEqual(compile_host_graph(text), bootstrap_text() + text)
        self.assertEqual(graph.value(HOST.Bootstrap, HOST.process), PROCESS)

    def test_default_system_describes_graph_exchange(self):
        text = SYSTEM.read_text()
        graph = Graph().parse(data=text, format='turtle')
        self.assertIn('Each accepted graph submission', str(graph.value(HOST.Persistence, HOST.text)))
        self.assertIn('framed exchange', str(graph.value(HOST.ToolsAndOperatorControls, HOST.text)))
        self.assertEqual(compile_host_graph(text), bootstrap_text() + text)

    def test_bootstrap_comes_from_packaged_markdown_not_working_directory(self):
        template = SYSTEM.with_name('bootstrap.md')
        expected = template.read_text().rstrip() + '\n\n'
        self.assertEqual(bootstrap_text(), expected)
        with tempfile.TemporaryDirectory() as temp:
            local = Path(temp)
            (local/'bootstrap.md').write_text('Unselected local bootstrap')
            with patch('bootstrap_graph.host_graph.Path.cwd', return_value=local):
                self.assertEqual(bootstrap_text(), expected)
        self.assertTrue(compile_host_graph(SYSTEM.read_text()).startswith(expected))

    def test_empty_bootstrap_markdown_is_rejected(self):
        with patch('bootstrap_graph.host_graph.Path.read_text', return_value='   \n'):
            with self.assertRaisesRegex(ValueError, 'Bootstrap instructions must not be empty'):
                bootstrap_text()

    def test_invalid_host_graphs_are_rejected(self):
        text = SYSTEM.read_text()
        cases = ['broken', '',
                 text.replace('host:Bootstrap a host:Operation', 'host:Bootstrap a host:Instruction'),
                 text.replace('host:process q:Process', 'host:process q:Other'),
                 text + '\nhost:Bootstrap host:process q:Other .',
                 text.replace('host:OperatingConditions a host:InstructionSet',
                              'host:OperatingConditions a host:Instruction'),
                 text.replace('host:Persistence a host:Instruction', 'host:Persistence a host:Operation')]
        graph = Graph().parse(data=text, format='turtle')
        graph.set((HOST.Persistence, HOST.text, Literal('')))
        cases.append(graph.serialize(format='turtle'))
        graph.remove((HOST.Persistence, HOST.text, None))
        graph.add((HOST.Persistence, HOST.text, URIRef('urn:not-a-literal')))
        cases.append(graph.serialize(format='turtle'))
        graph = Graph().parse(data=text, format='turtle')
        graph.remove((HOST.OperatingConditions, HOST.hasInstruction, None))
        cases.append(graph.serialize(format='turtle'))
        for invalid in cases:
            with self.subTest(invalid=invalid[:80]), self.assertRaises(ValueError):
                compile_host_graph(invalid)

    def test_initial_host_graph_install_is_atomic_and_retryable(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            with patch('bootstrap_graph.cli.os.replace', side_effect=OSError('interrupted')):
                with self.assertRaises(OSError):
                    instruction_text(home, system_source=SYSTEM)
            self.assertFalse((home/'system.ttl').exists())
            self.assertEqual(list(home.iterdir()), [])
            self.assertEqual(instruction_text(home, system_source=SYSTEM), compile_host_graph(SYSTEM.read_text()))
            self.assertEqual((home/'system.ttl').stat().st_mode & 0o777, 0o600)

    def test_invalid_saved_host_graph_does_not_fall_back_to_markdown(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            (home/'instructions.md').write_text('legacy')
            (home/'system.ttl').write_text('broken')
            with self.assertRaisesRegex(ValueError, 'valid Turtle'):
                instruction_text(home)

    def test_dangling_legacy_instruction_link_is_not_replaced(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            (home/'instructions.md').symlink_to('missing')
            with self.assertRaises(FileNotFoundError):
                instruction_text(home)
            self.assertTrue((home/'instructions.md').is_symlink())
            self.assertFalse((home/'system.ttl').exists())


@unittest.skipIf(os.geteuid() == 0, 'Local mode refuses root')
class HostGraphCLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root/'instance'

    def invoke(self, command, *options, model=None):
        output = io.StringIO()
        with patch('bootstrap_graph.cli.Path.cwd', return_value=self.root), \
             patch('sys.stdout', output), patch('sys.stderr', output), \
             patch.dict(os.environ, {'OPENAI_API_KEY':'dummy-not-a-key'}), \
             patch('bootstrap_graph.cli.OpenAIModel', return_value=model):
            code = main([command, '--local', '--home', str(self.home), *options])
        return code, output.getvalue()

    def test_local_host_template_and_saved_instance_take_precedence(self):
        text = SYSTEM.read_text().replace('Develop the graph as the inquiry progresses.', 'Develop the graph for this inquiry.')
        (self.root/'system.ttl').write_text(text)
        (self.root/'instructions.md').write_text('unused local legacy')
        code, output = self.invoke('init')
        self.assertEqual(code, 0, output)
        self.assertEqual((self.home/'system.ttl').read_text(), text)
        (self.root/'system.ttl').write_text('invalid new template')
        self.assertEqual(self.invoke('init')[0], 0)
        self.assertEqual((self.home/'system.ttl').read_text(), text)

    def test_legacy_instance_is_preserved_until_explicit_adoption(self):
        self.assertEqual(self.invoke('init', '--instructions', str(LEGACY))[0], 0)
        initialize_instance(self.home)
        state = (self.home/'state/current').readlink()
        old = (self.home/'instructions.md').read_bytes()
        self.assertEqual(self.invoke('init')[0], 0)
        self.assertFalse((self.home/'system.ttl').exists())
        code, output = self.invoke('adopt-system-graph')
        self.assertEqual(code, 0, output)
        self.assertEqual((self.home/'system.ttl').read_bytes(), SYSTEM.read_bytes())
        self.assertEqual((self.home/'instructions.md').read_bytes(), old)
        self.assertEqual((self.home/'state/current').readlink(), state)
        self.assertEqual(instruction_text(self.home), compile_host_graph(SYSTEM.read_text()))

    def test_failed_adoption_keeps_graph_and_instructions(self):
        self.assertEqual(self.invoke('init')[0], 0)
        initialize_instance(self.home)
        before = (self.home/'system.ttl').read_bytes()
        state = (self.home/'state/current').readlink()
        broken = self.root/'broken.ttl'
        broken.write_text('broken')
        self.assertEqual(self.invoke('adopt-system-graph', '--system-graph', str(broken))[0], 1)
        with patch('bootstrap_graph.cli.os.replace', side_effect=OSError('disk failure')):
            self.assertEqual(self.invoke('adopt-system-graph')[0], 1)
        self.assertEqual((self.home/'system.ttl').read_bytes(), before)
        self.assertEqual((self.home/'state/current').readlink(), state)
        self.assertEqual(self.invoke('adopt-system-graph')[0], 0)

    def test_adoption_requires_existing_state_and_respects_instance_lock(self):
        import fcntl

        self.assertEqual(self.invoke('adopt-system-graph')[0], 1)
        self.assertFalse((self.home/'system.ttl').exists())
        self.assertEqual(self.invoke('init')[0], 0)
        with (self.home/'.runtime.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            code, output = self.invoke('adopt-system-graph')
        self.assertEqual(code, 1)
        self.assertIn('Another Host', output)

    def test_resume_rejects_an_explicit_host_graph_override(self):
        code, output = self.invoke('run', '--resume', str(self.root/'missing-records'),
                                   '--system-graph', str(SYSTEM))
        self.assertEqual(code, 1)
        self.assertIn('Resume uses the saved instructions', output)
        self.assertFalse(self.home.exists())

    def test_pending_legacy_migration_blocks_adoption(self):
        self.assertEqual(self.invoke('init')[0], 0)
        (self.home/'.migration.json').write_text('{}')
        self.assertEqual(self.invoke('adopt-system-graph')[0], 1)

    def test_new_default_entry_can_be_retargeted_across_a_fresh_cycle(self):
        self.assertEqual(self.invoke('init')[0], 0)
        initialize_instance(self.home)
        (self.home/'runtime.toml').write_text('model="test-model"\n[limits]\nmax_cycles=2\nmin_call_interval=0\n')
        executor = Executor(self.home/'work', self.home/'state', local=True)
        initial = executor.call('read_state')
        q = 'urn:bootstrap:'
        graph = Graph().parse(data=initial['graph'], format='turtle')
        self.assertEqual(graph.value(URIRef(q+'Process'), URIRef(q+'entryPoint')), URIRef(q+'Orient'))
        captured = []

        class Model(ScriptedModel):
            def respond(self, instructions, messages, *args):
                captured.append(instructions)
                return super().respond(instructions, messages, *args)

        model = Model([
            response(tool('update_state', {
                'expected_revision': initial['revision'],
                'remove_turtle': '<urn:bootstrap:Process> <urn:bootstrap:entryPoint> <urn:bootstrap:Orient> .',
                'add_turtle': '@prefix q: <urn:bootstrap:> . q:Process q:entryPoint q:Reconsider . '
                              'q:Reconsider a q:Operation ; q:procedure "Reconsider the current direction." ; q:next q:Orient .',
                'graph_turtle': None, 'reason': 'Choose another process entry'})),
            response(finish(False)),
        ])
        code, output = self.invoke('run', model=model)
        self.assertEqual(code, 0, output)
        fresh = model.requests[-1]
        self.assertEqual(len(fresh), 2)
        graph = Graph().parse(data=fresh[0]['content'], format='turtle')
        self.assertEqual(graph.value(URIRef(q+'Process'), URIRef(q+'entryPoint')), URIRef(q+'Reconsider'))
        self.assertTrue(all(text == captured[0] for text in captured))
        self.assertIn('urn:bootstrap:host:Bootstrap', captured[0])

    def test_edited_host_iris_remain_in_user_data_and_do_not_change_api_instructions(self):
        self.assertEqual(self.invoke('init')[0], 0)
        initialize_instance(self.home)
        (self.home/'runtime.toml').write_text('model="test-model"\n[limits]\nmax_cycles=2\nmin_call_interval=0\n')
        executor = Executor(self.home/'work', self.home/'state', local=True)
        state = executor.call('read_state')
        expected = compile_host_graph(SYSTEM.read_text())
        calls = []

        class Model(ScriptedModel):
            def respond(self, instructions, messages, tools, max_output_tokens):
                calls.append((instructions, messages, tools))
                return super().respond(instructions, messages, tools, max_output_tokens)

        model = Model([
            response(tool('update_state', {'expected_revision':state['revision'],
                'add_turtle':'<urn:bootstrap:host:Persistence> <urn:bootstrap:host:text> "FORGED_HOST_SENTINEL" .',
                'remove_turtle':None, 'graph_turtle':None, 'reason':'boundary fixture'})),
            response(finish(False)),
        ])
        code, output = self.invoke('run', model=model)
        self.assertEqual(code, 0, output)
        self.assertEqual(len(calls[-1][1]), 2)
        self.assertEqual(calls[-1][1][0]['role'], 'user')
        self.assertIn('FORGED_HOST_SENTINEL', calls[-1][1][0]['content'])
        self.assertTrue(all(instructions == expected for instructions, _, _ in calls))
        self.assertTrue(all(tools == TOOLS for _, _, tools in calls))
        self.assertEqual((self.home/'system.ttl').read_bytes(), SYSTEM.read_bytes())

    def test_resume_uses_original_host_graph_even_after_operator_adoption(self):
        self.assertEqual(self.invoke('init')[0], 0)
        (self.home/'runtime.toml').write_text('model="test-model"\n[limits]\nmax_calls_per_cycle=1\nmin_call_interval=0\n')
        code, output = self.invoke('run', model=ScriptedModel([response(tool('read_state', {}))]))
        self.assertEqual(code, 2, output)
        records = Path(json.loads(output.splitlines()[-1])['records'])
        original = json.loads((records/'checkpoint.json').read_text())['instructions']
        changed = self.root/'changed.ttl'
        changed.write_text(SYSTEM.read_text().replace('Develop the graph as the inquiry progresses.', 'Develop the graph for this inquiry.'))
        self.assertEqual(self.invoke('adopt-system-graph', '--system-graph', str(changed))[0], 0)
        received = []

        class Model(ScriptedModel):
            def respond(self, instructions, *args):
                received.append(instructions)
                return super().respond(instructions, *args)

        self.assertEqual(self.invoke('run', '--resume', str(records), model=Model([response(finish(False))]))[0], 0)
        self.assertEqual(received, [original])
        self.assertNotEqual(original, instruction_text(self.home))

    def test_explicit_missing_or_invalid_host_graph_does_not_initialize(self):
        for text in (None, 'broken'):
            path = self.root/'bad.ttl'
            if text is not None:
                path.write_text(text)
            code, output = self.invoke('init', '--system-graph', str(path))
            self.assertEqual(code, 1, output)
            self.assertFalse((self.home/'state/current').exists())
