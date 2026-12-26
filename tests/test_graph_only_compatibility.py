"""Unsupported protocols remain inspectable, but never execute or convert."""
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bootstrap_graph.cli import main, require_graph_execution, validate_configuration
from bootstrap_graph.configuration import FIELDS, preview
from bootstrap_graph.records import list_records
from bootstrap_graph.web import Panel
from graph_fixture import configure_graph_exchange, initialize_instance

FIXTURES=Path(__file__).parent/'fixtures/graph_only/compatibility.json'

@unittest.skipIf(os.geteuid()==0,'Local mode refuses root')
class GraphOnlyCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name)/'instance'
        configure_graph_exchange(self.home)
        with patch('sys.stdout',io.StringIO()):
            self.assertEqual(main(['init','--local','--home',str(self.home)]),0)
        initialize_instance(self.home)

    def snapshot(self):
        return {str(p.relative_to(self.home)):p.read_bytes() for p in self.home.rglob('*') if p.is_file()}

    def test_native_and_unspecified_protocols_refuse_before_model_or_mutation(self):
        for setting in ('execution_protocol="native"\n',''):
            with self.subTest(setting=setting):
                (self.home/'runtime.toml').write_text('model="test-model"\n'+setting)
                before=self.snapshot()
                for command in ('run','init'):
                    out=io.StringIO()
                    with patch('bootstrap_graph.cli.OpenAIModel') as client,patch('sys.stderr',out):
                        self.assertEqual(main([command,'--local','--home',str(self.home)]),1)
                        client.assert_not_called()
                    self.assertIn('No conversion was made',out.getvalue())
                    self.assertEqual(self.snapshot(),before)
                out=io.StringIO()
                with patch('sys.stdout',out):
                    self.assertEqual(main(['inspect','--local','--home',str(self.home)]),0)
                self.assertIn('graph',json.loads(out.getvalue()))
                self.assertEqual(self.snapshot(),before)

    def test_panel_keeps_configuration_and_graph_readable_but_refuses_start(self):
        (self.home/'runtime.toml').write_text('model="test-model"\nexecution_protocol="native"\n')
        panel=Panel(self.home,local=True)
        self.assertIn('graph',panel.state())
        config=panel.configuration()
        self.assertFalse(config['ready']);self.assertIn('Execution requires',config['execution_error'])
        before=self.snapshot()
        with self.assertRaises(ValueError),patch('bootstrap_graph.cli.OpenAIModel') as client:
            panel.start()
        client.assert_not_called()
        self.assertEqual(before,self.snapshot())
        panel.save_configuration('model="test-model"\nexecution_protocol="graph"\n',config['digest'])
        self.assertTrue(panel.configuration()['ready'])

    def test_inactive_reflection_roles_are_validated_preserved_and_explained(self):
        config=json.loads(FIXTURES.read_text())['graph_config']
        require_graph_execution(config);validate_configuration(config)
        text='execution_protocol="graph"\nreflection_roles=["user"] # retained\n'
        rendered=preview(text,{'model':'test-model'})['text']
        self.assertIn('reflection_roles=["user"] # retained',rendered)
        self.assertNotIn('reflection_roles',{field['key'] for field in FIELDS})
        (self.home/'runtime.toml').write_text(rendered)
        self.assertIn('no effect',Panel(self.home,local=True).configuration()['compatibility_note'])
        for roles in ([],['unknown'],['user','user'],True):
            with self.subTest(roles=roles),self.assertRaises(ValueError):
                validate_configuration({**config,'reflection_roles':roles})

    def test_only_known_safe_graph_checkpoints_offer_resume(self):
        folder=self.home/'records'/'old';folder.mkdir(parents=True)
        (folder/'events.jsonl').write_text('')
        base={'status':'paused','state_format':2,'execution_policy':'graph_exchange_v1','reason':'api_error'}
        for changed,expected in (({},True),({'execution_policy':'fresh_context_on_commit'},False),
            ({'execution_policy':'unknown'},False),({'reason':'exchange_uncertain'},False),
            ({'state_format':1},False),({'reason':'unknown'},False)):
            with self.subTest(changed=changed):
                (folder/'checkpoint.json').write_text(json.dumps({**base,**changed}))
                self.assertEqual(list_records(self.home/'records',self.home)[0]['resumable'],expected)
        (folder/'checkpoint.json').write_text('not json')
        self.assertFalse(list_records(self.home/'records',self.home)[0]['resumable'])

    def test_pre_refactor_graph_pause_remains_eligible_without_reexecution(self):
        from types import SimpleNamespace
        from bootstrap_graph.graph_runtime import load_graph_resume
        fixture=json.loads((FIXTURES.parent/'pre_refactor_pause.json').read_text())
        folder=Path(self.temp.name)/'pre-refactor-pause';folder.mkdir()
        (folder/'checkpoint.json').write_text(json.dumps(fixture['checkpoint']))
        (folder/'events.jsonl').write_text(json.dumps({'event':'configuration',**fixture['configuration']})+'\n')
        calls=[]
        def read(action):
            calls.append(action)
            self.assertEqual(action,'read_state')
            return fixture['state']
        loaded=load_graph_resume(folder,SimpleNamespace(worker_user=None,call=read),'test-model',True)
        self.assertEqual(loaded['execution_policy'],'graph_exchange_v1')
        self.assertEqual(loaded['messages'],fixture['checkpoint']['messages'])
        self.assertEqual(calls,['read_state'])

    def test_malformed_resume_data_is_refused_without_writes(self):
        from types import SimpleNamespace
        from bootstrap_graph.graph_runtime import load_graph_resume
        fixture=json.loads((FIXTURES.parent/'pre_refactor_pause.json').read_text())
        folder=Path(self.temp.name)/'malformed';folder.mkdir()
        worker=SimpleNamespace(worker_user=None,call=lambda action:fixture['state'])
        event=json.dumps({'event':'configuration',**fixture['configuration']})+'\n'
        for changes in ({'messages':['invalid']},{'instructions':' '},
                        {'human_message_ids':'not-a-list'},{'human_message_ids':['invalid']},
                        {'saved_state':None},{'state_format':1}):
            with self.subTest(changes=changes):
                (folder/'checkpoint.json').write_text(json.dumps({**fixture['checkpoint'],**changes}))
                (folder/'events.jsonl').write_text(event)
                before={p.name:p.read_bytes() for p in folder.iterdir()}
                with self.assertRaises(ValueError):load_graph_resume(folder,worker,'test-model',True)
                self.assertEqual(before,{p.name:p.read_bytes() for p in folder.iterdir()})
        (folder/'checkpoint.json').write_text(json.dumps(fixture['checkpoint']))
        (folder/'events.jsonl').write_text('[]\n')
        with self.assertRaises(ValueError):load_graph_resume(folder,worker,'test-model',True)
