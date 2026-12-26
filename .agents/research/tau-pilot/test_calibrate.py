"""End-to-end controller tests with real scorer and scripted provider responses."""
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from bridge import UsageLedger
from calibrate import API, Budget, BudgetStop, run_episode, schedule, remaining_schedule
from tau_bench.envs.base import Env
from tau_bench.types import Task


class ScriptedResponses:
    def __init__(self, incomplete=False):
        self.requests = []
        self.incomplete = incomplete

    def create(self, **request):
        self.requests.append(request)
        if not request['instructions']:
            text = '###STOP###' if len([r for r in self.requests if not r['instructions']]) >= 3 else 'Please help.'
        else:
            body = '{"name":"respond","arguments":{"content":"Your receipt."}}'
            instructions = request['instructions']
            if 'complete editable Process graph' in instructions:
                text = 'Edit: set\nx:Round x:directive x:execute ; x:action "benchmark" ; x:result q:Receipt .\n---BOOTSTRAP-BODY---\n' + body
            elif 'fixed top-level fields' in instructions:
                text = 'Directive: execute\nState:\n{}\n---BOOTSTRAP-BODY---\n' + body
            else:
                text = 'Directive: execute\n---BOOTSTRAP-BODY---\n' + body
        response = {'status': 'incomplete' if self.incomplete else 'completed',
                    'usage': {'input_tokens': 100, 'output_tokens': 20,
                              'input_tokens_details': {'cached_tokens': 0}},
                    'output': [{'type': 'message', 'role': 'assistant',
                                'content': [{'type': 'output_text', 'text': text}]}]}
        return SimpleNamespace(model_dump=lambda **kwargs: response)


def fixture_env(**kwargs):
    # Uses the real, controller-installed customer factory, including constructor
    # and reset calls. No reference actions and a required communication output.
    task = Task(user_id='private', instruction='HIDDEN_TASK', actions=[], outputs=['receipt'])
    return Env(data_load_func=lambda: {'unchanged': 1}, tools=[], tasks=[task], wiki='PUBLIC_POLICY',
               rules=[], user_strategy='llm', user_model='scripted', task_index=0)


class CalibrationChecks(unittest.TestCase):
    def test_budget_extension_never_repeats_completed_or_failed_model_trials(self):
        rows = [{'task_id': 0, 'trial': 0, 'condition': 'transcript', 'status': 'terminal'},
                {'task_id': 0, 'trial': 0, 'condition': 'fixed', 'status': 'early_stop'},
                {'task_id': 0, 'trial': 0, 'condition': 'graph', 'status': 'budget_limit'}]
        remaining = remaining_schedule(rows)
        self.assertNotIn((0, 0, 'transcript'), remaining)
        self.assertNotIn((0, 0, 'fixed'), remaining)
        self.assertIn((0, 0, 'graph'), remaining)
        self.assertEqual(len(remaining), 43)
        rows[-1]['status'] = 'environment_error'
        with self.assertRaises(ValueError):
            remaining_schedule(rows)

    def test_pilot_schedule_balances_positions_and_preserves_task_trials(self):
        plan = schedule('pilot')
        self.assertEqual(len(plan), 45)
        self.assertEqual(len(set(plan)), 45)
        for task in range(5):
            rows = [(trial, condition) for t, trial, condition in plan if t == task]
            for position in range(3):
                self.assertEqual({rows[3*trial+position][1] for trial in range(3)}, {'transcript', 'fixed', 'graph'})

    def test_all_three_arms_complete_identical_scripted_episode(self):
        with TemporaryDirectory() as temp:
            for condition in ('transcript', 'fixed', 'graph'):
                provider = ScriptedResponses()
                client = SimpleNamespace(responses=provider)
                budget = Budget()
                with patch('tau_bench.envs.retail.env.MockRetailDomainEnv', fixture_env):
                    result = run_episode(condition, None, Path(temp) / condition, budget, client)
                self.assertEqual(result['status'], 'terminal', result)
                self.assertTrue(result['outcome']['success'])
                self.assertEqual(result['outcome']['environment_actions'], 1)
                self.assertEqual(result['agent_usage']['attempts'], 1)
                self.assertEqual(result['customer_usage']['attempts'], 3)
                self.assertEqual(result['customer_usage']['measured_input_tokens'], 300)
                for request in provider.requests:
                    if request['instructions']:
                        self.assertNotIn('HIDDEN_TASK', json.dumps(request))
                        self.assertNotIn('outputs', json.dumps(request))
                self.assertEqual(len(provider.requests), 4)

    def test_budget_blocks_before_provider_call_and_keeps_unknown_usage_reserved(self):
        provider = ScriptedResponses()
        with TemporaryDirectory() as temp:
            api = API(SimpleNamespace(responses=provider), Path(temp), Budget('0'), UsageLedger())
            with self.assertRaises(BudgetStop):
                api.request('agent', [{'role': 'user', 'content': 'hi'}])
            self.assertEqual(provider.requests, [])
            self.assertEqual(api.ledger.attempts, [])
        budget = Budget()
        reservation = budget.reserve({'input': 'hello'})
        budget.settle(reservation, None)
        self.assertEqual(budget.estimate, reservation)

    def test_incomplete_response_preserves_usage_and_ends_calibration(self):
        with TemporaryDirectory() as temp:
            with patch('tau_bench.envs.retail.env.MockRetailDomainEnv', fixture_env):
                result = run_episode('graph', None, Path(temp) / 'graph', Budget(),
                                     SimpleNamespace(responses=ScriptedResponses(incomplete=True)))
            self.assertEqual(result['status'], 'controller_or_provider_error')
            self.assertEqual(result['customer_usage']['attempts'], 1)
            self.assertEqual(result['customer_usage']['measured_input_tokens'], 100)
            self.assertIsNone(result['outcome'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
