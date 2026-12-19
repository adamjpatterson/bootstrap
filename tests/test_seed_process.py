"""Check that the bundled process offers reflection and a route to completion."""
import unittest
from rdflib import Graph, Namespace, RDF
from bootstrap_graph.defaults import template_path
from bootstrap_graph.worker import validate

Q = Namespace('urn:bootstrap:')


class SeedProcessTests(unittest.TestCase):
    def test_action_results_pass_through_reflection_before_continuing(self):
        graph = Graph().parse(template_path('graph.ttl'), format='turtle')
        validate({"graph": graph.serialize(format="turtle")})
        self.assertEqual(set(graph.objects(Q.Act, Q.next)), {Q.Reflect})
        self.assertEqual(set(graph.objects(Q.Reflect, Q.next)), {Q.Act, Q.Preserve})
        self.assertEqual(set(graph.objects(Q.Preserve, Q.next)), {Q.Act, Q.Finish})
        operations = set(graph.subjects(RDF.type, Q.Operation))
        for operation in operations:
            reached, pending = set(), [operation]
            while pending:
                node = pending.pop()
                if node not in reached:
                    reached.add(node)
                    pending.extend(graph.objects(node, Q.next))
            self.assertIn(Q.Finish, reached, operation)
            self.assertTrue(reached <= operations)
