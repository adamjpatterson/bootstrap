"""Snapshot-local namespace inheritance without changing command bodies."""
import unittest
from rdflib import URIRef,Literal
from bootstrap_graph.graph_presentation import load,apply_edits
from test_graph_candidate import edits,SEED
from bootstrap_graph.graph_exchange import materialize
from bootstrap_graph.graph_frame import parse_frame
class Prefixes(unittest.TestCase):
    def state(self,text):return {'graph':text,'base_iri':'https://example.test/base/'}
    def test_all_selective_modes_inherit(self):
        for stable in [False,True]:
            with self.subTest(stable=stable):
                state=self.state('@prefix t: <urn:t:> . t:a t:p "old" .')
                result=apply_edits(state,edits(set_turtle='t:a t:p "new" .'),stable)
                self.assertIn((URIRef('urn:t:a'),URIRef('urn:t:p'),Literal('new')),load(result))
                result=apply_edits(state,edits(remove_turtle='t:a t:p "old" .',add_turtle='t:b t:p "new" .'),stable)
                self.assertNotIn((URIRef('urn:t:a'),URIRef('urn:t:p'),Literal('old')),load(result))
                self.assertIn((URIRef('urn:t:b'),URIRef('urn:t:p'),Literal('new')),load(result))
    def test_explicit_declaration_overrides_only_edit(self):
        state=self.state('@prefix t: <urn:old:> . t:a t:p "old" .')
        result=apply_edits(state,edits(add_turtle='@prefix t: <urn:new:> . t:b t:p "new" .'),True)
        g=load(result)
        self.assertIn((URIRef('urn:old:a'),URIRef('urn:old:p'),Literal('old')),g)
        self.assertIn((URIRef('urn:new:b'),URIRef('urn:new:p'),Literal('new')),g)
        self.assertEqual(str(dict(g.namespaces())['t']),'urn:old:')
    def test_unknown_prefix_has_clear_error(self):
        with self.assertRaisesRegex(ValueError,'prefixes declared in the supplied graph'):
            apply_edits(self.state(SEED),edits(add_turtle='unknown:a unknown:p "value" .'),True)
    def test_prefixes_do_not_leak_between_snapshots(self):
        apply_edits(self.state('@prefix t: <urn:t:> . t:a t:p "old" .'),edits(add_turtle='t:b t:p "new" .'))
        with self.assertRaises(ValueError):apply_edits(self.state(SEED),edits(add_turtle='t:b t:p "new" .'))
    def test_remove_declarations_do_not_leak_to_add_section(self):
        state=self.state('@prefix t: <urn:t:> . t:a t:p "old" .')
        with self.assertRaises(ValueError):apply_edits(state,edits(remove_turtle='@prefix v: <urn:t:> . v:a v:p "old" .',add_turtle='v:b v:p "new" .'))
    def test_remove_override_does_not_change_add_inheritance(self):
        state=self.state('@prefix t: <urn:old:> . <urn:new:a> <urn:new:p> "remove" . t:a t:p "keep" .')
        result=apply_edits(state,edits(remove_turtle='@prefix t: <urn:new:> . t:a t:p "remove" .',add_turtle='t:b t:p "added" .'),True)
        self.assertIn((URIRef('urn:old:b'),URIRef('urn:old:p'),Literal('added')),load(result))
    def test_empty_prefix_and_relative_namespaces(self):
        state=self.state('@prefix : <../vocab/> . :a :p "old" .')
        result=apply_edits(state,edits(add_turtle=':b :p "new" .'),True)
        self.assertIn((URIRef('https://example.test/vocab/b'),URIRef('https://example.test/vocab/p'),Literal('new')),load(result))
    def test_full_replacement_is_standalone(self):
        with self.assertRaises(SyntaxError):apply_edits(self.state('@prefix t: <urn:t:> . t:a t:p "old" .'),edits(graph_turtle='t:b t:p "new" .'))
    def test_inherited_rdf_type_and_exact_body(self):
        state=self.state(SEED+'\n@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> . @prefix x: <urn:bootstrap:exchange:> .')
        body='  printf \"literal\\path\"\n'
        frame=parse_frame('Edit: set\nq:New rdf:type q:Operation ; q:procedure "New." . x:Round x:directive x:execute ; x:action "shell" ; x:result q:Outcome .\n---BOOTSTRAP-BODY---\n'+body)
        result=materialize(state,frame.edits,frame.body,True)
        self.assertEqual(frame.body,body);self.assertIn((URIRef('urn:bootstrap:New'),URIRef('http://www.w3.org/1999/02/22-rdf-syntax-ns#type'),URIRef('urn:bootstrap:Operation')),load(result))
if __name__=='__main__':unittest.main()
