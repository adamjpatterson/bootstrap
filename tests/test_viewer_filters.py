"""Multi-type metadata and the viewer's actual visibility predicate."""
import json
import re
import shutil
import subprocess
import unittest
from importlib.resources import files
from rdflib import Graph
from bootstrap_graph.viewer import graph_data

FIXTURE = '''@prefix ex: <urn:test:> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
ex:A a rdfs:Class . ex:B a rdfs:Class .
ex:p a rdf:Property ; rdfs:label "Connection property" .
ex:q a rdf:Property .
ex:a a ex:A, ex:B ; ex:p ex:b ; rdfs:label "Alpha" .
ex:b a ex:B ; ex:q ex:untyped .
ex:untyped rdfs:label "Untyped" .
'''


class FilterTests(unittest.TestCase):
    def test_all_types_have_stable_identifiers_and_display_labels(self):
        data=graph_data(Graph().parse(data=FIXTURE,format='turtle'),'Types')
        a=next(node for node in data['nodes'] if node['term']=='<urn:test:a>')
        self.assertEqual({value['id'] for value in a['types']},{'urn:test:A','urn:test:B'})
        self.assertTrue(all(value['label'] and value['color'].startswith('#') for value in a['types']))
        untyped=next(node for node in data['nodes'] if node['term']=='<urn:test:untyped>')
        self.assertEqual(untyped['types'][0]['id'],'@resource')
        literal=next(node for node in data['nodes'] if node['kind']=='Literal')
        self.assertEqual(literal['types'][0]['id'],'@literal')

    @unittest.skipUnless(shutil.which('node'),'Optional Node runtime for visibility logic')
    def test_any_enabled_type_keeps_node_and_hiding_properties_keeps_relationships(self):
        data=graph_data(Graph().parse(data=FIXTURE,format='turtle'),'Types')
        template=files('bootstrap_graph').joinpath('web_assets/viewer.html').read_text(encoding='utf-8')
        functions=re.search(r'function nodeTypes[^\n]+\nfunction nodeVisible[^\n]+',template).group()
        program='const assert=require("assert/strict");let hiddenTypes=new Set();\n'+functions+'\nconst data='+json.dumps(data)+''';
const a=data.nodes.find(n=>n.term==='<urn:test:a>'), b=data.nodes.find(n=>n.term==='<urn:test:b>');
hiddenTypes.add('urn:test:A');assert.equal(nodeVisible(a),true);
hiddenTypes.add('urn:test:B');assert.equal(nodeVisible(a),false);assert.equal(nodeVisible(b),false);
hiddenTypes=new Set(['http://www.w3.org/1999/02/22-rdf-syntax-ns#Property']);
const allowed=new Set(data.nodes.filter(nodeVisible).map(n=>n.id));
assert.ok(data.edges.filter(([s,o])=>allowed.has(s)&&allowed.has(o)).some(([s,o])=>s===a.id&&o===b.id));
const property=data.nodes.find(n=>n.term==='<urn:test:p>');assert.equal(nodeVisible(property),false);
hiddenTypes=new Set(['@resource']);assert.equal(nodeVisible(data.nodes.find(n=>n.term==='<urn:test:untyped>')),false);
hiddenTypes.clear();assert.ok(data.nodes.every(nodeVisible));
'''
        result=subprocess.run(['node','-e',program],capture_output=True,text=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
