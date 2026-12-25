"""Check that the bundled process offers reflection and a route to completion."""
import unittest
from rdflib import Graph, Namespace, RDF
from bootstrap_graph.defaults import template_path
from bootstrap_graph.worker import validate

Q = Namespace('urn:bootstrap:')


class SeedProcessTests(unittest.TestCase):
    def test_process_enters_orientation_without_a_second_bootstrap(self):
        graph = Graph().parse(template_path('graph.ttl'), format='turtle')
        self.assertEqual(set(graph.objects(Q.Process, Q.entryPoint)), {Q.Orient})
        self.assertFalse(any(Q.Bootstrap in triple for triple in graph))
        self.assertEqual(set(graph.objects(Q.Orient, Q.uses)), {Q.Purpose, Q.Continuation})
        procedure = str(graph.value(Q.Orient, Q.procedure))
        self.assertIn('Read the current purpose, retained findings and continuation.', procedure)
        operations = set(graph.subjects(RDF.type, Q.Operation))
        reached, pending = set(), [Q.Orient]
        while pending:
            node = pending.pop()
            if node not in reached:
                reached.add(node)
                pending.extend(graph.objects(node, Q.next))
        self.assertEqual(reached, operations)

    def test_action_results_pass_through_reflection_before_continuing(self):
        graph = Graph().parse(template_path('graph.ttl'), format='turtle')
        validate({"graph": graph.serialize(format="turtle")})
        self.assertEqual(set(graph.objects(Q.Act, Q.next)), {Q.Preserve})
        self.assertIn(Q.Reflect,set(graph.objects(Q.Orient,Q.next)))
        self.assertIn('latestResult',str(graph.value(Q.Orient,Q.procedure)))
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
