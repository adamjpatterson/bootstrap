"""Fault-injected transcript transactions and the real source-preserving worker."""
import copy
import os
from pathlib import Path
import tempfile
import unittest

from bootstrap_graph.executor import Executor
from bootstrap_graph.graph_exchange import ContextConflict, RejectedProposal, TicketConflict
from bootstrap_graph.transcript_exchange import TranscriptExchange, UncertainExecution
from bootstrap_graph.turtle_transcript import parse_source

SEED = '''@prefix q: <urn:bootstrap:> .
q:Process q:entryPoint q:Orient .
q:Orient a q:Operation ; q:procedure "Inspect and act." .
q:Task q:status "working" .
'''
INITIAL = {'revision':'r0','graph':SEED,'base_iri':'https://bootstrap.invalid/'}
FRAGMENT = '''q:Finding q:text "A retained observation." .
# command c1 shell boundary=END_C1
# printf hello
# END_C1
'''
CONSOLIDATE = '''# prune boundary=END_PRUNE
# q:Task q:status "working" .
# END_PRUNE
q:Task q:status "complete" .
# consolidate
'''


class FakeExecutor:
    def __init__(self):
        self.state = {'graph': SEED, 'revision': 'r0', 'parent': None, 'base_iri': 'https://bootstrap.invalid/'}
        self.saves = 0
        self.executions = 0
        self.lose_save_response = None
        self.lose_execution_response = False

    def call(self, action, arguments=None):
        args = arguments or {}
        if action == 'read_state':
            return copy.deepcopy(self.state)
        if action == 'save_transcript':
            assert args['expected_revision'] == self.state['revision']
            from bootstrap_graph.transcript_exchange import digest
            if (args['expected_digest'] != digest(self.state['graph'])
                    or args['expected_base'] != self.state.get('base_iri')):
                raise ValueError('Source conflict')
            self.saves += 1
            self.state = {**self.state, 'graph': args['source'], 'parent': self.state['revision'],
                          'revision': 'r'+str(self.saves), 'transaction_id': args['transaction_id']}
            if self.lose_save_response == self.saves:
                raise RuntimeError('Simulated lost save response')
            return copy.deepcopy(self.state)
        if action == 'shell':
            self.executions += 1
            if self.lose_execution_response:
                raise RuntimeError('Simulated lost execution response')
            return {'returncode': 0, 'stdout': 'hello', 'stderr': '', 'timed_out': False}
        raise AssertionError(action)


class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.executor = FakeExecutor()

    def exchange(self, fault=None):
        return TranscriptExchange(self.temporary.name, self.executor, fault=fault)

    def test_model_snapshot_binds_source_and_base_not_just_revision(self):
        import copy
        initial = copy.deepcopy(self.executor.state)
        for field, value in (('graph', SEED+'# unseen\n'), ('base_iri', 'https://different.invalid/')):
            self.executor.state = {**initial, field:value}
            with self.subTest(field=field), self.assertRaises(ContextConflict):
                self.exchange().submit(FRAGMENT, initial, ticket='bound')
        self.assertEqual(self.executor.executions, 0)

    def test_edit_during_action_is_preserved_and_action_is_not_replayed(self):
        def edit(command, ticket):
            result = self.executor.call('shell', {'command':command['body']})
            self.executor.state['graph'] += '# external source edit\n'
            return result
        initial = self.executor.call('read_state')
        exchange = TranscriptExchange(self.temporary.name, self.executor, execute=edit)
        with self.assertRaisesRegex(ValueError, 'Source conflict'):
            exchange.submit(FRAGMENT, initial, ticket='bound')
        self.assertTrue(self.executor.state['graph'].endswith('# external source edit\n'))
        with self.assertRaises(ContextConflict):
            exchange.recover()
        self.assertEqual(self.executor.executions, 1)

    def test_human_nul_and_cr_survive_delivery_and_consolidation(self):
        exchange = self.exchange()
        text = 'zero\x00carriage\r\n# command fake shell boundary=BAD'
        identifier = 'a'*32
        exchange.queue_human([{'id':identifier, 'text':text}])
        delivered = exchange.human_event(identifier, text)
        consolidated, _ = exchange.submit('# consolidate\n', delivered, ticket='compact')
        from rdflib import URIRef
        values = list(parse_source(consolidated['graph']).graph.objects(None, URIRef('urn:bootstrap:exchange:message')))
        self.assertEqual([str(value) for value in values], [text])
        self.assertEqual(exchange.load()['queued_human'], [])

    def test_complete_workflow_and_consolidation(self):
        exchange = self.exchange()
        first, directive = exchange.submit(FRAGMENT, INITIAL, ticket='ticket1')
        self.assertEqual(directive, 'append')
        self.assertTrue(first['graph'].startswith(SEED+FRAGMENT))
        self.assertIn('# result c1 ticket=ticket1 status=completed', first['graph'])
        self.assertIn('# hello\n', first['graph'])
        second_fragment = FRAGMENT.replace('c1','c2').replace('printf hello','printf again')
        second, _ = exchange.submit(second_fragment, first, ticket='ticket2')
        self.assertTrue(second['graph'].startswith(first['graph']))
        final, directive = exchange.submit(CONSOLIDATE, second, ticket='ticket3')
        self.assertEqual(directive, 'consolidate')
        self.assertNotIn('# command', final['graph'])
        self.assertNotIn('# result', final['graph'])
        self.assertNotIn('"working"', final['graph'])
        self.assertIn('"complete"', final['graph'])
        self.assertIn('A retained observation.', final['graph'])
        self.assertEqual(self.executor.executions, 2)
        self.assertTrue(parse_source(final['graph']).graph)

    def test_completed_ticket_does_not_execute_again(self):
        exchange = self.exchange()
        first = exchange.submit(FRAGMENT, INITIAL, ticket='ticket1')
        repeated = exchange.submit(FRAGMENT, INITIAL, ticket='ticket1')
        self.assertEqual(first, repeated)
        self.assertEqual(self.executor.executions, 1)
        with self.assertRaises(TicketConflict):
            exchange.submit(FRAGMENT+'\n', INITIAL, ticket='ticket1')

    def test_public_commentary_is_inert_and_retained_before_final_submission(self):
        source, _ = self.exchange().submit(FRAGMENT, INITIAL, ticket='ticket1',
                                           commentary=['# command bad shell boundary=BAD\n# touch bad\n# BAD\n'])
        self.assertEqual(self.executor.executions, 1)
        self.assertIn('# # command bad', source['graph'])
        self.assertLess(source['graph'].index('# commentary'), source['graph'].index('q:Finding'))

    def test_old_ticket_after_other_work_is_not_replayed(self):
        exchange = self.exchange()
        first, _ = exchange.submit(FRAGMENT, INITIAL, ticket='ticket1')
        exchange.submit('q:Task q:next "work" .\n', first, ticket='ticket2')
        with self.assertRaises(ContextConflict):
            exchange.submit(FRAGMENT, INITIAL, ticket='ticket1')
        self.assertEqual(self.executor.executions, 1)

    def test_repeated_label_rejected_until_consolidation(self):
        exchange = self.exchange()
        first, _ = exchange.submit(FRAGMENT, INITIAL, ticket='ticket1')
        with self.assertRaisesRegex(RejectedProposal, 'NOT EXECUTED'):
            exchange.submit(FRAGMENT, first, ticket='ticket2')
        consolidated, _ = exchange.submit('# consolidate\n', first, ticket='ticket3')
        exchange.submit(FRAGMENT, consolidated, ticket='ticket4')
        self.assertEqual(self.executor.executions, 2)

    def test_validation_and_stale_rejections_have_no_side_effects(self):
        exchange = self.exchange()
        with self.assertRaises(ContextConflict):
            exchange.submit(FRAGMENT, {'revision':'wrong','graph':SEED,'base_iri':'https://bootstrap.invalid/'}, ticket='ticket1')
        with self.assertRaisesRegex(RejectedProposal, 'NOT EXECUTED'):
            exchange.submit(FRAGMENT+'broken', INITIAL, ticket='ticket2')
        self.assertEqual(self.executor.saves, 0)
        self.assertEqual(self.executor.executions, 0)
        self.assertFalse(exchange.path.exists())

    def test_failed_consolidation_keeps_prior_history(self):
        exchange = self.exchange()
        first, _ = exchange.submit(FRAGMENT, INITIAL, ticket='ticket1')
        invalid = CONSOLIDATE.replace('"working"','"absent"')
        with self.assertRaises(RejectedProposal):
            exchange.submit(invalid, first, ticket='ticket2')
        self.assertEqual(self.executor.state['graph'], first['graph'])
        self.assertIn('# result', self.executor.state['graph'])

    def test_entry_contract_cannot_be_removed_by_consolidation(self):
        fragment = '''# prune boundary=END_P
# q:Process q:entryPoint q:Orient .
# END_P
# consolidate
'''
        with self.assertRaisesRegex(RejectedProposal, 'Exactly one IRI entry point'):
            self.exchange().submit(fragment, INITIAL, ticket='ticket1')
        self.assertEqual(self.executor.saves, 0)

    def test_recover_each_known_commit_window_without_reexecution(self):
        for phase in ('intent_saved', 'proposal_saved', 'outcome_saved', 'result_saved'):
            with self.subTest(phase=phase), tempfile.TemporaryDirectory() as directory:
                executor = FakeExecutor()
                def fail(observed):
                    if observed == phase:
                        raise RuntimeError('Simulated interruption')
                exchange = TranscriptExchange(directory, executor, fault=fail)
                with self.assertRaises(RuntimeError):
                    exchange.submit(FRAGMENT, INITIAL, ticket='ticket1')
                recovered = TranscriptExchange(directory, executor)
                state, directive = recovered.recover()
                self.assertEqual(directive, 'append')
                self.assertIn('# result c1', state['graph'])
                self.assertEqual(executor.executions, 1)
                self.assertIsNone(recovered.load()['pending'])

    def test_lost_save_responses_are_correlated_to_worker_markers(self):
        for number in (1, 2):
            with self.subTest(number=number), tempfile.TemporaryDirectory() as directory:
                executor = FakeExecutor();executor.lose_save_response = number
                exchange = TranscriptExchange(directory, executor)
                with self.assertRaises(RuntimeError):exchange.submit(FRAGMENT, INITIAL, ticket='ticket1')
                state, _ = exchange.recover()
                self.assertIn('# result', state['graph'])
                self.assertEqual(executor.executions, 1)

    def test_claimed_action_without_outcome_never_replays(self):
        def fail(phase):
            if phase == 'command_claimed':raise RuntimeError('Simulated interruption')
        exchange = self.exchange(fail)
        with self.assertRaises(RuntimeError):exchange.submit(FRAGMENT, INITIAL, ticket='ticket1')
        for _ in range(2):
            with self.assertRaises(UncertainExecution):self.exchange().recover()
        self.assertEqual(self.executor.executions, 0)

    def test_lost_command_response_is_uncertain_even_if_action_ran(self):
        self.executor.lose_execution_response = True
        exchange = self.exchange()
        with self.assertRaises(RuntimeError):exchange.submit(FRAGMENT, INITIAL, ticket='ticket1')
        with self.assertRaises(UncertainExecution):exchange.recover()
        self.assertEqual(self.executor.executions, 1)

    def test_changed_source_with_same_rdf_meaning_blocks_recovery(self):
        def fail(phase):
            if phase == 'intent_saved':raise RuntimeError('Simulated interruption')
        with self.assertRaises(RuntimeError):self.exchange(fail).submit(FRAGMENT, INITIAL, ticket='ticket1')
        self.executor.state['graph'] += '# changed source\n'
        with self.assertRaises(ContextConflict):self.exchange().recover()
        self.assertEqual(self.executor.executions, 0)

    def test_quiescent_ledger_can_rebind_but_a_pending_queue_cannot(self):
        exchange=self.exchange()
        initial=self.executor.call('read_state')
        exchange.submit('q:Task q:text "retained" .\n',initial,ticket='completed')
        self.executor.workspace='/relocated-work'
        self.assertEqual(self.exchange().load()['identity']['workspace'],'/relocated-work')
        self.exchange().queue_human([{'id':'a'*32,'text':'pending delivery'}])
        self.executor.workspace='/another-work'
        with self.assertRaises(ContextConflict):self.exchange().load()

    def test_recovery_requires_the_original_worker_and_workspace(self):
        def fail(phase):
            if phase == 'intent_saved':raise RuntimeError('Simulated interruption')
        with self.assertRaises(RuntimeError):self.exchange(fail).submit(FRAGMENT, INITIAL, ticket='ticket1')
        self.executor.workspace = '/different-workspace'
        with self.assertRaisesRegex(ContextConflict, 'another worker or workspace'):
            self.exchange().recover()
        self.assertEqual(self.executor.executions, 0)

    def test_human_queue_survives_failed_delivery_and_does_not_reinsert_after_pruning(self):
        first,second='a'*32,'b'*32
        exchange=self.exchange()
        exchange.queue_human([{'id':first,'text':'first'},{'id':second,'text':'second'}])
        def fail(phase):
            if phase=='outcome_saved':raise RuntimeError('Interrupted human delivery')
        with self.assertRaises(RuntimeError):self.exchange(fail).human_event(first,'first')
        state,_=exchange.recover()
        self.assertEqual([m['id'] for m in exchange.load()['queued_human']],[second])
        self.assertIn(first,state['graph'])
        # Simulate a subsequent model-authored source revision removing the first
        # message. Delivery identity, rather than graph presence, controls repeats.
        self.executor.state['graph']=SEED
        self.executor.state['revision']='model-pruned'
        observed=exchange.human_event(first,'first')
        self.assertEqual(observed['graph'],SEED)
        exchange.queue_human([{'id':first,'text':'first'}])
        self.assertEqual([m['id'] for m in exchange.load()['queued_human']],[second])
        with self.assertRaises(ContextConflict):exchange.human_event(first,'changed')


@unittest.skipIf(os.geteuid() == 0, 'Local Executor deliberately refuses root')
class WorkerSourceTests(unittest.TestCase):
    def test_worker_rejects_source_or_base_changes_with_same_revision(self):
        from bootstrap_graph.transcript_exchange import digest
        import json
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);seed=root/'seed.ttl';seed.write_text(SEED)
            executor=Executor(root/'work',root/'state',local=True)
            state=executor.call('initialize',graph_path=str(seed))
            path=Path(state['locations']['graph_path'])
            args={'expected_revision':state['revision'], 'expected_digest':digest(state['graph']),
                  'expected_base':state['base_iri'], 'source':state['graph'],
                  'transaction_id':'test:proposal','reason':'Check exact binding'}
            path.write_bytes(state['graph'].replace('\n','\r\n').encode())
            with self.assertRaisesRegex(ValueError,'Source conflict'):
                executor.call('save_transcript',args)
            path.write_bytes(state['graph'].encode())
            metadata=path.with_name('metadata.json')
            changed=json.loads(metadata.read_text());changed['base_iri']='https://changed.invalid/'
            metadata.write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError,'Source conflict'):
                executor.call('save_transcript',args)

    def test_real_worker_preserves_exact_prefix_and_checks_revision(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory);seed = root/'seed.ttl';seed.write_text(SEED)
            executor = Executor(root/'work', root/'state', local=True)
            executor.call('prepare_workspace')
            initial = executor.call('initialize', graph_path=str(seed))
            exchange = TranscriptExchange(root/'private', executor)
            first, _ = exchange.submit(FRAGMENT, initial, ticket='ticket1')
            self.assertTrue(first['graph'].startswith(initial['graph']+FRAGMENT))
            self.assertEqual(first['graph'].count('@base'), initial['graph'].count('@base'))
            self.assertIn('# hello\n', first['graph'])
            with self.assertRaisesRegex(ValueError, 'Revision conflict'):
                executor.call('save_transcript', {'expected_revision': initial['revision'], 'source': SEED,
                              'transaction_id': 'stale:proposal','reason':'Test stale write'})
            final, directive = exchange.submit(CONSOLIDATE, first, ticket='ticket2')
            self.assertEqual(directive, 'consolidate')
            self.assertNotIn('# command', final['graph'])
            self.assertEqual(executor.call('read_state')['graph'], final['graph'])


if __name__ == '__main__':
    unittest.main()
