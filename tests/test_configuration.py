"""Reviewed GUI initialization and lossless configuration editing."""
import json
import tomllib
import unittest
from pathlib import Path
from importlib.resources import files
from urllib.error import HTTPError
from bootstrap_graph.configuration import FIELDS, preview
import test_web


class ConfigurationTests(unittest.TestCase):
    def test_form_edits_preserve_comments_order_and_unchanged_spelling(self):
        text='# private note\nmodel = "test" # choice\n[limits]\nmin_call_interval = 2.000 # spacing\nmax_calls = 20 # budget\n'
        result=preview(text,{'model':'changed','limits.max_calls':7,'limits.min_call_interval':2})
        self.assertIn('# private note',result['text'])
        self.assertIn('"changed" # choice',result['text'])
        self.assertIn('2.000 # spacing',result['text'])
        self.assertIn('7 # budget',result['text'])
        self.assertEqual(preview(text)['text'],text)

    def test_dotted_and_inline_limits_are_editable(self):
        for text in ('limits.max_calls = 20\n', 'limits = { max_calls = 20 }\n'):
            result=preview(text,{'limits.max_calls':5})
            self.assertEqual(tomllib.loads(result['text'])['limits']['max_calls'],5)

    def test_omitting_optional_values_restores_runtime_defaults(self):
        result=preview('base_url="https://example.org/v1"\n[limits]\nmax_calls=5\n',{'base_url':None,'limits.max_calls':None})
        self.assertNotIn('base_url',tomllib.loads(result['text']))
        self.assertIsNone(result['values']['limits.max_calls'])

    def test_invalid_and_unknown_content_fails_without_replacing_the_draft(self):
        for text,values in [('bad = 1\n',None),('model = [',None),('',{'model':7}),('',{'limits.max_calls':0}),('',{'tool_timeout':-1}),('',{'reflection_roles':['unknown']}),('',{'unrecognized':1})]:
            with self.subTest(text=text,values=values), self.assertRaises((ValueError,TypeError)):
                preview(text,values)

    def test_schema_covers_bundled_settings_and_limits(self):
        text=files('bootstrap_graph').joinpath('templates/runtime.example.toml').read_text(encoding='utf-8')
        config=tomllib.loads(text)
        keys={key for key in config if key!='limits'}|{'limits.'+key for key in config['limits']}
        self.assertTrue(keys<={field['key'] for field in FIELDS})
        self.assertEqual(len(FIELDS),len({field['key'] for field in FIELDS}))

    def test_large_integer_values_are_exposed_exactly_and_not_rewritten(self):
        text='model="original"\nmax_records=9007199254740993 # exact integer\n'
        result=preview(text,{'model':'changed'})
        self.assertEqual(result['values']['max_records'],'9007199254740993')
        self.assertEqual(tomllib.loads(result['text'])['max_records'],9007199254740993)
        self.assertIn('# exact integer',result['text'])


class ConfigurationHTTPTests(unittest.TestCase):
    setUp=test_web.WebTests.setUp
    close=test_web.WebTests.close
    request=test_web.WebTests.request
    post=test_web.WebTests.post

    def configuration(self):
        return json.loads(self.request('api/config')[0])

    def test_preview_defaults_does_not_create_inputs_and_init_uses_reviewed_settings(self):
        before=self.configuration()
        self.assertFalse((self.panel.home/'runtime.toml').exists())
        self.assertFalse(before['ready'])
        edited=self.post('config/preview',{'text':before['draft_text'],'values':{'model':'chosen','limits.max_calls':9}})
        self.post('init',{'text':edited['text'],'digest':before['digest'],'purpose':'Investigate this fixture'})
        after=self.configuration()
        self.assertTrue(after['ready'])
        self.assertEqual(tomllib.loads(after['text'])['model'],'chosen')
        self.assertFalse((self.panel.home/'state/current').exists())
        self.assertIn('Investigate this fixture',(self.panel.home/'initial-graph.ttl').read_text())
        self.assertFalse(after['purpose_available'])

    def test_partial_init_preserves_existing_files_and_requires_explicit_config_save(self):
        self.panel.home.mkdir(parents=True,exist_ok=True)
        text='# operator note\nmodel="test"\nexecution_protocol="graph"\n'
        (self.panel.home/'runtime.toml').write_text(text)
        config=self.configuration()
        with self.assertRaises(HTTPError) as caught:self.post('init',{'text':'model="new"\n','digest':config['digest']})
        caught.exception.close()
        self.assertEqual((self.panel.home/'runtime.toml').read_text(),text)
        self.post('init',{'text':text,'digest':config['digest']})
        self.assertTrue(self.configuration()['ready'])
        inputs={name:(self.panel.home/name).read_bytes() for name in ('bootstrap.md','system.ttl','initial-graph.ttl')}
        config=self.configuration()
        self.post('config',{'text':'model="new"\n','digest':config['digest']})
        for name,content in inputs.items():self.assertEqual((self.panel.home/name).read_bytes(),content)

    def test_stale_initialization_is_rejected_before_overwrite(self):
        config=self.configuration()
        self.panel.home.mkdir(parents=True,exist_ok=True)
        (self.panel.home/'runtime.toml').write_text('model="external"\n')
        with self.assertRaises(HTTPError) as caught:self.post('init',{'text':config['draft_text'],'digest':config['digest']})
        caught.exception.close()
        self.assertEqual((self.panel.home/'runtime.toml').read_text(),'model="external"\n')
        self.assertFalse((self.panel.home/'initial-graph.ttl').exists())

    def test_invalid_existing_toml_is_available_for_raw_repair(self):
        self.panel.home.mkdir(parents=True,exist_ok=True)
        (self.panel.home/'runtime.toml').write_text('model = [')
        value=self.configuration()
        self.assertEqual(value['draft_text'],'model = [')
        self.assertIsNone(value['values'])
        self.assertTrue(value['form_error'])

    def test_existing_seed_purpose_and_active_state_are_not_replaced(self):
        self.post('init',{'purpose':'Keep original'})
        executor=self.panel.executor()
        saved=executor.call('initialize',graph_path=str(self.panel.home/'initial-graph.ttl'))
        before=(self.panel.home/'initial-graph.ttl').read_bytes()
        (self.panel.home/'bootstrap.md').unlink()
        config=self.configuration()
        with self.assertRaises(HTTPError) as caught:self.post('init',{'text':config['text'],'digest':config['digest'],'purpose':'Replace'})
        caught.exception.close()
        self.post('init',{'text':config['text'],'digest':config['digest']})
        self.assertEqual((self.panel.home/'initial-graph.ttl').read_bytes(),before)
        self.assertEqual(executor.call('read_state')['revision'],saved['revision'])

    def test_starting_purpose_remains_original_when_current_goal_changes(self):
        original = 'Investigate "quoted" ideas.\nKeep café and <script>literal</script> text.'
        self.assertIsNone(self.configuration()['starting_purpose'])
        self.post('init', {'purpose': original})
        self.assertEqual(self.configuration()['starting_purpose'], original)
        executor = self.panel.executor()
        saved = executor.call('initialize', graph_path=str(self.panel.home/'initial-graph.ttl'))
        executor.call('update_state', {'expected_revision': saved['revision'],
            'set_turtle': '<urn:bootstrap:Purpose> <http://www.w3.org/2000/01/rdf-schema#comment> "Evolved goal" .',
            'reason': 'Revise the current goal'})
        self.assertEqual(self.configuration()['starting_purpose'], original)
        (self.panel.home/'initial-graph.ttl').unlink()
        value = self.configuration()
        self.assertIsNone(value['starting_purpose'])
        self.assertFalse(value['purpose_available'])
        self.assertTrue(value['ready'])

    def test_unusable_seed_purpose_does_not_block_configuration(self):
        self.post('init', {'purpose': 'Original'})
        seed = self.panel.home/'initial-graph.ttl'
        valid = seed.read_text()
        for text in ('not valid Turtle', valid + '\n<urn:bootstrap:Purpose> <http://www.w3.org/2000/01/rdf-schema#comment> "Ambiguous second purpose" .'):
            with self.subTest(text=text):
                seed.write_text(text)
                value = self.configuration()
                self.assertIsNone(value['starting_purpose'])
                self.assertIsNotNone(value['values'])
        seed.write_text(valid)
        seed.chmod(0)
        try:
            self.assertIsNone(self.configuration()['starting_purpose'])
        finally:
            seed.chmod(0o600)

    def test_operator_seed_text_is_passed_to_worker_for_validation(self):
        from unittest.mock import patch
        self.post('init', {'purpose': 'Operator-owned starting goal'})
        executor = self.panel.configured_executor({})
        original_call = executor.call
        requests = []
        def call(operation, **arguments):
            requests.append((operation, arguments))
            return original_call(operation, **arguments)
        with patch.object(self.panel, 'configured_executor', return_value=executor), patch.object(executor, 'call', side_effect=call):
            self.assertEqual(self.configuration()['starting_purpose'], 'Operator-owned starting goal')
        self.assertEqual(requests[0][0], 'read_graph_input')
        self.assertIn('graph_text', requests[0][1])
        self.assertNotIn('graph_path', requests[0][1])
        with patch.object(self.panel, 'configured_executor', side_effect=AssertionError('Status must not launch a worker')):
            self.assertTrue(self.panel.snapshot()['inputs_ready'])

    def test_seed_edits_refresh_display_revision_without_changing_config_digest(self):
        from rdflib import Graph, Literal, URIRef
        from rdflib.namespace import RDFS
        self.post('init', {'purpose': 'Original'})
        before = self.configuration()
        seed = self.panel.home/'initial-graph.ttl'
        graph = Graph().parse(seed)
        graph.set((URIRef('urn:bootstrap:Purpose'), RDFS.comment, Literal('A revised starting purpose in the seed')))
        seed.write_text(graph.serialize(format='turtle'))
        after = self.configuration()
        self.assertEqual(after['starting_purpose'], 'A revised starting purpose in the seed')
        self.assertNotEqual(after['revision'], before['revision'])
        self.assertEqual(after['digest'], before['digest'])
        self.assertFalse((self.panel.home/'state/current').exists())

    def test_new_editor_asset_is_served(self):
        body,headers=self.request('config-editor.js')
        self.assertIn(b'class ConfigurationEditor',body)
        self.assertIn('text/javascript',headers['Content-Type'])

    def test_stale_browser_requests_cannot_mutate_another_selected_instance(self):
        from urllib.parse import quote
        original=self.panel.home
        self.post('select',{'home':str(original.parent/'other')})
        self.post('init',{})
        before=self.configuration()['text']
        header={'X-Bootstrap-Instance':quote(str(original),safe='')}
        for route,payload in [('config',{'text':'model="wrong"','digest':self.configuration()['digest']}),('init',{}),('start',{}),('stop',{}),('message',{'text':'Wrong destination'}),('answer',{'id':'none','text':'Wrong destination'})]:
            with self.subTest(route=route),self.assertRaises(HTTPError) as caught:
                self.request('api/'+route,payload,header)
            caught.exception.close()
        with self.assertRaises(HTTPError) as caught:self.request('api/config',headers=header)
        caught.exception.close()
        with self.assertRaises(HTTPError) as caught:self.request('api/graph?home='+quote(str(original),safe=''))
        caught.exception.close()
        self.assertEqual(self.configuration()['text'],before)
        self.assertEqual(self.panel.channel.snapshot()['queued'],0)
        self.assertIsNone(self.panel.thread)

    def test_encoded_non_ascii_instance_header_is_accepted(self):
        from urllib.parse import quote
        home=self.panel.home.parent/'instance-é-猫%'
        self.post('select',{'home':str(home)})
        body,_=self.request('api/config',headers={'X-Bootstrap-Instance':quote(str(home),safe='')})
        self.assertIn('draft_text',json.loads(body))
