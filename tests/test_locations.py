import copy
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_runtime import RequestModel

from bootstrap_graph.cli import main
from bootstrap_graph.executor import Executor
from test_runtime import finish, response, tool

ROOT=Path(__file__).resolve().parents[1]
TEMPLATES = ROOT/'src/bootstrap_graph/templates'
LEGACY_INSTRUCTIONS = ROOT/'tests/fixtures/instructions.md'


@unittest.skipIf(os.geteuid()==0,'Local mode refuses root')
class LocationTests(unittest.TestCase):
    def test_state_tools_report_exact_snapshots_and_custom_invocation_locations(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            home=root/'instance'
            home.mkdir()
            (home/'runtime.toml').write_text('model="test-model"\n[limits]\nmax_cycles=2\nmin_call_interval=0\n')
            class Model(RequestModel):
                requests=[]
                def respond(self,instructions,messages,tools,max_output_tokens):
                    self.requests.append(copy.deepcopy(messages))
                    index=len(self.requests)
                    if index==1:
                        return response(tool('read_state',{},'read'))
                    if index==2:
                        state=json.loads(messages[-1]['output'])['result']
                        return response(tool('update_state',{'expected_revision':state['revision'],
                            'add_turtle':'<urn:observation> <urn:value> "retained" .',
                            'remove_turtle':None,'graph_turtle':None,'reason':'Retain an observation'},'update'))
                    return response(finish(False))
            model=Model()
            stdout=io.StringIO()
            with patch('sys.stdout', io.StringIO()):
                self.assertEqual(main(['init', '--local', '--home', str(home), '--graph',
                                       str(TEMPLATES/'graph.ttl'), '--instructions', str(LEGACY_INSTRUCTIONS)]), 0)
            args=['run','--local','--home',str(home),'--workspace',str(root/'task-files'),
                  '--state-dir',str(root/'saved-state'),'--log-dir',str(root/'records-elsewhere'),
                  '--instructions',str(LEGACY_INSTRUCTIONS)]
            with patch.dict(os.environ,{'OPENAI_API_KEY':'dummy-not-a-key'}), \
                 patch('bootstrap_graph.cli.OpenAIModel',return_value=model), \
                 patch('sys.stdout',stdout),patch('sys.stderr',io.StringIO()):
                self.assertEqual(main(args),0)
            final=json.loads(stdout.getvalue())
            events=[json.loads(line) for line in (Path(final['records'])/'events.jsonl').read_text().splitlines()]
            states=[e['result']['result'] for e in events if e['event']=='tool_result' and e.get('call_id') in ('read','update')]
            self.assertEqual(len(states),2)
            self.assertEqual(json.loads(model.requests[2][1]['content'])['revision'],states[1]['revision'])
            for state in states:
                locations=state['locations']
                self.assertEqual(set(locations),{'graph_path','workspace','instance_home','records_directory'})
                self.assertEqual(locations['workspace'],str(root/'task-files'))
                self.assertEqual(locations['instance_home'],str(home))
                self.assertEqual(locations['records_directory'],final['records'])
                self.assertEqual(Path(final['records']).parent,root/'records-elsewhere')
                graph=Path(locations['graph_path'])
                self.assertEqual(graph.read_text(),state['graph'])
                self.assertEqual(graph.parent.name,state['revision'])
                self.assertEqual(graph.parents[2],root/'saved-state')
                self.assertNotIn('current',graph.parts)
                metadata=json.loads((graph.parent/'metadata.json').read_text())
                self.assertNotIn('locations',metadata)
            self.assertNotEqual(states[0]['locations']['graph_path'],states[1]['locations']['graph_path'])
            self.assertNotIn(str(root/'records-elsewhere'),states[1]['graph'])

    def test_snapshot_path_is_recomputed_after_moving_state(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            executor=Executor(root,root/'state',local=True)
            original=executor.call('initialize',graph_path=str(TEMPLATES/'graph.ttl'))
            shutil.move(str(root/'state'),root/'moved-state')
            current=Executor(root,root/'moved-state',local=True).call('read_state')
            self.assertEqual(original['revision'],current['revision'])
            self.assertEqual(original['graph'],current['graph'])
            path=Path(current['locations']['graph_path'])
            self.assertTrue(path.is_file())
            self.assertEqual(path.parents[2],root/'moved-state')
            self.assertNotEqual(original['locations']['graph_path'],str(path))
