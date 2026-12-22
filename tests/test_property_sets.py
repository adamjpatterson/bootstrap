"""Property replacements delegate old-value matching, not selection of graph edits."""
import tempfile
import unittest
from pathlib import Path
from rdflib import Literal, URIRef
from rdflib.plugins.parsers.notation3 import BadSyntax
from bootstrap_graph.worker import parse_graph, state_action
from graph_fixture import process_graph


class PropertySetTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        extra = '<urn:item> <urn:summary> "Old text with \\"quotes\\" and a newline\\nthat need not be copied", "Another value" ; <urn:keep> "Untouched" .'
        self.initial = self.call('initialize', graph_text=process_graph(extra=extra),
                                 base_iri='https://example.test/folder/graph.ttl')

    def call(self, action, **kwargs):
        return state_action({'action': action, 'state_dir': str(self.root/'state'), **kwargs})

    def update(self, text, **kwargs):
        args = {'expected_revision': self.initial['revision'], 'set_turtle': text, 'reason': 'set values'}
        args.update(kwargs)
        return self.call('update_state', arguments=args)

    def test_replaces_complete_value_sets_and_preserves_unselected_keys(self):
        saved = self.update('<urn:item> <urn:summary> "New text", "Second new value" . <urn:new> <urn:status> "New key" .')
        graph = parse_graph(saved['graph'])
        self.assertEqual(set(graph.objects(URIRef('urn:item'), URIRef('urn:summary'))),
                         {Literal('New text'), Literal('Second new value')})
        self.assertIn((URIRef('urn:item'), URIRef('urn:keep'), Literal('Untouched')), graph)
        self.assertIn((URIRef('urn:new'), URIRef('urn:status'), Literal('New key')), graph)
        self.assertEqual(saved['parent'], self.initial['revision'])

    def test_relative_terms_use_saved_base(self):
        saved = self.update('<item> <status> "set" .')
        self.assertIn((URIRef('https://example.test/folder/item'),
                       URIRef('https://example.test/folder/status'), Literal('set')), parse_graph(saved['graph']))

    def test_entry_point_can_change_atomically_with_new_operation(self):
        saved = self.update('@prefix q: <urn:bootstrap:> . q:Process q:entryPoint <urn:new> . <urn:new> a q:Operation ; q:procedure "New procedure" .')
        self.assertIn((URIRef('urn:bootstrap:Process'), URIRef('urn:bootstrap:entryPoint'), URIRef('urn:new')), parse_graph(saved['graph']))

    def test_invalid_entry_and_blank_nodes_do_not_change_saved_state(self):
        for text in ['@prefix q: <urn:bootstrap:> . q:Process q:entryPoint <urn:undeclared> .',
                     '<urn:item> <urn:summary> [ <urn:value> "Anonymous" ] .', '', 'not turtle']:
            with self.subTest(text=text):
                with self.assertRaises((ValueError, BadSyntax)):
                    self.update(text)
                self.assertEqual(self.call('read_state'), self.initial)

    def test_set_mode_cannot_mix_with_other_edit_modes(self):
        for extra in [{'add_turtle':'<urn:a> <urn:b> <urn:c> .'},
                      {'remove_turtle':'<urn:item> <urn:keep> "Untouched" .'},
                      {'graph_turtle':process_graph()}]:
            with self.subTest(extra=extra):
                with self.assertRaisesRegex(ValueError, 'not'):
                    self.update('<urn:item> <urn:summary> "set" .', **extra)
                self.assertEqual(self.call('read_state'), self.initial)

    def test_stale_revision_is_rejected_before_replacing_values(self):
        saved = self.update('<urn:item> <urn:summary> "First" .')
        with self.assertRaisesRegex(ValueError, 'Revision conflict'):
            self.update('<urn:item> <urn:summary> "Stale" .')
        self.assertEqual(self.call('read_state'), saved)

    def test_absent_exact_removal_is_not_silently_converted_to_set(self):
        with self.assertRaisesRegex(ValueError, 'removal triple is absent'):
            self.call('update_state', arguments={'expected_revision':self.initial['revision'],
                'remove_turtle':'<urn:item> <urn:summary> "Wrong old value" .','reason':'remove'})
        self.assertEqual(self.call('read_state'), self.initial)
