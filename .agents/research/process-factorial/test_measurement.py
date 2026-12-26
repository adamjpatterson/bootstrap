"""Regression checks for the post-hoc role and preservation measurements."""
import unittest
from rdflib import Graph, Literal, RDF, RDFS
from packets import Q, X
from measurement import measure


class MeasurementTests(unittest.TestCase):
    def test_review_name_can_be_retained_state(self):
        before = Graph()
        after = Graph()
        after.add((Q.Review, RDF.type, Q.State))
        after.add((Q.Review, Q.evidence, Q.Document))
        after.add((Q.Review, RDFS.comment, Literal('Qualified finding.')))
        counts, added, _ = measure(before, after)
        self.assertEqual(added, {(Q.Review, Q.evidence, Q.Document)})
        self.assertEqual(counts['domain_literal_pairs_changed'], 1)
        self.assertTrue(counts['working_state_content_submission'])

    def test_operation_role_excluded_regardless_of_name(self):
        before = Graph()
        before.add((Q.CustomOperation, RDF.type, Q.Operation))
        after = Graph()
        for triple in before:
            after.add(triple)
        after.add((Q.CustomOperation, Q.next, Q.Other))
        after.add((Q.CustomOperation, Q.procedure, Literal('Act.')))
        counts, added, _ = measure(before, after)
        self.assertFalse(added)
        self.assertFalse(counts['working_state_edit_submission'])

    def test_host_writes_and_type_only_edits_are_distinguished(self):
        before = Graph()
        after = Graph()
        after.add((Q.Result, X.observation, Literal('Actual result.')))
        after.add((X.Round, X.latestResult, Q.Result))
        counts, _, _ = measure(before, after)
        self.assertFalse(counts['working_state_edit_submission'])
        after.add((Q.Finding, RDF.type, Q.State))
        counts, _, _ = measure(before, after)
        self.assertTrue(counts['working_state_edit_submission'])
        self.assertFalse(counts['working_state_content_submission'])

    def test_literal_revisions_and_deletions_count_without_new_links(self):
        before = Graph()
        before.add((Q.Findings, RDFS.comment, Literal('Earlier account.')))
        after = Graph()
        after.add((Q.Findings, RDFS.comment, Literal('Revised account.')))
        counts, added, removed = measure(before, after)
        self.assertFalse(added | removed)
        self.assertEqual(counts['working_state_added_triples'], 1)
        self.assertEqual(counts['working_state_removed_triples'], 1)
        self.assertEqual(counts['domain_literal_pairs_changed'], 1)
        self.assertTrue(counts['working_state_content_submission'])


if __name__ == '__main__':
    unittest.main()
