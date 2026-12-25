import fcntl
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rdflib import URIRef
from bootstrap_graph.cli import main
from bootstrap_graph.executor import Executor
from bootstrap_graph.worker import parse_graph
from graph_fixture import process_graph

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT/'src/bootstrap_graph/templates'
LEGACY_INSTRUCTIONS = ROOT/'tests/fixtures/instructions.md'


@unittest.skipIf(os.geteuid() == 0, 'Local mode refuses root')
class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)/'instance'
        self.state = self.home/'state'
        self.legacy = self.state/'revisions/old'
        self.legacy.mkdir(parents=True)
        (self.legacy/'graph.ttl').write_text(process_graph('urn:Old', '<urn:item> <urn:source> <notes.txt> .'))
        (self.legacy/'bootstrap.md').write_text('Enter at <urn:Old>.')
        (self.legacy/'metadata.json').write_text(json.dumps({'revision':'old','parent':None,'reason':'legacy','base_iri':'file:///original/graph.ttl'}))
        (self.state/'current').symlink_to('revisions/old')
        (self.home/'instructions.md').write_text('Original fixed instructions.')
        (self.home/'records').mkdir()
        (self.home/'records/old.json').write_text('Historical record.')
        self.before={p.name:p.read_bytes() for p in self.legacy.iterdir()}
        self.executor=Executor(self.home/'work',self.state,local=True)

    def migrate(self, entry='urn:Old', extra=()):
        args=['migrate','--local','--home',str(self.home),'--entry-point',entry,
              '--instructions',str(LEGACY_INSTRUCTIONS),*extra]
        output=io.StringIO()
        with patch('sys.stdout',output), patch('sys.stderr',output):
            code=main(args)
        return code,output.getvalue()

    def test_legacy_state_requires_explicit_migration(self):
        for name in ('read_state','initialize'):
            with self.subTest(action=name), self.assertRaisesRegex(ValueError,'explicit migrate'):
                self.executor.call(name, graph_path='missing')
        self.assertEqual((self.state/'current').resolve(),self.legacy)

    def test_migration_preserves_history_and_installs_graph_only_instructions(self):
        code, output=self.migrate()
        self.assertEqual(code,0,output)
        current=self.executor.call('read_state')
        self.assertEqual(current['parent'],'old')
        self.assertEqual(current['format_version'],2)
        self.assertNotIn('seed',current)
        self.assertEqual(list((self.state/'current').glob('bootstrap.*')),[])
        self.assertEqual({p.name:p.read_bytes() for p in self.legacy.iterdir()},self.before)
        self.assertEqual((self.home/'records/old.json').read_text(),'Historical record.')
        self.assertEqual((self.home/'instructions.md').read_text(),LEGACY_INSTRUCTIONS.read_text())
        graph=parse_graph(current['graph'])
        self.assertIn((URIRef('urn:item'),URIRef('urn:source'),URIRef('file:///original/notes.txt')),graph)
        self.assertIn((URIRef('urn:bootstrap:Process'),URIRef('urn:bootstrap:entryPoint'),URIRef('urn:Old')),graph)

    def test_invalid_target_restores_instructions_and_active_state(self):
        for target in ('urn:Missing','relative-name','urn:bad name','urn:bad>'):
            with self.subTest(target=target):
                code,_=self.migrate(target)
                self.assertEqual(code,1)
                self.assertEqual((self.home/'instructions.md').read_text(),'Original fixed instructions.')
                self.assertEqual((self.state/'current').resolve(),self.legacy)

    def test_migration_requires_explicit_arguments_and_is_not_repeatable(self):
        with patch('sys.stderr',io.StringIO()):
            self.assertEqual(main(['migrate','--local','--home',str(self.home)]),1)
        self.assertEqual(self.migrate()[0],0)
        revision=self.executor.call('read_state')['revision']
        self.assertEqual(self.migrate()[0],1)
        self.assertEqual(self.executor.call('read_state')['revision'],revision)

    def test_migration_respects_instance_lock(self):
        with (self.home/'.runtime.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            code,output=self.migrate()
        self.assertEqual(code,1)
        self.assertIn('Another Host',output)
        self.assertEqual((self.state/'current').resolve(),self.legacy)

    def test_legacy_text_seed_does_not_need_to_be_rewritten(self):
        (self.legacy/'bootstrap.md').rename(self.legacy/'bootstrap.txt')
        before=(self.legacy/'bootstrap.txt').read_bytes()
        self.assertEqual(self.migrate()[0],0)
        self.assertEqual((self.legacy/'bootstrap.txt').read_bytes(),before)

    def test_lost_reply_after_commit_keeps_new_instructions(self):
        original = Executor.call
        def lose_reply(executor, action, *args, **kwargs):
            result = original(executor, action, *args, **kwargs)
            if action == 'migrate_state':
                raise RuntimeError('reply lost after commit')
            return result
        with patch.object(Executor, 'call', lose_reply):
            code, output = self.migrate()
        self.assertEqual(code, 0, output)
        self.assertEqual(self.executor.call('read_state')['format_version'], 2)
        self.assertEqual((self.home/'instructions.md').read_text(), LEGACY_INSTRUCTIONS.read_text())
        self.assertFalse((self.home/'.migration.json').exists())

    def test_unconfirmed_commit_blocks_execution_until_reconciled(self):
        original = Executor.call
        committed = False
        def lose_reply_and_status(executor, action, *args, **kwargs):
            nonlocal committed
            if action == 'migration_status' and committed:
                raise RuntimeError('worker unavailable')
            result = original(executor, action, *args, **kwargs)
            if action == 'migrate_state':
                committed = True
                raise RuntimeError('reply lost')
            return result
        with patch.object(Executor, 'call', lose_reply_and_status):
            self.assertEqual(self.migrate()[0], 1)
        self.assertTrue((self.home/'.migration.json').exists())
        revision = self.executor.call('read_state')['revision']
        (self.home/'runtime.toml').write_text('model="test-model"\nexecution_protocol="graph"\n')
        for command in ('init', 'run'):
            with patch('sys.stderr', io.StringIO()) as output, patch('bootstrap_graph.cli.OpenAIModel') as model:
                self.assertEqual(main([command, '--local', '--home', str(self.home)]), 1)
                self.assertIn('recovery is pending', output.getvalue())
                model.assert_not_called()
        self.assertEqual(self.migrate()[0], 0)
        self.assertEqual(self.executor.call('read_state')['revision'], revision)
        self.assertFalse((self.home/'.migration.json').exists())

    def test_interruption_before_commit_restores_old_instructions_on_retry(self):
        original = Executor.call
        def interrupt(executor, action, *args, **kwargs):
            if action == 'migrate_state':
                raise KeyboardInterrupt()
            return original(executor, action, *args, **kwargs)
        with patch.object(Executor, 'call', interrupt), self.assertRaises(KeyboardInterrupt):
            self.migrate()
        self.assertTrue((self.home/'.migration.json').exists())
        self.assertEqual((self.state/'current').resolve(), self.legacy)
        code, output = self.migrate()
        self.assertEqual(code, 1)
        self.assertIn('original instructions restored', output)
        self.assertEqual((self.home/'instructions.md').read_text(), 'Original fixed instructions.')
        self.assertFalse((self.home/'.migration.json').exists())
        self.assertEqual(self.migrate()[0], 0)

    def test_failed_intent_cleanup_recovers_without_another_revision(self):
        with patch('bootstrap_graph.cli.clear_migration', side_effect=OSError('directory unavailable')):
            self.assertEqual(self.migrate()[0], 1)
        revision = self.executor.call('read_state')['revision']
        self.assertTrue((self.home/'.migration.json').exists())
        self.assertEqual(self.migrate()[0], 0)
        self.assertEqual(self.executor.call('read_state')['revision'], revision)

    def test_unrelated_commit_is_not_mistaken_for_this_migration(self):
        original = Executor.call
        def different_id(executor, action, *args, **kwargs):
            result = original(executor, action, *args, **kwargs)
            if action == 'migrate_state':
                path = self.state/'current/metadata.json'
                metadata = json.loads(path.read_text())
                metadata['migration_id'] = 'unrelated-transaction'
                path.write_text(json.dumps(metadata))
                raise RuntimeError('lost reply')
            return result
        with patch.object(Executor, 'call', different_id):
            code, _ = self.migrate()
        self.assertEqual(code, 1)
        self.assertTrue((self.home/'.migration.json').exists())
