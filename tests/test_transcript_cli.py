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
