"""Scripted, transport-matched continuation checks; no provider requests."""
import json
import unittest
from rdflib import URIRef, Literal
from bridge import Action, InvalidAction, View
from contexts import Context, Q, X, initial_graph
from bootstrap_graph.graph_presentation import load
from bootstrap_graph.graph_reflection import pending_reflection

BODY = '{"name":"respond","arguments":{"content":"What is your email?"}}'


def frame(condition, directive='execute', memory='{}', destination='q:Result'):
    body = BODY if directive == 'execute' else ''
    if condition == 'graph':
        fields = f'x:Round x:directive x:{directive}'
        if directive == 'execute':
            fields += f' ; x:action "benchmark" ; x:result {destination}'
        return f'Edit: set\n{fields} .\n---BOOTSTRAP-BODY---\n{body}'
    state = '\nState:\n' + memory if condition == 'fixed' else ''
    return f'Directive: {directive}{state}\n---BOOTSTRAP-BODY---\n{body}'


class ContextChecks(unittest.TestCase):
    def context(self, condition):
        context = Context(condition, {'policy': 'public', 'actions': []}, initial_graph())
        context.observe_initial(View('Hello', 'user', False))
        return context

    def test_same_body_produces_same_action_in_every_condition(self):
        for condition in ('transcript', 'fixed', 'graph'):
            with self.subTest(condition=condition):
                context = self.context(condition)
                submission = context.propose(frame(condition))
                self.assertEqual(submission.action, Action('respond', {'content': 'What is your email?'}))
                context.accept(submission, View('customer@example.invalid', 'user', False))
                self.assertIn('customer@example.invalid', json.dumps(context.messages()))

    def test_only_transcript_automatically_retains_prior_submissions(self):
        for condition in ('transcript', 'fixed', 'graph'):
            context = self.context(condition)
            raw = frame(condition)
            context.accept(context.propose(raw), View('email', 'user', False))
            context.accept(context.propose(frame(condition, 'continue')), None)
            context.accept(context.propose(frame(condition)), View('later observation', 'user', False))
            messages = context.messages()
            self.assertEqual(any(m['role'] == 'assistant' for m in messages), condition == 'transcript')
            self.assertNotIn('role', context.snapshot().get('memory', {}))

    def test_fixed_schema_atomic_replacement_and_null_deletion(self):
        context = self.context('fixed')
        context.accept(context.propose(frame('fixed', 'continue', '{"pending":{"next":"authenticate"}}')), None)
        self.assertEqual(context.memory['pending'], {'next': 'authenticate'})
        before = json.dumps(context.memory, sort_keys=True)
        with self.assertRaises(InvalidAction):
            context.propose(frame('fixed', 'continue', '{"new_schema":{}}'))
        self.assertEqual(json.dumps(context.memory, sort_keys=True), before)
        context.accept(context.propose(frame('fixed', 'continue', '{"pending":null}')), None)
        self.assertNotIn('pending', context.memory)

    def test_graph_results_retain_actual_request_with_observation(self):
        context = self.context('graph')
        context.accept(context.propose(frame('graph')), View('reply', 'user', False))
        graph = load(context.graph)
        self.assertEqual(graph.value(X.Round, X.latestResult), Q.Result)
        self.assertEqual(str(graph.value(Q.Result, X.observation)), 'reply')
        self.assertEqual(json.loads(str(graph.value(Q.Result, X.request)))['name'], 'respond')
        self.assertEqual(list(graph.objects(X.Round, X.action)), [])
        self.assertEqual(graph.value(X.Round, X.directive), X['continue'])

    def test_graph_self_prompt_pending_then_consumed_without_environment_action(self):
        context = self.context('graph')
        text = 'Edit: set\nx:Round x:directive x:reflect ; x:result q:Question .\n---BOOTSTRAP-BODY---\nWhat confirmation is needed?'
        submission = context.propose(text)
        self.assertIsNone(submission.action)
        context.accept(submission, None)
        self.assertEqual(pending_reflection(load(context.graph))['resource'], str(Q.Question))
        self.assertIn('pending_self_prompt', context.messages()[1]['content'])
        self.assertEqual(str(load(context.graph).value(Q.Question, X.prompt)), 'What confirmation is needed?')
        # Rejection does not consume the marker or save proposed graph edits.
        context.reject('bad output', 'Invalid submission')
        self.assertIsNotNone(pending_reflection(load(context.graph)))
        context.accept(context.propose(frame('graph')), View('answer', 'user', False))
        self.assertIsNone(pending_reflection(load(context.graph)))
        self.assertEqual(load(context.graph).value(Q.Question, X.status), Literal('presented'))

    def test_no_shell_mixed_directive_or_extra_body_allowed(self):
        context = self.context('graph')
        for text in (frame('graph').replace('"benchmark"', '"shell"'),
                     frame('graph').replace('x:execute', 'x:execute, x:stop'),
                     frame('graph', 'stop') + 'extra'):
            with self.subTest(text=text), self.assertRaises(InvalidAction):
                context.propose(text)

    def test_bad_entry_does_not_change_saved_graph(self):
        context = self.context('graph')
        before = context.graph
        with self.assertRaises(ValueError):
            context.propose('Edit: set\nq:Process q:entryPoint q:Missing .\n---BOOTSTRAP-BODY---\n')
        self.assertEqual(context.graph, before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
