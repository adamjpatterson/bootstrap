import copy
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bootstrap_graph.cli import main
from bootstrap_graph.executor import Executor
from bootstrap_graph.endpoints import resolve_base_url
from bootstrap_graph.runtime import Journal, Limits, Runtime, load_resume
from graph_fixture import process_graph
from test_runtime import MemoryExecutor, ScriptedModel, finish, response, tool


class ResumeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.executor = MemoryExecutor()
        self.executor.state_dir = self.root/'state'
        self.executor.worker_user = None
        self.journal = Journal(self.root/'paused')
        self.journal.event('configuration', model='test-model', base_url=resolve_base_url(), local=True,
                           worker_user=None, state_dir=str(self.executor.state_dir))
        runtime = Runtime(ScriptedModel([response(tool('shell', {'command': 'one'}))]),
                          self.executor, 'original fixed instructions', self.journal,
                          Limits(max_calls_per_cycle=1, min_call_interval=0), emit=lambda t: None)
        self.assertEqual(runtime.run()['reason'], 'cycle_call_limit')

    def load(self, model='test-model'):
        return load_resume(self.journal.directory, self.executor, model, True)

    def test_resume_keeps_history_without_replaying_tools_then_reboots_fresh(self):
        resume = self.load()
        model = ScriptedModel([response(finish()), response(finish(False))])
        journal = Journal(self.root/'continued')
        runtime = Runtime(model, self.executor, 'different current instructions', journal,
                          Limits(max_cycles=2, min_call_interval=0), emit=lambda t: None)
        result = runtime.run(resume=resume)
        self.assertEqual(model.requests[0], resume['messages'])
        self.assertIn('TRANSIENT_TOOL_RESULT', json.dumps(model.requests[0]))
        self.assertEqual(len(model.requests[1]), 1)
        self.assertEqual(self.executor.shell_calls, 1)
        self.assertEqual(runtime.instructions, 'original fixed instructions')
        self.assertEqual(result['calls'], 2)  # Explicit resume grants the new invocation's allowance.

    def test_changed_graph_or_revision_blocks_resume(self):
        for field in ('revision', 'graph'):
            original = self.executor.state[field]
            self.executor.state[field] = 'changed'
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'changed'):
                self.load()
            self.executor.state[field] = original

    def test_model_must_match_and_matching_revision_can_move(self):
        with self.assertRaisesRegex(ValueError, 'same model'):
            self.load('different-model')
        self.executor.state_dir = self.root/'other-state'
        self.assertEqual(self.load()['saved_state'], self.executor.state)

    def test_pending_tool_calls_are_not_silently_replayed(self):
        path = self.journal.directory/'checkpoint.json'
        checkpoint = json.loads(path.read_text())
        checkpoint['messages'].append(tool('shell', {'command': 'unknown completion'}, 'pending'))
        path.write_text(json.dumps(checkpoint))
        with self.assertRaisesRegex(ValueError, 'uncompleted tool'):
            self.load()

    def test_interrupted_or_incomplete_checkpoint_requires_inspection(self):
        path = self.journal.directory/'checkpoint.json'
        checkpoint = json.loads(path.read_text())
        checkpoint['status'] = 'before_api'
        path.write_text(json.dumps(checkpoint))
        with self.assertRaisesRegex(ValueError, 'recorded pause'):
            self.load()
        checkpoint['status'] = 'paused'
        checkpoint['reason'] = 'incomplete_response'
        path.write_text(json.dumps(checkpoint))
        with self.assertRaisesRegex(ValueError, 'cannot be resumed'):
            self.load()

    def test_state_change_after_loading_resume_is_rejected(self):
        resume = self.load()
        self.executor.state['graph'] = 'changed afterwards'
        model = ScriptedModel([])
        runtime = Runtime(model, self.executor, 'fixed', Journal(self.root/'race'), emit=lambda t: None)
        with self.assertRaisesRegex(ValueError, 'changed while starting'):
            runtime.run(resume=resume)
        self.assertEqual(model.requests, [])

    @unittest.skipIf(os.geteuid() == 0, 'Local mode deliberately refuses root')
    def test_cli_resumes_actual_worker_state_without_loading_initial_files(self):
        work = self.root/'workspace'
        work.mkdir()
        graph = work/'initial.ttl'
        graph.write_text(process_graph())
        executor = Executor(work, work/'state', local=True)
        executor.call('initialize', graph_path=str(graph))
        old = Journal(self.root/'old-real-run')
        old.event('configuration', model='test-model', base_url=resolve_base_url(), local=True,
                  worker_user=None, state_dir=str(executor.state_dir))
        runtime = Runtime(ScriptedModel([response(tool('shell', {'command': 'printf once >> marker'}))]),
                          executor, 'original instructions', old,
                          Limits(max_calls_per_cycle=1, min_call_interval=0), emit=lambda t: None)
        runtime.run()
        graph.unlink()
        (work/'instance').mkdir()
        config = work/'runtime.toml'
        config.write_text('model="test-model"\n[limits]\nmin_call_interval=0\n')
        model = ScriptedModel([response(finish(False))])
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'dummy-not-a-key'}), \
             patch('bootstrap_graph.cli.OpenAIModel', return_value=model), patch('sys.stdout', io.StringIO()), \
             patch('sys.stderr', io.StringIO()):
            code = main(['run', '--local', '--home', str(work/'instance'), '--workspace', str(work), '--state-dir', str(work/'state'),
                         '--config', str(config), '--resume', str(old.directory),
                         '--log-dir', str(self.root/'new-logs')])
        self.assertEqual(code, 0)
        self.assertEqual((work/'marker').read_text(), 'once')
        self.assertIn('once', json.dumps(model.requests[0]))

    def test_legacy_checkpoint_is_rejected_before_execution(self):
        path = self.journal.directory/'checkpoint.json'
        checkpoint = json.loads(path.read_text())
        del checkpoint['state_format']
        path.write_text(json.dumps(checkpoint))
        with self.assertRaisesRegex(ValueError, 'Legacy transcripts'):
            self.load()
