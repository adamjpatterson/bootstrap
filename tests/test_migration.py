import fcntl
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rdflib import URIRef
from bootstrap.cli import main
from bootstrap.executor import Executor
from bootstrap.worker import parse_graph
from graph_fixture import process_graph

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipIf(os.geteuid() == 0, 'Local mode refuses root')
class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)/'entity'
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
              '--instructions',str(ROOT/'instructions.md'),*extra]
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
        self.assertEqual((self.home/'instructions.md').read_text(),(ROOT/'instructions.md').read_text())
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

    def test_migration_respects_entity_lock(self):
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
