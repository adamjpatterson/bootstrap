import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rdflib import Graph, URIRef
from bootstrap_graph.worker import parse_graph, state_action, validate
from graph_fixture import process_graph

EDGE = '<urn:test:Start> <urn:test:next> <urn:test:Act> .'
GRAPH = process_graph(extra=EDGE)


class StateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.state_dir = self.root / "state"
        (self.root / "graph.ttl").write_text(GRAPH)
        self.initial = self.action("initialize", graph_path=str(self.root / "graph.ttl"))

    def action(self, action, **kwargs):
        return state_action({"action": action, "state_dir": str(self.state_dir), **kwargs})

    def update(self, **kwargs):
        args = dict(expected_revision=self.initial["revision"], add_turtle=None,
                    remove_turtle=None, graph_turtle=None, reason="test")
        args.update(kwargs)
        return self.action("update_state", arguments=args)

    def test_graph_update_and_reinitialization_preserve_current(self):
        new = self.update(graph_turtle=process_graph('urn:Start'))
        self.assertEqual(new["parent"], self.initial["revision"])
        self.assertNotEqual(new["revision"], self.initial["revision"])
        again = self.action("initialize", graph_path="missing")
        self.assertEqual(again, new)
        self.assertEqual(len(list((self.state_dir / 'revisions').iterdir())), 2)

    def test_broken_current_link_is_not_reinitialized(self):
        current = self.state_dir / "current"
        current.unlink()
        current.symlink_to("revisions/missing")
        revisions = set((self.state_dir / "revisions").iterdir())
        with self.assertRaisesRegex(ValueError, "Active state link is broken"):
            self.action("initialize", graph_path=str(self.root / "graph.ttl"))
        self.assertEqual(current.readlink(), Path("revisions/missing"))
        self.assertEqual(set((self.state_dir / "revisions").iterdir()), revisions)
        current.unlink()
        current.symlink_to(Path("revisions") / self.initial["revision"])
        self.assertEqual(self.action("read_state"), self.initial)

    def test_patch_removes_old_edge_and_adds_new_edges_atomically(self):
        new = self.update(remove_turtle=EDGE,
                          add_turtle='<urn:test:Start> <urn:test:next> <urn:test:Review> . <urn:test:Review> <urn:test:next> <urn:test:Act> .')
        graph = parse_graph(new["graph"])
        self.assertEqual(len(graph), 5)
        self.assertNotIn((URIRef('urn:test:Start'), URIRef('urn:test:next'), URIRef('urn:test:Act')), graph)

    def test_rejected_changes_preserve_current_graph(self):
        for args in ({"graph_turtle": "broken"}, {"seed": ""},
                     {"remove_turtle": '<urn:missing> <urn:p> <urn:o> .'},
                     {"add_turtle": '[] <urn:p> "value" .'},
                     {"expected_revision": "stale"},
                     {"graph_turtle": GRAPH, "add_turtle": GRAPH},
                     {"remove_turtle": GRAPH}):
            with self.subTest(args=args), self.assertRaises(Exception):
                self.update(**args)
            self.assertEqual(self.action("read_state"), self.initial)

    def test_full_replacement_allows_blank_nodes_and_renamed_entry(self):
        new = self.update(graph_turtle=process_graph('urn:New', '<urn:New> <urn:uses> [ <urn:detail> "retained" ] .'))
        self.assertEqual(len(parse_graph(new["graph"])), 5)

    def test_failure_before_current_commit_preserves_previous_graph(self):
        from bootstrap_graph import worker
        original = worker.os.replace
        def fail_current(source, target):
            if Path(target).name == 'current':
                raise OSError('simulated disk error')
            original(source, target)
        with patch.object(worker.os, 'replace', side_effect=fail_current):
            with self.assertRaises(OSError):
                self.update(graph_turtle=process_graph("urn:Updated"))
        self.assertEqual(self.action("read_state"), self.initial)

    def test_invalid_external_edit_is_rejected(self):
        path = self.state_dir / "current" / "graph.ttl"
        path.write_text("broken")
        with self.assertRaises(Exception):
            self.action("read_state")

    def test_relative_links_survive_import_and_patches(self):
        self.update(graph_turtle=process_graph(extra='<urn:item> <urn:source> <materials/reference.txt> .'))
        current = self.action("read_state")
        graph = parse_graph(current["graph"])
        expected = URIRef((self.root/'materials/reference.txt').as_uri())
        self.assertIn((URIRef('urn:item'), URIRef('urn:source'), expected), graph)
        args = {"expected_revision": current["revision"], "reason": "patch relative link",
                "remove_turtle": '<urn:item> <urn:source> <materials/reference.txt> .',
                "add_turtle": '<urn:item> <urn:source> <materials/next.txt> .'}
        changed = self.action("update_state", arguments=args)
        self.assertIn((URIRef('urn:item'), URIRef('urn:source'), URIRef((self.root/'materials/next.txt').as_uri())), parse_graph(changed["graph"]))

    def test_entry_contract_rejects_invalid_graphs_without_saving(self):
        valid = process_graph()
        cases = [
            valid.replace('q:Process q:entryPoint <urn:test:Start> .', ''),
            valid + 'q:Process q:entryPoint <urn:Second> .',
            valid.replace('q:entryPoint <urn:test:Start>', 'q:entryPoint "Start"'),
            valid.replace('a q:Operation', 'a q:SomethingElse'),
            valid.replace('"Carry out the fixture task."', '""'),
            valid.replace('"Carry out the fixture task."', 'q:NonLiteral'),
            valid + '<urn:test:Start> q:procedure "Second procedure" .',
            valid.replace('q:entryPoint <urn:test:Start>', 'q:entryPoint []'),
        ]
        for graph in cases:
            with self.subTest(graph=graph), self.assertRaises(ValueError):
                self.update(graph_turtle=graph)
            self.assertEqual(self.action('read_state'), self.initial)

    def test_patch_can_retarget_entry_and_define_operation_atomically(self):
        changed = self.update(
            remove_turtle='<urn:bootstrap:Process> <urn:bootstrap:entryPoint> <urn:test:Start> .',
            add_turtle='''@prefix q: <urn:bootstrap:> .
q:Process q:entryPoint <urn:New> .
<urn:New> a q:Operation ; q:procedure "Use the new operation." .''')
        self.assertIn((URIRef('urn:bootstrap:Process'), URIRef('urn:bootstrap:entryPoint'), URIRef('urn:New')), parse_graph(changed['graph']))
        self.assertNotIn('seed', changed)
        self.assertFalse(list((self.state_dir/'current').glob('bootstrap.*')))
