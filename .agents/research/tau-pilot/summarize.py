"""Summarize a calibration or pilot without reading model/customer content."""
import argparse
from collections import defaultdict
from decimal import Decimal
import json
from math import comb
from pathlib import Path
from statistics import mean

CONDITIONS = ('transcript', 'fixed', 'graph')


def summarize(directory):
    directories = directory if isinstance(directory, list) else [directory]
    manifest = json.loads((directories[0] / 'manifest.json').read_text())
    rows = []
    for path in directories:
        stage_manifest = json.loads((path / 'manifest.json').read_text())
        if rows and Decimal(stage_manifest['prior_estimate_usd']) != Decimal(rows[-1]['cumulative_estimate_usd']):
            raise ValueError('Stage spending provenance does not join')
        rows.extend(json.loads((path / 'results.json').read_text()))
    primary = {}
    for row in rows:
        key = (row['task_id'], row['trial'], row['condition'])
        if key in primary and primary[key]['status'] != 'budget_limit':
            raise ValueError('Duplicate completed task/trial/condition result')
        primary[key] = row
    previous = Decimal(manifest.get('prior_estimate_usd', '0'))
    by_condition = defaultdict(list)
    for row in rows:
        cumulative = Decimal(row['cumulative_estimate_usd'])
        if cumulative < previous:
            raise ValueError('Cumulative estimate decreased between episodes')
        by_condition[row['condition']].append((row, cumulative - previous))
        previous = cumulative
    summaries = {}
    for condition in CONDITIONS:
        values = by_condition[condition]
        cases = [r for r in primary.values() if r['condition'] == condition and r['status'] != 'budget_limit']
        success = sum(bool(r.get('outcome') and r['outcome']['success']) for r in cases)
        counts = {name: sum(r[actor + '_usage']['measured_' + name] for r, _ in values for actor in ('agent', 'customer'))
                  for name in ('input_tokens', 'output_tokens', 'cached_input_tokens')}
        agent = {name: sum(r['agent_usage']['measured_' + name] for r, _ in values)
                 for name in ('input_tokens', 'output_tokens', 'cached_input_tokens')}
        summaries[condition] = {'attempted_episodes': len(values), 'successful_episodes': success, 'scheduled_cases_with_outcome': len(cases),
                                'terminal_episodes': sum(r['status'] == 'terminal' for r, _ in values),
                                'environment_actions': sum((r.get('outcome') or {}).get('environment_actions', 0) for r, _ in values),
                                'agent_api_attempts': sum(r['agent_usage']['attempts'] for r, _ in values),
                                'customer_api_attempts': sum(r['customer_usage']['attempts'] for r, _ in values),
                                'invalid_submissions': sum(r['invalid_submissions'] for r, _ in values),
                                'execution_seconds': round(sum(r['seconds'] for r, _ in values), 3),
                                'estimated_cost_usd': str(sum((cost for _, cost in values), Decimal(0))),
                                'tokens_agent_and_customer': counts, 'tokens_agent_only': agent}
        task_trials = defaultdict(list)
        for row in cases:
            task_trials[row['task_id']].append(row)
        complete = (set(task_trials) == set(manifest['task_ids']) and
                    all({r['trial'] for r in task_trials[t]} == set(range(manifest['trials'])) for t in task_trials))
        # Do not silently compute reliability on only the tasks that happened to finish.
        summaries[condition]['pass_k'] = None if not complete else {
            str(k): mean(comb(sum(bool(r.get('outcome') and r['outcome']['success']) for r in rs), k)
                         / comb(manifest['trials'], k) for rs in task_trials.values())
            for k in range(1, manifest['trials'] + 1)}
    groups = defaultdict(dict)
    for row in primary.values():
        groups[(row['task_id'], row['trial'])][row['condition']] = row
    common = [group for group in groups.values() if set(group) == set(CONDITIONS)]
    successful = [group for group in common if all(r.get('outcome') and r['outcome']['success']
                                                  and r['status'] == 'terminal' for r in group.values())]
    token_comparison = {condition: {
        'episodes': len(successful),
        'mean_agent_input_tokens': None if not successful else mean(
            group[condition]['agent_usage']['measured_input_tokens'] for group in successful),
        'mean_agent_output_tokens': None if not successful else mean(
            group[condition]['agent_usage']['measured_output_tokens'] for group in successful),
        'mean_environment_actions': None if not successful else mean(
            group[condition]['outcome']['environment_actions'] for group in successful),
    } for condition in CONDITIONS}
    planned = len(manifest.get('schedule', manifest.get('conditions_in_order', [])))
    return {'stage': manifest.get('stage', 'calibration'), 'planned_episodes': planned,
            'attempted_episodes': len(rows), 'unstarted_episodes': planned-len(primary),
            'unique_scheduled_cases_attempted': len(primary),
            'budget_interrupted_attempts': sum(r['status'] == 'budget_limit' for r in rows),
            'cumulative_estimate_usd': str(previous), 'conditions': summaries,
            'matched_task_trials_attempted': len(common),
            'all_successful_matched_task_trials': len(successful),
            'success_matched_token_comparison': token_comparison,
            'interpretation': 'Descriptive development results; repeated trials are clustered within tasks. '
                              'No held-out performance claim. Compare token means only on equally covered task/trial groups; '
                              'Success-matched means use final successful case attempts; interrupted attempts remain in overall cost and token totals. These conditional means do not replace all-attempt costs or failure reporting.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--records', type=Path, action='append', required=True, help='Repeat for budget-continuation stages in execution order')
    args = parser.parse_args()
    print(json.dumps(summarize(args.records), indent=2))


if __name__ == '__main__':
    main()
