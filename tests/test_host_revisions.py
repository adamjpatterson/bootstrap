"""Host-supplied revisions must preserve the model-visible snapshot boundary."""
import copy
import json
import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from bootstrap_graph.executor import Executor
from bootstrap_graph.retries import RetryPolicy
from bootstrap_graph.runtime import Journal, Limits, Runtime
from bootstrap_graph.worker import parse_graph
from rdflib import URIRef, Literal
from bootstrap_graph.tools import TOOLS
from test_runtime import RequestModel, finish, response, tool

TEMPLATES = Path(__file__).resolve().parents[1]/'src/bootstrap_graph/templates'


def edit(label, identifier='edit'):
    return tool('update_state', {
        'add_turtle': f'<urn:{label}> <urn:value> "retained" .',
        'remove_turtle': None, 'graph_turtle': None, 'reason': label,
    }, identifier)


@unittest.skipIf(os.geteuid() == 0, 'Local mode deliberately refuses root')
class HostRevisionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.executor = Executor(self.root, self.root/'state', local=True)
        self.initial = self.executor.call('initialize', graph_path=str(TEMPLATES/'graph.ttl'))

    def play(self, outputs, before=None, limits=None, resume=None, log='logs', retry_policy=None):
        class Model(RequestModel):
            def __init__(model):
                model.outputs = iter(outputs)
                model.requests = []

            def respond(model, instructions, messages, tools, max_output_tokens):
                model.requests.append(copy.deepcopy(messages))
                if before:
                    before(len(model.requests))
                item = next(model.outputs)
                if isinstance(item, Exception):
                    raise item
                return item

        model = Model()
        journal = Journal(self.root/log)
        runtime = Runtime(model, self.executor, 'fixed', journal,
                          limits or Limits(max_cycles=1, min_call_interval=0), emit=lambda _: None,
                          retry_policy=retry_policy)
        result = runtime.run(resume=resume)
        events = [json.loads(line) for line in journal.path.read_text().splitlines()]
        return result, model, journal, events

    def external_change(self):
        return self.executor.call('update_state', {
            'expected_revision': self.initial['revision'],
            'add_turtle': '<urn:external> <urn:value> "external" .', 'reason': 'external writer',
        })

    def test_save_needs_no_model_revision_and_journals_bound_value(self):
        result, _, _, events = self.play([response(edit('first')), response(finish(False))])
        saved = self.executor.call('read_state')
        self.assertEqual(result['reason'], 'model_requested_stop')
        self.assertEqual(saved['parent'], self.initial['revision'])
        requested = next(e for e in events if e['event'] == 'tool_requested' and e['tool']['name'] == 'update_state')
        self.assertEqual(requested['expected_revision'], self.initial['revision'])
        self.assertNotIn('expected_revision', json.loads(requested['tool']['arguments']))
        schema = next(t['parameters'] for t in TOOLS if t['name'] == 'update_state')
        self.assertNotIn('expected_revision', schema['properties'])
        self.assertNotIn('expected_revision', schema['required'])

    def test_external_write_is_not_silently_rebased(self):
        external = {}
        def before(index):
            if index == 1:
                external.update(self.external_change())
        _, _, _, events = self.play([response(edit('stale')), response(finish(False))], before)
        self.assertEqual(self.executor.call('read_state')['revision'], external['revision'])
        rejected = [e for e in events if e['event'] == 'tool_result' and not e['result']['ok']]
        self.assertEqual(len(rejected), 1)
        self.assertIn('Revision conflict', rejected[0]['result']['error'])

    def test_failed_writes_do_not_refresh_but_explicit_read_allows_retry(self):
        external = {}
        def before(index):
            if index == 1:
                external.update(self.external_change())
        outputs = [response(edit('stale1', 'one')), response(edit('stale2', 'two')),
                   response(tool('read_state', {}, 'refresh')), response(edit('fresh', 'three')),
                   response(finish(False))]
        _, _, _, events = self.play(outputs, before)
        saved = self.executor.call('read_state')
        self.assertEqual(saved['parent'], external['revision'])
        self.assertIn((URIRef('urn:fresh'), URIRef('urn:value'), Literal('retained')), parse_graph(saved['graph']))
        self.assertFalse(any(str(subject).startswith('urn:stale') for subject in parse_graph(saved['graph']).subjects()))
        self.assertEqual(sum(e['event'] == 'tool_result' and not e['result']['ok'] for e in events), 2)

    def test_two_edits_from_one_response_use_the_same_snapshot(self):
        _, _, _, events = self.play([
            response(edit('first', 'one'), edit('unseen', 'two')),
            response(edit('next_response', 'three')), response(finish(False)),
        ])
        saved = self.executor.call('read_state')
        self.assertIn((URIRef('urn:first'), URIRef('urn:value'), Literal('retained')), parse_graph(saved['graph']))
        self.assertIn((URIRef('urn:next_response'), URIRef('urn:value'), Literal('retained')), parse_graph(saved['graph']))
        self.assertFalse(any(parse_graph(saved['graph']).triples((URIRef('urn:unseen'), None, None))))
        writes = [e for e in events if e['event'] == 'tool_requested' and e['tool']['name'] == 'update_state']
        self.assertEqual(writes[0]['expected_revision'], writes[1]['expected_revision'])
        self.assertNotEqual(writes[1]['expected_revision'], writes[2]['expected_revision'])

    def test_read_and_edit_in_same_response_do_not_authorize_unseen_state(self):
        external = {}
        def before(index):
            if index == 1:
                external.update(self.external_change())
        _, _, _, events = self.play([
            response(tool('read_state', {}, 'read'), edit('unseen', 'one')),
            response(edit('reviewed', 'two')), response(finish(False)),
        ], before)
        saved = self.executor.call('read_state')
        self.assertEqual(saved['parent'], external['revision'])
        self.assertIn((URIRef('urn:reviewed'), URIRef('urn:value'), Literal('retained')), parse_graph(saved['graph']))
        self.assertFalse(any(parse_graph(saved['graph']).triples((URIRef('urn:unseen'), None, None))))
        self.assertEqual(sum(e['event'] == 'tool_result' and not e['result']['ok'] for e in events), 1)

    def test_paused_save_resumes_with_matching_snapshot_without_copying_id(self):
        result, _, journal, _ = self.play([response(edit('before_pause'))],
            limits=Limits(max_cycles=1, max_calls_per_cycle=1, min_call_interval=0))
        self.assertEqual(result['reason'], 'cycle_call_limit')
        saved = self.executor.call('read_state')
        resume = json.loads((journal.directory/'checkpoint.json').read_text())
        resume.update(saved_state=saved, source=str(journal.directory))
        result, _, _, _ = self.play([response(edit('after_resume')), response(finish(False))],
                                    resume=resume, log='resumed')
        final = self.executor.call('read_state')
        self.assertEqual(result['reason'], 'model_requested_stop')
        self.assertEqual(final['parent'], saved['revision'])
        self.assertIn((URIRef('urn:before_pause'), URIRef('urn:value'), Literal('retained')), parse_graph(final['graph']))
        self.assertIn((URIRef('urn:after_resume'), URIRef('urn:value'), Literal('retained')), parse_graph(final['graph']))

    def test_explicit_old_argument_cannot_override_host_binding(self):
        item = edit('wrong')
        args = json.loads(item['arguments'])
        args['expected_revision'] = 'not-the-snapshot'
        item['arguments'] = json.dumps(args)
        _, _, _, events = self.play([response(item), response(edit('valid')), response(finish(False))])
        saved = self.executor.call('read_state')
        self.assertEqual(saved['parent'], self.initial['revision'])
        self.assertIn((URIRef('urn:valid'), URIRef('urn:value'), Literal('retained')), parse_graph(saved['graph']))
        self.assertFalse(any(parse_graph(saved['graph']).triples((URIRef('urn:wrong'), None, None))))
        self.assertEqual(sum(e['event'] == 'tool_result' and not e['result']['ok'] for e in events), 1)

    def test_fresh_cycle_binds_its_own_initial_snapshot(self):
        result, _, _, _ = self.play([
            response(edit('cycle_one')), response(finish(True)),
            response(edit('cycle_two')), response(finish(False)),
        ], limits=Limits(max_cycles=2, min_call_interval=0))
        final = self.executor.call('read_state')
        self.assertEqual(result['cycles'], 2)
        self.assertNotEqual(final['parent'], self.initial['revision'])
        for label in ['cycle_one', 'cycle_two']:
            self.assertIn((URIRef('urn:' + label), URIRef('urn:value'), Literal('retained')),
                          parse_graph(final['graph']))

    def test_transport_retry_does_not_refresh_the_snapshot(self):
        import httpx
        from openai import APIConnectionError
        external = {}
        def before(index):
            if index == 1:
                external.update(self.external_change())
        error = APIConnectionError(request=httpx.Request('POST', 'https://example.invalid'))
        result, model, _, events = self.play([
            error, response(edit('stale')), response(tool('read_state', {}, 'refresh')),
            response(edit('reviewed')), response(finish(False)),
        ], before, retry_policy=RetryPolicy(api_retries=1, retry_initial_delay=0.001,
                                         retry_max_delay=0.001))
        self.assertEqual(result['reason'], 'model_requested_stop')
        self.assertEqual(model.requests[0], model.requests[1])
        final = self.executor.call('read_state')
        self.assertEqual(final['parent'], external['revision'])
        self.assertFalse(any(parse_graph(final['graph']).triples((URIRef('urn:stale'), None, None))))
        self.assertEqual(sum(e['event'] == 'tool_result' and not e['result']['ok'] for e in events), 1)

    def test_uncertain_commit_does_not_authorize_an_unseen_followup(self):
        original_call = self.executor.call
        committed = {}
        def lose_first_result(action, args=None, **kwargs):
            if action == 'update_state' and not committed:
                committed.update(original_call(action, args, **kwargs))
                raise RuntimeError('Worker result unavailable after commit')
            return original_call(action, args, **kwargs)
        with patch.object(self.executor, 'call', side_effect=lose_first_result):
            _, _, _, events = self.play([
                response(edit('uncertain')), response(edit('unseen')),
                response(tool('read_state', {}, 'refresh')), response(edit('reviewed')),
                response(finish(False)),
            ])
        final = self.executor.call('read_state')
        self.assertEqual(final['parent'], committed['revision'])
        self.assertFalse(any(parse_graph(final['graph']).triples((URIRef('urn:unseen'), None, None))))
        self.assertEqual(sum(e['event'] == 'tool_result' and not e['result']['ok'] for e in events), 2)

    def test_native_property_set_requires_neither_revision_nor_old_literal(self):
        item = tool('update_state', {
            'set_turtle': '@prefix q: <urn:bootstrap:> . @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> . q:Continuation rdfs:comment "New findings" .',
            'add_turtle': None, 'remove_turtle': None, 'graph_turtle': None,
            'reason': 'Replace the summary',
        })
        result, _, _, _ = self.play([response(item), response(finish(False))])
        self.assertEqual(result['reason'], 'model_requested_stop')
        from rdflib import RDFS
        graph = parse_graph(self.executor.call('read_state')['graph'])
        self.assertEqual(set(graph.objects(URIRef('urn:bootstrap:Continuation'), RDFS.comment)),
                         {Literal('New findings')})
