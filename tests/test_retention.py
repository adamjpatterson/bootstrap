"""Revision retention preserves committed state and bounds managed snapshots."""
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bootstrap_graph.executor import Executor
from bootstrap_graph.progress import Progress
from bootstrap_graph.worker import state_action
from graph_fixture import process_graph


class RevisionRetentionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.directory = self.root/'state'
        self.source = self.root/'graph.ttl'
        self.source.write_text(process_graph())
        self.current = self.action('initialize', graph_path=str(self.source))

    def action(self, action, max_revisions=0, **options):
        return state_action({'action': action, 'state_dir': str(self.directory),
                             'max_revisions': max_revisions, **options})

    def update(self, max_revisions=0):
        self.current = self.action('update_state', max_revisions=max_revisions, arguments={
            'expected_revision': self.current['revision'],
            'graph_turtle': process_graph(extra=f'<urn:count> <urn:value> "{self.current["revision"]}" .'),
            'reason': 'retention fixture'})
        return self.current

    def snapshots(self):
        return {path.name for path in (self.directory/'revisions').iterdir()}

    def test_explicit_limit_keeps_twenty_snapshots(self):
        history = [self.current['revision']]
        for _ in range(24):
            history.append(self.update(20)['revision'])
        self.assertEqual(self.snapshots(), set(history[-20:]))
        self.assertEqual(self.action('read_state'), self.current)

    def test_worker_omitted_policy_defaults_to_unlimited(self):
        for _ in range(24):
            self.current = state_action({'action': 'update_state', 'state_dir': str(self.directory),
                                         'arguments': {'expected_revision': self.current['revision'],
                                                       'reason': 'default policy'}})
        self.assertEqual(len(self.snapshots()), 25)

    def test_one_keeps_current_and_subsequent_updates_still_work(self):
        for _ in range(4):
            current = self.update(1)
            self.assertEqual(self.snapshots(), {current['revision']})
            self.assertEqual(self.action('read_state'), current)
            self.assertFalse((self.directory/'revisions'/current['parent']).exists())

    def test_unlimited_default_retains_all_snapshots(self):
        history = {self.current['revision']}
        for _ in range(24):
            history.add(self.update()['revision'])
        self.assertEqual(self.snapshots(), history)

    def test_order_uses_parent_chain_not_file_timestamps(self):
        history = [self.current['revision']]
        for _ in range(5):
            history.append(self.update(0)['revision'])
        for index, revision in enumerate(history):
            # Give older snapshots newer timestamps.
            os.utime(self.directory/'revisions'/revision, (1000-index, 1000-index))
        history.append(self.update(3)['revision'])
        self.assertEqual(self.snapshots(), set(history[-3:]))

    def test_failed_commit_does_not_prune_existing_snapshots(self):
        self.update(0)
        before = self.current
        archives = self.snapshots()
        original = os.replace
        def fail_switch(source, target):
            if Path(target).name == 'current':
                raise OSError('pointer switch failed')
            return original(source, target)
        with patch('bootstrap_graph.worker.os.replace', side_effect=fail_switch):
            with self.assertRaisesRegex(OSError, 'pointer switch failed'):
                self.update(1)
        self.assertTrue(archives <= self.snapshots())
        self.assertEqual(self.action('read_state'), before)

    def test_cleanup_failure_reports_successful_save_and_retries_next_save(self):
        before = self.current
        with patch('bootstrap_graph.worker.shutil.rmtree', side_effect=PermissionError('cleanup denied')):
            saved = self.update(1)
        self.assertNotEqual(saved['revision'], before['revision'])
        self.assertIn('saved successfully', saved['retention_warning'])
        self.assertIn('cleanup denied', saved['retention_warning'])
        read = self.action('read_state')
        self.assertEqual(read['revision'], saved['revision'])
        self.assertEqual(read['graph'], saved['graph'])
        self.assertNotIn('retention_warning', read)
        self.assertEqual(len(self.snapshots()), 2)
        saved = self.update(1)
        self.assertNotIn('retention_warning', saved)
        self.assertEqual(self.snapshots(), {saved['revision']})

    def test_reads_and_rejected_updates_do_not_prune(self):
        for _ in range(3):
            self.update(0)
        before = self.snapshots()
        self.action('read_state', max_revisions=1)
        with self.assertRaisesRegex(ValueError, 'Revision conflict'):
            self.action('update_state', max_revisions=1, arguments={
                'expected_revision': 'stale', 'reason': 'rejected'})
        self.assertEqual(self.snapshots(), before)

    def test_unrelated_files_workspace_logs_and_graph_content_are_untouched(self):
        for name in ('work', 'records'):
            (self.root/name).mkdir()
            (self.root/name/'keep.txt').write_text(name)
        unmanaged = self.directory/'revisions'/'operator-notes'
        unmanaged.mkdir()
        (unmanaged/'keep.txt').write_text('notes')
        saved = self.update(1)
        self.assertEqual((self.directory/'current'/'graph.ttl').read_text(), saved['graph'])
        self.assertEqual((unmanaged/'keep.txt').read_text(), 'notes')
        for name in ('work', 'records'):
            self.assertEqual((self.root/name/'keep.txt').read_text(), name)

    def test_revision_symlinks_are_not_followed_or_removed(self):
        outside = self.root/'outside'
        outside.mkdir()
        (outside/'keep.txt').write_text('keep')
        alias = self.directory/'revisions'/('f'*32)
        alias.symlink_to(outside, target_is_directory=True)
        saved = self.update(1)
        self.assertIn('revision symlink', saved['retention_warning'])
        self.assertTrue(alias.is_symlink())
        self.assertEqual((outside/'keep.txt').read_text(), 'keep')
        self.assertEqual(self.action('read_state')['revision'], saved['revision'])

    def test_pruning_happens_with_the_state_lock_held(self):
        import fcntl
        from bootstrap_graph import worker
        original = worker.prune_revisions
        def check_lock(*args):
            with (self.directory/'.lock').open('a') as competing:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(competing, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return original(*args)
        with patch.object(worker, 'prune_revisions', side_effect=check_lock):
            self.update(1)
        self.assertEqual(self.snapshots(), {self.current['revision']})

    def test_linked_revisions_root_is_not_pruned(self):
        revisions = self.directory/'revisions'
        outside = self.root/'archives'
        revisions.rename(outside)
        revisions.symlink_to(outside, target_is_directory=True)
        saved = self.update(1)
        self.assertIn('revisions directory symlink', saved['retention_warning'])
        self.assertEqual(len(list(outside.iterdir())), 2)
        self.assertEqual(self.action('read_state')['revision'], saved['revision'])

    def test_invalid_parent_cannot_escape_snapshot_directory(self):
        metadata = self.directory/'current'/'metadata.json'
        data = json.loads(metadata.read_text())
        data['parent'] = '../outside'
        metadata.write_text(json.dumps(data))
        saved = self.update(3)
        self.assertIn('Invalid revision identifier', saved['retention_warning'])
        self.assertEqual(len(self.snapshots()), 2)

    def test_invalid_limits_are_rejected_before_state_changes(self):
        before = self.snapshots()
        for value in (-1, True, False, 1.5, '2', None):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, 'max_revisions'):
                    self.update(value)
                with self.assertRaisesRegex(ValueError, 'max_revisions'):
                    Executor(self.root, self.directory, local=True, max_revisions=value)
        self.assertEqual(self.snapshots(), before)

    def test_progress_displays_cleanup_warning_without_reporting_save_failure(self):
        stream = io.StringIO()
        observer = Progress(stream)
        observer({'event': 'tool_requested', 'cycle': 1, 'tool': {
            'name': 'update_state', 'call_id': 'save', 'arguments': '{"reason":"test"}'}})
        observer({'event': 'tool_result', 'cycle': 1, 'call_id': 'save', 'result': {
            'ok': True, 'result': {'revision': 'a'*32,
                                  'retention_warning': 'Revision saved successfully; cleanup failed'}}})
        self.assertIn('Saved revision', stream.getvalue())
        self.assertIn('cleanup failed', stream.getvalue())
        self.assertNotIn('update_state failed', stream.getvalue())


@unittest.skipIf(os.geteuid() == 0, 'Local mode refuses root')
class RetentionExecutorTests(unittest.TestCase):
    def test_real_worker_receives_operator_retention_limit(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root/'graph.ttl'
            source.write_text(process_graph())
            worker = Executor(root, root/'state', local=True, max_revisions=1)
            current = worker.call('initialize', graph_path=str(source))
            updated = worker.call('update_state', {'expected_revision': current['revision'],
                                                  'reason': 'save with configured retention'})
            self.assertEqual({p.name for p in (root/'state/revisions').iterdir()}, {updated['revision']})
            self.assertEqual(worker.call('read_state'), updated)

    def test_real_worker_returns_success_when_old_snapshot_cannot_be_deleted(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root/'graph.ttl'
            source.write_text(process_graph())
            worker = Executor(root, root/'state', local=True, max_revisions=1)
            old = worker.call('initialize', graph_path=str(source))
            archive = root/'state/revisions'/old['revision']
            archive.chmod(0o500)
            try:
                saved = worker.call('update_state', {'expected_revision': old['revision'],
                                                    'reason': 'commit despite cleanup failure'})
                self.assertIn('retention_warning', saved)
                self.assertNotEqual(saved['revision'], old['revision'])
                self.assertEqual(worker.call('read_state')['revision'], saved['revision'])
            finally:
                archive.chmod(0o700)

    def test_cli_passes_configured_retention_to_worker_saves(self):
        from bootstrap_graph.cli import main
        from test_runtime import ScriptedModel, finish, response, tool
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)/'instance'
            home.mkdir()
            (home/'runtime.toml').write_text(
                'model="test-model"\nmax_revisions=1\n[limits]\nmin_call_interval=0\n')
            class Model(ScriptedModel):
                def respond(self, instructions, messages, tools, max_output_tokens):
                    if len(self.requests) == 1:
                        state = json.loads(messages[-1]['output'])['result']
                        self.responses = iter([response(tool('update_state', {
                            'expected_revision': state['revision'], 'reason': 'configured retention'})),
                            response(finish(False))])
                    return super().respond(instructions, messages, tools, max_output_tokens)
            model = Model([response(tool('read_state', {}))])
            with patch('sys.stdout', io.StringIO()), patch('sys.stderr', io.StringIO()), \
                 patch.dict(os.environ, {'OPENAI_API_KEY': 'dummy'}), \
                 patch('bootstrap_graph.cli.OpenAIModel', return_value=model):
                self.assertEqual(main(['init', '--local', '--home', str(home)]), 0)
                self.assertEqual(main(['run', '--local', '--home', str(home)]), 0)
            snapshots = list((home/'state/revisions').iterdir())
            self.assertEqual(len(snapshots), 1)
            self.assertEqual((home/'state/current').resolve(), snapshots[0])
