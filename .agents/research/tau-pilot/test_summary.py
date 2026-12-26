import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from summarize import summarize


def row(task, trial, condition, success, cumulative):
    usage = {'attempts': 1, 'measured_input_tokens': 100, 'measured_output_tokens': 10, 'measured_cached_input_tokens': 40}
    return {'task_id': task, 'trial': trial, 'condition': condition, 'cumulative_estimate_usd': cumulative,
            'status': 'terminal', 'outcome': {'success': success, 'environment_actions': 1},
            'seconds': 1, 'invalid_submissions': 0, 'agent_usage': usage, 'customer_usage': usage}


class SummaryChecks(unittest.TestCase):
    def test_reliability_requires_full_coverage_and_cached_tokens_are_subset(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = {'stage': 'pilot', 'task_ids': [0], 'trials': 2,
                        'schedule': [(0, 0, 'transcript'), (0, 1, 'transcript')], 'prior_estimate_usd': '.2'}
            (root/'manifest.json').write_text(json.dumps(manifest))
            first = row(0, 0, 'transcript', True, '.3')
            (root/'results.json').write_text(json.dumps([first]))
            summary = summarize(root)
            self.assertIsNone(summary['conditions']['transcript']['pass_k'])
            self.assertEqual(summary['unstarted_episodes'], 1)
            second = row(0, 1, 'transcript', False, '.4')
            (root/'results.json').write_text(json.dumps([first, second]))
            summary = summarize(root)['conditions']['transcript']
            self.assertEqual(summary['pass_k'], {'1': .5, '2': 0})
            self.assertEqual(summary['estimated_cost_usd'], '0.2')
            self.assertEqual(summary['tokens_agent_and_customer']['input_tokens'], 400)
            self.assertEqual(summary['tokens_agent_and_customer']['cached_input_tokens'], 160)

    def test_token_comparison_uses_common_successful_task_trials(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root/'manifest.json').write_text(json.dumps({'task_ids': [0, 1], 'trials': 1, 'schedule': list(range(6))}))
            rows = [row(0, 0, c, True, str((i+1)/10)) for i, c in enumerate(('transcript','fixed','graph'))]
            rows.append(row(1, 0, 'transcript', True, '.4'))
            (root/'results.json').write_text(json.dumps(rows))
            summary = summarize(root)
            self.assertEqual(summary['matched_task_trials_attempted'], 1)
            self.assertEqual(summary['all_successful_matched_task_trials'], 1)
            self.assertTrue(all(x['episodes'] == 1 for x in summary['success_matched_token_comparison'].values()))
            self.assertEqual(summary['conditions']['transcript']['attempted_episodes'], 2)

    def test_budget_interruption_is_retained_in_costs_but_not_double_scored(self):
        with TemporaryDirectory() as temp:
            first, second = Path(temp)/'first', Path(temp)/'second'
            first.mkdir(); second.mkdir()
            manifest = {'task_ids': [0], 'trials': 1, 'schedule': [0], 'prior_estimate_usd': '0'}
            (first/'manifest.json').write_text(json.dumps(manifest))
            partial = row(0, 0, 'graph', False, '.1'); partial['status'] = 'budget_limit'
            (first/'results.json').write_text(json.dumps([partial]))
            manifest['prior_estimate_usd'] = '.1'
            (second/'manifest.json').write_text(json.dumps(manifest))
            (second/'results.json').write_text(json.dumps([row(0, 0, 'graph', True, '.2')]))
            result = summarize([first, second])
            self.assertEqual(result['attempted_episodes'], 2)
            self.assertEqual(result['unique_scheduled_cases_attempted'], 1)
            self.assertEqual(result['budget_interrupted_attempts'], 1)
            self.assertEqual(result['unstarted_episodes'], 0)
            graph = result['conditions']['graph']
            self.assertEqual(graph['successful_episodes'], 1)
            self.assertEqual(graph['pass_k'], {'1': 1})
            self.assertEqual(graph['estimated_cost_usd'], '0.2')
            self.assertEqual(graph['tokens_agent_and_customer']['input_tokens'], 400)

    def test_duplicate_results_are_not_counted_twice(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root/'manifest.json').write_text(json.dumps({'task_ids': [0], 'trials': 1, 'schedule': [0]}))
            value = row(0, 0, 'graph', True, '.1')
            (root/'results.json').write_text(json.dumps([value, value]))
            with self.assertRaises(ValueError):
                summarize(root)


if __name__ == '__main__':
    unittest.main()
