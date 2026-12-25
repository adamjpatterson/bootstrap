import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rdflib import Graph, Namespace
from bootstrap_graph.cli import main
from graph_fixture import process_graph

ROOT=Path(__file__).resolve().parents[1]
TEMPLATES = ROOT/'src/bootstrap_graph/templates'


@unittest.skipIf(os.geteuid()==0,'Local mode refuses root')
class DefaultTemplateTests(unittest.TestCase):
    def invoke(self, root, *options):
        output=io.StringIO()
        with patch('bootstrap_graph.defaults.Path.cwd',return_value=root), \
             patch('sys.stdout',output), patch('sys.stderr',output), \
             patch.dict(os.environ,{},clear=True):
            code=main(['init','--local','--home',str(root/'instance'),*options])
        return code,output.getvalue()

    def test_broken_instance_configuration_is_not_treated_as_missing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            home = root / 'instance'
            home.mkdir()
            config = home / 'runtime.toml'
            config.symlink_to(root / 'missing-config.toml')
            code, output = self.invoke(root)
            self.assertEqual(code, 1, output)
            self.assertIn('runtime.toml', output)
            self.assertTrue(config.is_symlink())
            self.assertFalse((home / 'system.ttl').exists())
            self.assertFalse((home / 'initial-graph.ttl').exists())

    def test_init_from_empty_directory_creates_complete_instance_without_key(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            code,output=self.invoke(root)
            self.assertEqual(code,0,output)
            home=root/'instance'
            self.assertEqual((home/'runtime.toml').read_bytes(),(TEMPLATES/'runtime.example.toml').read_bytes())
            self.assertEqual((home/'system.ttl').read_bytes(),(TEMPLATES/'system.ttl').read_bytes())
            self.assertFalse((home/'state/current').exists())
            graph=Graph().parse(home/'initial-graph.ttl',format='turtle')
            self.assertEqual(set(graph),set(Graph().parse(TEMPLATES/'graph.ttl',format='turtle')))
            self.assertFalse((root/'graph.ttl').exists())
            self.assertFalse((root/'instructions.md').exists())

    def test_local_templates_take_precedence_and_existing_instance_is_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/'graph.ttl').write_text(process_graph('urn:LocalStart'))
            (root/'instructions.md').write_text('Local operator instructions.')
            (root/'runtime.example.toml').write_text('model="local-model"\nexecution_protocol="graph"\n')
            self.assertEqual(self.invoke(root)[0],0)
            home=root/'instance'
            self.assertEqual((home/'instructions.md').read_text(),'Local operator instructions.')
            self.assertEqual((home/'runtime.toml').read_text(),'model="local-model"\nexecution_protocol="graph"\n')
            q=Namespace('urn:bootstrap:')
            self.assertFalse((home/'state/current').exists())
            graph=Graph().parse(home/'initial-graph.ttl',format='turtle')
            self.assertEqual(str(graph.value(q.Process,q.entryPoint)),'urn:LocalStart')
            seed=(home/'initial-graph.ttl').read_bytes()
            for name in ('graph.ttl','instructions.md','runtime.example.toml'):
                (root/name).write_text('changed template')
            self.assertEqual(self.invoke(root)[0],0)
            self.assertEqual((home/'initial-graph.ttl').read_bytes(),seed)
            self.assertEqual((home/'instructions.md').read_text(),'Local operator instructions.')
            self.assertEqual((home/'runtime.toml').read_text(),'model="local-model"\nexecution_protocol="graph"\n')

    def test_explicit_missing_file_is_not_replaced_by_a_default(self):
        for flag in ('--graph','--instructions'):
            with self.subTest(flag=flag),tempfile.TemporaryDirectory() as temp:
                root=Path(temp)
                code,_=self.invoke(root,flag,str(root/'missing'))
                self.assertEqual(code,1)
                self.assertFalse((root/'instance/state/current').exists())

    def test_module_command_works_outside_a_checkout(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            result=subprocess.run([sys.executable,'-I','-B','-m','bootstrap_graph','init','--local','--home','instance'],
                cwd=root,text=True,capture_output=True,check=False)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(Path(json.loads(result.stdout)['home']),root/'instance')
            self.assertTrue((root/'instance/runtime.toml').is_file())


class PackageVersionTests(unittest.TestCase):
    def test_public_version_matches_distribution_metadata(self):
        from importlib.metadata import version
        from bootstrap_graph import __version__

        project = ROOT / 'pyproject.toml'
        if project.exists():
            from hatchling.builders.wheel import WheelBuilder
            expected = WheelBuilder(str(ROOT)).metadata.version
        else:
            expected = version('bootstrap-graph')
        self.assertEqual(__version__, expected)
