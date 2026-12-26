import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rdflib import Graph, URIRef
from bootstrap_graph.cli import main, parser
from bootstrap_graph.executor import Executor
from graph_fixture import configure_graph_exchange, initialize_instance, process_graph
from graph_script import ScriptedModel, finish, response

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT/'src/bootstrap_graph/templates'


@unittest.skipIf(os.geteuid()==0, 'Local mode refuses root')
class OperatorInputTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root/'instance'

    def invoke(self, command, *options, model=None, key=True):
        if command == 'init' and not (self.home/'runtime.toml').exists():
            configure_graph_exchange(self.home)
        output = io.StringIO()
        with patch('bootstrap_graph.cli.Path.cwd', return_value=self.root), \
             patch('sys.stdout', output), patch('sys.stderr', output), \
             patch.dict(os.environ, {'OPENAI_API_KEY':'dummy'} if key else {}, clear=True), \
             patch('bootstrap_graph.cli.OpenAIModel', return_value=model) as client:
            code = main([command,'--local','--home',str(self.home),*options])
        return code, output.getvalue(), client

    def test_prepare_command_is_removed(self):
        with patch('sys.stderr',io.StringIO()), self.assertRaises(SystemExit) as stopped:
            parser().parse_args(['prepare','--local'])
        self.assertEqual(stopped.exception.code,2)

    def test_init_with_purpose_preserves_exact_text_without_api_calls(self):
        from rdflib.namespace import RDFS
        purpose = 'Investigate "quoted" ideas.\nPreserve café and \\ paths.'
        code, output, client = self.invoke('init', '--purpose', purpose, key=False)
        self.assertEqual(code, 0, output)
        client.assert_not_called()
        graph = Graph().parse(self.home/'initial-graph.ttl', format='turtle')
        self.assertEqual(str(graph.value(URIRef('urn:bootstrap:Purpose'), RDFS.comment)), purpose)
        self.assertFalse((self.home/'state').exists())

    def test_first_run_receives_purpose_after_init(self):
        from rdflib.namespace import RDFS
        captured = []
        class Model(ScriptedModel):
            def respond(self, instructions, messages, *args):
                captured.append(messages[0]['content'])
                return super().respond(instructions, messages, *args)
        self.assertEqual(self.invoke('init', '--purpose', 'Study continuity.')[0], 0)
        model = Model([response(finish(False))])
        code, output, _ = self.invoke('run', model=model)
        self.assertEqual(code, 0, output)
        graph = Graph().parse(data=captured[0], format='turtle')
        self.assertEqual(str(graph.value(URIRef('urn:bootstrap:Purpose'), RDFS.comment)), 'Study continuity.')

    def test_purpose_cannot_replace_prepared_seed(self):
        self.assertEqual(self.invoke('init')[0], 0)
        seed = (self.home/'initial-graph.ttl').read_bytes()
        for command in ('init', 'run'):
            code, output, client = self.invoke(command, '--purpose', 'Replacement')
            self.assertEqual(code, 1, output)
            client.assert_not_called()
            self.assertEqual((self.home/'initial-graph.ttl').read_bytes(), seed)

    def test_purpose_cannot_replace_active_state_without_seed(self):
        self.assertEqual(self.invoke('init')[0], 0)
        initialize_instance(self.home)
        seed = self.home/'initial-graph.ttl'
        seed.unlink()
        executor = Executor(self.home/'work', self.home/'state', local=True)
        before = executor.call('read_state')
        code, output, _ = self.invoke('init', '--purpose', 'Replacement')
        self.assertEqual(code, 1, output)
        self.assertFalse(seed.exists())
        self.assertEqual(executor.call('read_state')['revision'], before['revision'])

    def test_purpose_requires_subject_in_custom_graph(self):
        source = self.root/'custom.ttl'
        source.write_text(process_graph())
        code, output, _ = self.invoke('init', '--graph', str(source), '--purpose', 'New purpose')
        self.assertEqual(code, 1, output)
        self.assertIn('must define urn:bootstrap:Purpose', output)
        self.assertFalse((self.home/'initial-graph.ttl').exists())

    def test_purpose_rejects_empty_text_unsupported_commands_and_resume(self):
        for command, options in [('init', ['--purpose', '  ']),
                                 ('inspect', ['--purpose', 'Task']),
                                 ('run', ['--purpose', 'Task', '--resume', str(self.root/'records')])]:
            with self.subTest(command=command, options=options):
                code, output, client = self.invoke(command, *options)
                self.assertEqual(code, 1, output)
                client.assert_not_called()

    def test_init_exposes_inputs_without_state_or_api_calls(self):
        code, output, client = self.invoke('init', key=False)
        self.assertEqual(code, 0, output)
        client.assert_not_called()
        for name in ('bootstrap.md','system.ttl','initial-graph.ttl','runtime.toml'):
            self.assertTrue((self.home/name).is_file(), name)
            self.assertEqual((self.home/name).stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.home/'bootstrap.md').read_bytes(),(TEMPLATES/'bootstrap.md').read_bytes())
        self.assertFalse((self.home/'state').exists())
        self.assertFalse((self.home/'records').exists())
        self.assertEqual(json.loads(output)['initial_graph'],str(self.home/'initial-graph.ttl'))

    def test_operator_edits_apply_on_first_run_and_inputs_stay_unchanged(self):
        self.assertEqual(self.invoke('init')[0], 0)
        bootstrap = 'Read these operating conditions, then enter host:Bootstrap.\n'
        (self.home/'bootstrap.md').write_text(bootstrap)
        system = (self.home/'system.ttl').read_text().replace('Each cycle, develop', 'For this inquiry, develop')
        (self.home/'system.ttl').write_text(system)
        (self.home/'initial-graph.ttl').write_text(process_graph('urn:PreparedStart'))
        (self.home/'runtime.toml').write_text('model="test-model"\nexecution_protocol="graph"\n[limits]\nmin_call_interval=0\n')
        captured = []

        class Model(ScriptedModel):
            def respond(self, instructions, *args):
                captured.append(instructions)
                return super().respond(instructions,*args)

        before = {name:(self.home/name).read_bytes() for name in
                  ('bootstrap.md','system.ttl','initial-graph.ttl','runtime.toml')}
        model = Model([response(finish(False))])
        code, output, _ = self.invoke('run',model=model)
        self.assertEqual(code, 0, output)
        self.assertEqual(captured,[bootstrap.rstrip()+'\n\n'+system+'\n\n'+(TEMPLATES/'exchange.md').read_text()])
        self.assertIn('urn:PreparedStart',model.requests[0][0]['content'])
        for name,data in before.items():
            self.assertEqual((self.home/name).read_bytes(),data)

    def test_editing_seed_does_not_reset_or_block_active_state(self):
        self.assertEqual(self.invoke('init')[0],0)
        initialize_instance(self.home)
        current=(self.home/'state/current').readlink()
        (self.home/'initial-graph.ttl').write_text('invalid unused seed')
        self.assertEqual(self.invoke('run',model=ScriptedModel([response(finish(False))]))[0],0)
        self.assertTrue((self.home/'state'/current/'graph.ttl').is_file())
        self.assertNotIn('invalid unused seed',(self.home/'state/current/graph.ttl').read_text())
        (self.home/'initial-graph.ttl').unlink()
        (self.home/'initial-graph.ttl').symlink_to('missing')
        self.assertEqual(self.invoke('run',model=ScriptedModel([response(finish(False))]))[0],0)
        self.assertTrue((self.home/'state'/current/'graph.ttl').is_file())
        self.assertNotIn('invalid unused seed',(self.home/'state/current/graph.ttl').read_text())

    def test_external_graph_reads_stay_with_worker_and_relative_links_survive(self):
        source=self.root/'source.ttl'
        source.write_text(process_graph(extra='<urn:item> <urn:source> <materials/doc.txt> .'))
        original=Path.read_text
        def deny_host_source_read(path,*args,**kwargs):
            if path==source:
                raise AssertionError('Host must not read an external graph file')
            return original(path,*args,**kwargs)
        with patch('pathlib.Path.read_text',deny_host_source_read):
            code,output,_=self.invoke('init','--graph',str(source))
        self.assertEqual(code,0,output)
        source.unlink()
        initialize_instance(self.home)
        graph=Graph().parse(self.home/'state/current/graph.ttl',format='turtle')
        self.assertIn((URIRef('urn:item'),URIRef('urn:source'),URIRef((self.root/'materials/doc.txt').as_uri())),graph)

    def test_run_rejects_missing_inputs_without_recreating_them(self):
        for name in ('runtime.toml', 'system.ttl', 'bootstrap.md', 'initial-graph.ttl'):
            with self.subTest(name=name):
                self.assertEqual(self.invoke('init')[0], 0)
                missing = self.home/name
                missing.unlink()
                code, output, client = self.invoke('run')
                self.assertEqual(code, 1, output)
                self.assertIn('run init first', output)
                client.assert_not_called()
                self.assertFalse(missing.exists())
                self.assertFalse((self.home/'state/current').exists())

    def test_run_preserves_active_state_without_recreating_missing_seed(self):
        self.assertEqual(self.invoke('init')[0], 0)
        initialize_instance(self.home)
        seed = self.home/'initial-graph.ttl'
        seed.unlink()
        current = (self.home/'state/current').readlink()
        code, output, _ = self.invoke('run', model=ScriptedModel([response(finish(False))]))
        self.assertEqual(code, 0, output)
        self.assertFalse(seed.exists())
        self.assertTrue((self.home/'state'/current/'graph.ttl').is_file())
        self.assertIn('q:Orient',(self.home/'state/current/graph.ttl').read_text())

    def test_run_rejects_unreviewed_graph_and_purpose_arguments(self):
        self.assertEqual(self.invoke('init')[0], 0)
        for flag, value in [('--graph', str(TEMPLATES/'graph.ttl')), ('--purpose', 'Another task')]:
            with self.subTest(flag=flag):
                code, output, client = self.invoke('run', flag, value)
                self.assertEqual(code, 1, output)
                client.assert_not_called()

    def test_missing_seed_is_not_reconstructed_from_a_developed_graph(self):
        self.assertEqual(self.invoke('init')[0],0)
        initialize_instance(self.home)
        executor=Executor(self.home/'work',self.home/'state',local=True)
        current=executor.call('read_state')
        revised=executor.call('update_state',{'expected_revision':current['revision'],
            'graph_turtle':process_graph('urn:Later'),'reason':'test'})
        (self.home/'initial-graph.ttl').unlink()
        self.assertEqual(self.invoke('init')[0],0)
        seed=Graph().parse(self.home/'initial-graph.ttl',format='turtle')
        self.assertEqual(set(seed),set(Graph().parse(TEMPLATES/'graph-exchange-graph.ttl',format='turtle')))
        self.assertEqual(executor.call('read_state'),revised)

    def test_init_preserves_existing_inputs_and_active_state(self):
        self.assertEqual(self.invoke('init')[0],0)
        initialize_instance(self.home)
        inputs=('bootstrap.md','system.ttl','initial-graph.ttl','runtime.toml')
        before={name:(self.home/name).read_bytes() for name in inputs}
        current=(self.home/'state/current').readlink()
        code,output,client=self.invoke('init','--graph',str(self.root/'missing'))
        self.assertEqual(code,0,output)
        client.assert_not_called()
        for name,data in before.items():
            self.assertEqual((self.home/name).read_bytes(),data)
        self.assertTrue((self.home/'state'/current/'graph.ttl').is_file())
        self.assertNotIn('invalid unused seed',(self.home/'state/current/graph.ttl').read_text())

    def test_damaged_state_is_not_treated_as_uninitialized(self):
        self.assertEqual(self.invoke('init')[0],0)
        initialize_instance(self.home)
        current=self.home/'state/current'
        current.unlink()
        current.symlink_to('revisions/missing')
        revisions=set((self.home/'state/revisions').iterdir())
        code,output,_=self.invoke('run')
        self.assertEqual(code,1,output)
        self.assertIn('Active state link is broken',output)
        self.assertEqual(current.readlink(),Path('revisions/missing'))
        self.assertEqual(set((self.home/'state/revisions').iterdir()),revisions)

    def test_resume_retains_bootstrap_from_checkpoint_after_operator_edit(self):
        self.assertEqual(self.invoke('init')[0],0)
        (self.home/'runtime.toml').write_text('model="test-model"\nexecution_protocol="graph"\n[limits]\nmax_calls_per_cycle=1\nmin_call_interval=0\n')
        from graph_script import tool
        code,output,_=self.invoke('run',model=ScriptedModel([response(tool('read_state',{}))]))
        self.assertEqual(code,2,output)
        records=Path(json.loads(output.splitlines()[-1])['records'])
        original=json.loads((records/'checkpoint.json').read_text())['instructions']
        (self.home/'bootstrap.md').write_text('')
        captured=[]
        class Model(ScriptedModel):
            def respond(self,instructions,*args):
                captured.append(instructions)
                return super().respond(instructions,*args)
        code,output,_=self.invoke('run','--resume',str(records),model=Model([response(finish(False))]))
        self.assertEqual(code,0,output)
        self.assertEqual(captured,[original])

    def test_empty_or_broken_instance_bootstrap_is_not_replaced(self):
        self.assertEqual(self.invoke('init')[0],0)
        (self.home/'bootstrap.md').write_text(' \n')
        self.assertEqual(self.invoke('init')[0],1)
        self.assertEqual((self.home/'bootstrap.md').read_text(),' \n')
        (self.home/'bootstrap.md').unlink()
        (self.home/'bootstrap.md').symlink_to('missing')
        self.assertEqual(self.invoke('init')[0],1)
        self.assertTrue((self.home/'bootstrap.md').is_symlink())
        self.assertFalse((self.home/'state/current').exists())
