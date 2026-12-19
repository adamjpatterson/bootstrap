import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rdflib import Graph, URIRef
from bootstrap.worker import parse_graph, state_action

GRAPH = '@prefix q: <urn:test:> . q:Start q:next q:Act .'


class StateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.state_dir = self.root / "state"
        (self.root / "graph.ttl").write_text(GRAPH)
        (self.root / "seed.txt").write_text("Enter at q:Start.")
        self.initial = self.action("initialize", graph_path=str(self.root / "graph.ttl"),
                                   seed_path=str(self.root / "seed.txt"))

    def action(self, action, **kwargs):
        return state_action({"action": action, "state_dir": str(self.state_dir), **kwargs})

    def update(self, **kwargs):
        args = dict(expected_revision=self.initial["revision"], add_turtle=None,
                    remove_turtle=None, graph_turtle=None, seed=None, reason="test")
        args.update(kwargs)
        return self.action("update_state", arguments=args)

    def test_pair_update_and_reinitialization_preserve_current(self):
        new = self.update(graph_turtle='<urn:Start> <urn:next> <urn:End> .', seed="Enter at Start.")
        self.assertEqual(new["parent"], self.initial["revision"])
        self.assertNotEqual(new["revision"], self.initial["revision"])
        again = self.action("initialize", graph_path="missing", seed_path="missing")
        self.assertEqual(again, new)
        self.assertEqual(len(list((self.state_dir / 'revisions').iterdir())), 2)

    def test_patch_removes_old_edge_and_adds_new_edges_atomically(self):
        new = self.update(remove_turtle=GRAPH,
                          add_turtle='<urn:test:Start> <urn:test:next> <urn:test:Review> . <urn:test:Review> <urn:test:next> <urn:test:Act> .')
        graph = parse_graph(new["graph"])
        self.assertEqual(len(graph), 2)
        self.assertNotIn((URIRef('urn:test:Start'), URIRef('urn:test:next'), URIRef('urn:test:Act')), graph)

    def test_rejected_changes_preserve_current_pair(self):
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
        new = self.update(graph_turtle='<urn:New> <urn:uses> [ <urn:detail> "retained" ] .',
                          seed='Enter at <urn:New>.')
        self.assertEqual(len(parse_graph(new["graph"])), 2)

    def test_failure_before_current_commit_preserves_previous_pair(self):
        from bootstrap import worker
        original = worker.os.replace
        def fail_current(source, target):
            if Path(target).name == 'current':
                raise OSError('simulated disk error')
            original(source, target)
        with patch.object(worker.os, 'replace', side_effect=fail_current):
            with self.assertRaises(OSError):
                self.update(seed="new seed")
        self.assertEqual(self.action("read_state"), self.initial)

    def test_invalid_external_edit_is_rejected(self):
        path = self.state_dir / "current" / "graph.ttl"
        path.write_text("broken")
        with self.assertRaises(Exception):
            self.action("read_state")

    def test_relative_links_survive_import_and_patches(self):
        self.update(graph_turtle='<urn:item> <urn:source> <materials/reference.txt> .')
        current = self.action("read_state")
        graph = parse_graph(current["graph"])
        expected = URIRef((self.root/'materials/reference.txt').as_uri())
        self.assertIn((URIRef('urn:item'), URIRef('urn:source'), expected), graph)
        args = {"expected_revision": current["revision"], "reason": "patch relative link",
                "remove_turtle": '<urn:item> <urn:source> <materials/reference.txt> .',
                "add_turtle": '<urn:item> <urn:source> <materials/next.txt> .'}
        changed = self.action("update_state", arguments=args)
        self.assertIn((URIRef('urn:item'), URIRef('urn:source'), URIRef((self.root/'materials/next.txt').as_uri())), parse_graph(changed["graph"]))

    def test_legacy_seed_is_read_and_next_revision_uses_markdown(self):
        current = self.state_dir / "current"
        (current / "bootstrap.md").rename(current / "bootstrap.txt")
        self.assertEqual(self.action("read_state"), self.initial)
        revised = self.update(seed="Continue.")
        self.assertEqual(revised["seed"], "Continue.")
        self.assertEqual((current / "bootstrap.md").read_text(), "Continue.")
        self.assertFalse((current / "bootstrap.txt").exists())
