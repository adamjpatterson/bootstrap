import copy
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from graph_script import RequestModel

from bootstrap_graph.cli import main
from bootstrap_graph.executor import Executor
from graph_script import finish, response, tool

ROOT=Path(__file__).resolve().parents[1]
TEMPLATES = ROOT/'src/bootstrap_graph/templates'
LEGACY_INSTRUCTIONS = ROOT/'tests/fixtures/instructions.md'


@unittest.skipIf(os.geteuid()==0,'Local mode refuses root')
class LocationTests(unittest.TestCase):
    def test_state_tools_report_exact_snapshots_and_custom_invocation_locations(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);home=root/'instance'
            executor=Executor(root/'task-files',root/'saved-state',local=True)
            executor.instance_home=home
            executor.records_directory=root/'records-elsewhere'/'invocation'
            executor.invocation_id='invocation'
            initial=executor.call('initialize',graph_path=str(TEMPLATES/'graph.ttl'))
            updated=executor.call('update_state',{'expected_revision':initial['revision'],
                'graph_turtle':initial['graph'],'reason':'location check'})
            for state in (initial,updated):
                locations=state['locations']
                self.assertEqual(set(locations),{'graph_path','workspace'})
                self.assertEqual(Path(locations['workspace']),root/'task-files')
                self.assertEqual(Path(locations['graph_path']).read_text(),state['graph'])
                self.assertEqual(Path(locations['graph_path']).parent.name,state['revision'])
                self.assertNotIn('locations',json.loads((Path(locations['graph_path']).parent/'metadata.json').read_text()))
            self.assertNotEqual(initial['locations']['graph_path'],updated['locations']['graph_path'])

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
