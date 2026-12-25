"""Archive naming, invocation provenance, and Host record retention contracts."""
import io
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from bootstrap_graph.archives import DATED_NAME, archive_name, is_revision_name, prune_records
from bootstrap_graph.cli import main
from bootstrap_graph.runtime import Journal
from bootstrap_graph.worker import state_action
from graph_fixture import process_graph
from graph_script import ScriptedModel, finish, response, tool


class ArchiveNamingTests(unittest.TestCase):
    def test_names_use_utc_microseconds_and_unique_suffixes(self):
        fixed = datetime(2026, 12, 19, 19, 30, 12, 123456, tzinfo=timezone.utc)
        with patch('bootstrap_graph.archives.datetime') as clock:
            clock.now.return_value = fixed
            first, second = archive_name(), archive_name()
            clock.now.assert_called_with(timezone.utc)
        self.assertTrue(first.startswith('20261219-193012-123456-'))
        self.assertRegex(first, DATED_NAME)
        self.assertNotEqual(first, second)
        with patch('bootstrap_graph.archives.datetime') as clock:
            clock.now.return_value = fixed.replace(microsecond=123457)
            later = archive_name()
        self.assertLess(first, later)

    def test_new_and_existing_revision_names_are_recognized(self):
        self.assertTrue(is_revision_name('a'*32))
        self.assertTrue(is_revision_name(archive_name()))
        for name in ('notes', '../outside', 'a'*31, '20261219-invalid'):
            self.assertFalse(is_revision_name(name))

    def test_parent_order_handles_existing_uuid_and_new_dated_snapshots(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root/'graph.ttl'
            source.write_text(process_graph())
            directory = root/'state'
            def call(action, **options):
                return state_action({'action': action, 'state_dir': str(directory),
                                     'max_revisions': 3, **options})
            initial = call('initialize', graph_path=str(source))
            old = directory/'revisions'/initial['revision']
            legacy = directory/'revisions'/('a'*32)
            old.rename(legacy)
            metadata = json.loads((legacy/'metadata.json').read_text())
            metadata['revision'] = legacy.name
            (legacy/'metadata.json').write_text(json.dumps(metadata))
            (directory/'current').unlink()
            (directory/'current').symlink_to(Path('revisions')/legacy.name)
            state = call('read_state')
            self.assertEqual(state['revision'], legacy.name)
            self.assertTrue(legacy.is_dir())
            for index in range(3):
                state = call('update_state', arguments={'expected_revision': state['revision'], 'reason': 'save'})
                self.assertRegex(state['revision'], DATED_NAME)
                self.assertEqual(legacy.exists(), index < 2)
            self.assertEqual(len(list((directory/'revisions').iterdir())), 3)


class RecordRetentionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.logs = self.root/'records'
        self.logs.mkdir(mode=0o700)
        self.home = self.root/'instance'
        self.sequence = 0

    def record(self, status='stopped', home=None, source=None, created=None):
        self.sequence += 1
        name = f'20261219-193012-{self.sequence:06d}-{self.sequence:032x}'
        journal = Journal(self.logs/name)
        journal.start(home or self.home, source)
        if status != 'running':
            journal.finish(status)
        marker = journal.directory/'record.json'
        data = json.loads(marker.read_text())
        data['created_at'] = created if created is not None else self.sequence
        marker.write_text(json.dumps(data))
        return journal.directory

    def prune(self, current, limit, source=None):
        prune_records(self.logs, self.home, current, limit, resume_source=source)

    def test_unlimited_default_policy_does_not_remove_any_records(self):
        earlier = self.record()
        current = self.record()
        self.prune(current, 0)
        self.assertTrue(earlier.exists())
        self.assertTrue(current.exists())
        self.assertFalse((self.logs/'.retention.lock').exists())

    def test_limit_keeps_current_and_newest_other_closed_record(self):
        old = self.record(created=1)
        newer = self.record(created=3)
        current = self.record(created=2)
        os.utime(old, (9999999999, 9999999999))
        self.prune(current, 2)
        self.assertFalse(old.exists())
        self.assertTrue(newer.exists())
        self.assertTrue(current.exists())

    def test_current_resume_source_is_protected_even_above_limit(self):
        source = self.record(status='paused')
        other = self.record()
        current = self.record(source=source)
        self.prune(current, 1, source)
        self.assertTrue(source.exists())
        self.assertTrue(current.exists())
        self.assertFalse(other.exists())

    def test_other_instances_and_active_resume_sources_are_preserved(self):
        source = self.record(status='paused')
        other = self.record(home=self.root/'another-instance')
        active = self.record(status='running', home=self.root/'another-instance', source=source)
        current = self.record()
        self.prune(current, 1)
        self.assertTrue(source.exists())
        self.assertTrue(other.exists())
        self.assertTrue(active.exists())

    def test_unknown_historical_malformed_and_linked_directories_are_preserved(self):
        historical = self.logs/'20261218-120000-123456ab'
        historical.mkdir()
        (historical/'events.jsonl').write_text('older records without a marker')
        unknown = self.logs/'operator-notes'
        unknown.mkdir()
        malformed = self.record()
        (malformed/'record.json').write_text('{invalid')
        outside = self.root/'outside'
        outside.mkdir()
        (outside/'keep.txt').write_text('keep')
        link = self.logs/('20261219-200000-000000-'+'b'*32)
        link.symlink_to(outside, target_is_directory=True)
        current = self.record()
        self.prune(current, 1)
        for path in (historical, unknown, malformed, link, current):
            self.assertTrue(path.exists())
        self.assertEqual((outside/'keep.txt').read_text(), 'keep')

    def test_shared_writable_record_root_is_not_pruned(self):
        old = self.record()
        current = self.record()
        self.logs.chmod(0o777)
        try:
            with self.assertRaisesRegex(ValueError, 'Host-owned'):
                self.prune(current, 1)
        finally:
            self.logs.chmod(0o700)
        self.assertTrue(old.exists())

    def test_cleanup_failure_preserves_current_directory(self):
        self.record()
        current = self.record()
        with patch('bootstrap_graph.archives.shutil.rmtree', side_effect=PermissionError('denied')):
            with self.assertRaises(PermissionError):
                self.prune(current, 1)
        self.assertTrue((current/'record.json').exists())

    def test_invalid_limits_are_rejected(self):
        current = self.record()
        for limit in (-1, True, False, 1.5, '2', None):
            with self.subTest(limit=limit), self.assertRaisesRegex(ValueError, 'max_records'):
                self.prune(current, limit)


@unittest.skipIf(os.geteuid() == 0, 'Local mode refuses root')
class ArchiveCLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)/'instance'
        self.home.mkdir()
        self.config = self.home/'runtime.toml'
        self.config.write_text('model="test-model"\nexecution_protocol="graph"\n[limits]\nmin_call_interval=0\nmax_calls_per_cycle=1\n')
        with patch('sys.stdout', io.StringIO()):
            self.assertEqual(main(['init', '--local', '--home', str(self.home)]), 0)

    def invoke(self, output, *options):
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch('sys.stdout', stdout), patch('sys.stderr', stderr), \
             patch.dict(os.environ, {'OPENAI_API_KEY': 'dummy'}), \
             patch('bootstrap_graph.cli.OpenAIModel', return_value=ScriptedModel([output])):
            code = main(['run', '--local', '--home', str(self.home), *options])
        result = json.loads(stdout.getvalue().splitlines()[-1])
        return code, result, stderr.getvalue()

    def test_initial_revision_identifies_creating_invocation_and_later_runs_reuse_it(self):
        code, first, _ = self.invoke(response(finish(False)))
        self.assertEqual(code, 0)
        records = Path(first['records'])
        self.assertRegex(records.name, DATED_NAME)
        metadata = json.loads((self.home/'state/current/metadata.json').read_text())
        self.assertEqual(metadata['invocation_id'], records.name)
        self.assertRegex(metadata['revision'], DATED_NAME)
        marker = json.loads((records/'record.json').read_text())
        self.assertEqual(marker['status'], 'stopped')
        events = [json.loads(line) for line in (records/'events.jsonl').read_text().splitlines()]
        initial_revision=next(e['revision'] for e in events if e['event']=='state_ready')
        self.assertTrue((self.home/'state/revisions'/initial_revision).is_dir())
        code, second, _ = self.invoke(response(finish(False)))
        self.assertEqual(code, 0)
        self.assertNotEqual(second['records'], first['records'])
        self.assertEqual(json.loads((self.home/'state/revisions'/metadata['revision']/'metadata.json').read_text()),metadata)

    def test_updated_revision_identifies_its_new_invocation(self):
        _, initial_run, _ = self.invoke(response(finish(False)))
        before = json.loads((self.home/'state/current/metadata.json').read_text())
        code, updated_run, _ = self.invoke(response(tool('update_state', {
            'expected_revision': before['revision'], 'reason': 'new invocation'})))
        self.assertEqual(code, 2)
        self.assertEqual(updated_run['reason'], 'cycle_limit')
        saved = json.loads((self.home/'state/current/metadata.json').read_text())
        self.assertEqual(saved['parent'], before['revision'])
        self.assertEqual(saved['invocation_id'], Path(updated_run['records']).name)
        self.assertEqual(before['invocation_id'], Path(initial_run['records']).name)
        old = self.home/'state/revisions'/before['revision']/'metadata.json'
        self.assertEqual(json.loads(old.read_text()), before)

    def test_resume_source_survives_record_limit_and_remains_unchanged(self):
        self.config.write_text('model="test-model"\nexecution_protocol="graph"\nmax_records=1\n[limits]\nmin_call_interval=0\nmax_calls_per_cycle=1\n')
        code, paused, _ = self.invoke(response(tool('read_state', {})))
        self.assertEqual(code, 2)
        source = Path(paused['records'])
        before = {p.name: p.read_bytes() for p in source.iterdir()}
        code, resumed, _ = self.invoke(response(finish(False)), '--resume', str(source))
        self.assertEqual(code, 0)
        current = Path(resumed['records'])
        self.assertEqual(json.loads((current/'record.json').read_text())['resume_source'], str(source))
        self.assertEqual({p.name: p.read_bytes() for p in source.iterdir()}, before)
        self.assertEqual(len(list((self.home/'records').glob('*/record.json'))), 2)
        code, fresh, _ = self.invoke(response(finish(False)))
        self.assertEqual(code, 0)
        self.assertFalse(source.exists())
        self.assertFalse(current.exists())
        self.assertTrue(Path(fresh['records']).exists())

    def test_cleanup_failure_does_not_change_stopped_or_paused_outcome(self):
        for output, expected in ((response(finish(False)), 0), (response(tool('read_state', {})), 2)):
            with self.subTest(expected=expected), \
                 patch('bootstrap_graph.cli.prune_records', side_effect=PermissionError('cleanup denied')):
                code, result, stderr = self.invoke(output)
                self.assertEqual(code, expected)
                self.assertIn('Run outcome unchanged', stderr)
                events = (Path(result['records'])/'events.jsonl').read_text()
                self.assertIn('record_retention_warning', events)

    def test_bad_record_limit_is_rejected_before_model_calls(self):
        for value in ('-1', 'true', '1.5', '"2"'):
            self.config.write_text(f'model="test-model"\nexecution_protocol="graph"\nmax_records={value}\n')
            with self.subTest(value=value), patch('sys.stderr', io.StringIO()), \
                 patch('bootstrap_graph.cli.OpenAIModel') as client:
                self.assertEqual(main(['run', '--local', '--home', str(self.home)]), 1)
                client.assert_not_called()
