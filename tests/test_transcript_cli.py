"""Opt-in CLI and GUI backend integration; no paid provider calls."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bootstrap_graph.cli import main
from bootstrap_graph.records import list_records
from bootstrap_graph.turtle_transcript import parse_source
from bootstrap_graph.web import Panel
from test_transcript_runtime import ScriptedModel, command

CONFIG='''execution_protocol="turtle_transcript"
model="scripted"
[limits]
max_cycles=3
max_calls=10
max_calls_per_cycle=6
min_call_interval=0
'''


@unittest.skipIf(os.geteuid()==0,'Local Executor deliberately refuses root')
class CLITests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name)/'instance';self.home.mkdir()
        (self.home/'runtime.toml').write_text(CONFIG)

    def invoke(self,operation,model=None,*options):
        output=io.StringIO()
        with patch('bootstrap_graph.cli.OpenAIModel',return_value=model), \
             patch.dict(os.environ,{'OPENAI_API_KEY':'dummy'}),patch('sys.stdout',output),patch('sys.stderr',output):
            code=main([operation,'--local','--home',str(self.home),*options])
        return code,output.getvalue()

    def test_init_selects_matching_inputs_and_cli_runs_the_transcript(self):
        code,out=self.invoke('init',None,'--purpose','A trial purpose')
        self.assertEqual(code,0,out)
        self.assertIn('turtle_transcript_v1',(self.home/'system.ttl').read_text())
        self.assertNotIn('x:Round',(self.home/'initial-graph.ttl').read_text())
        model=ScriptedModel([command('c1','shell','printf hello'), '# consolidate\n','# stop\n'])
        code,out=self.invoke('run',model)
        self.assertEqual(code,0,out)
        for request in model.requests:parse_source(request['instructions']+'\n'+request['input'][0]['content'])
        self.assertEqual(len(model.requests),3)
        record=list_records(self.home/'records',self.home)[0]
        self.assertEqual(record['execution_policy'],'turtle_transcript_v1')

    def test_default_init_and_run_need_no_protocol_override(self):
        (self.home/'runtime.toml').unlink()
        code,out=self.invoke('init')
        self.assertEqual(code,0,out)
        import tomllib
        self.assertEqual(tomllib.loads((self.home/'runtime.toml').read_text())['execution_protocol'],'turtle_transcript')
        self.assertFalse((self.home/'bootstrap.md').exists())
        self.assertTrue(Panel(self.home,local=True).configuration()['ready'])
        self.assertEqual(self.invoke('run',ScriptedModel(['# stop\n']))[0],0)

    def test_existing_separate_bootstrap_is_preserved_and_supplied(self):
        from bootstrap_graph.defaults import template_path
        source=template_path('system.ttl').read_text()
        source=source[source.index('@prefix'):]
        bootstrap='Enter at <urn:bootstrap:host:Bootstrap>. Keep this Operator wording.\n'
        (self.home/'system.ttl').write_text(source)
        (self.home/'bootstrap.md').write_text(bootstrap)
        self.assertEqual(self.invoke('init')[0],0)
        self.assertEqual((self.home/'system.ttl').read_text(),source)
        self.assertEqual((self.home/'bootstrap.md').read_text(),bootstrap)
        model=ScriptedModel(['# stop\n'])
        self.assertEqual(self.invoke('run',model)[0],0)
        self.assertTrue(model.requests[0]['instructions'].startswith('# '+bootstrap))
        self.assertTrue(Panel(self.home,local=True).configuration()['ready'])

    def test_opposite_system_adoption_rejects_before_replacing_inputs(self):
        from bootstrap_graph.defaults import template_path
        self.assertEqual(self.invoke('init')[0],0)
        self.assertEqual(self.invoke('run',ScriptedModel(['# stop\n']))[0],0)
        original={name:(self.home/name).read_bytes() for name in ('system.ttl',)}
        code,out=self.invoke('adopt-system-graph',None,'--system-graph',str(template_path('graph-exchange-system.ttl')))
        self.assertEqual(code,1,out)
        self.assertIn('matching System instructions',out)
        self.assertEqual(original,{name:(self.home/name).read_bytes() for name in original})
        self.assertTrue(Panel(self.home,local=True).configuration()['ready'])

    def test_transcript_init_rejects_legacy_markdown_before_copying_it(self):
        legacy=Path(self.temp.name)/'legacy.md'
        for text in ('Legacy instructions.', '@prefix host: <urn:bootstrap:host:> . host:Bootstrap host:protocol "turtle_transcript_v1" .'):
            legacy.write_text(text)
            code,out=self.invoke('init',None,'--instructions',str(legacy))
            self.assertEqual(code,1,out)
            self.assertFalse((self.home/'instructions.md').exists())
            self.assertFalse((self.home/'initial-graph.ttl').exists())

    def test_existing_graph_instructions_are_not_silently_converted(self):
        (self.home/'runtime.toml').write_text(CONFIG.replace('turtle_transcript','graph'))
        self.assertEqual(self.invoke('init')[0],0)
        original=(self.home/'system.ttl').read_bytes()
        (self.home/'runtime.toml').write_text(CONFIG)
        self.assertFalse(Panel(self.home, local=True).configuration()['ready'])
        model=ScriptedModel(['# stop\n'])
        code,out=self.invoke('run',model)
        self.assertEqual(code,1,out)
        self.assertIn('matching System instructions',out)
        self.assertEqual(model.requests,[])
        self.assertEqual((self.home/'system.ttl').read_bytes(),original)

    def test_transcript_instructions_do_not_execute_as_graph_protocol(self):
        self.assertEqual(self.invoke('init')[0],0)
        (self.home/'runtime.toml').write_text(CONFIG.replace('turtle_transcript','graph'))
        self.assertFalse(Panel(self.home, local=True).configuration()['ready'])
        model=ScriptedModel(['# stop\n'])
        code,out=self.invoke('run',model)
        self.assertEqual(code,1,out)
        self.assertIn('cannot use Turtle transcript',out)
        self.assertEqual(model.requests,[])

    def test_panel_queue_reply_and_graph_updates_share_cli_runtime(self):
        panel=Panel(self.home,local=True)
        config = panel.configuration()
        panel.initialize(text=config['text'], expected=config['digest'])
        self.assertTrue(panel.configuration()['ready'])
        queued=panel.channel.enqueue('Hello from the GUI')
        model=ScriptedModel([command('c1','send_message','Hello back',reply=queued['id']),'# stop\n'])
        with patch('bootstrap_graph.cli.OpenAIModel',return_value=model),patch.dict(os.environ,{'OPENAI_API_KEY':'dummy'}):
            panel.start()
            panel.thread.join(10)
        self.assertFalse(panel.thread.is_alive())
        self.assertEqual(panel.exit_code,0)
        snapshot=panel.snapshot()
        self.assertTrue(snapshot['revision'])
        conversation=panel.channel.snapshot()['conversation']
        self.assertTrue(any(m.get('status')=='delivered' and m.get('id')==queued['id'] for m in conversation))
        self.assertTrue(any(m.get('text')=='Hello back\n' for m in conversation))
        parse_source(panel.state()['graph'])


if __name__=='__main__':unittest.main()
