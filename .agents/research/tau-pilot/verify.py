"""Offline replay of saved benchmark actions through the original environment.

Uses recorded customer observations, never a model. Recomputes action results and
terminal reward; checks provider token totals independently from the saved ledger.
The output is aggregate verification, not customer content or hidden task data.
"""
from __future__ import annotations
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch
from bridge import Action, Episode, source_manifest


def verify(directory: Path):
    from tau_bench.envs.retail.env import MockRetailDomainEnv
    from tau_bench.types import Action as TauAction
    result = json.loads((directory / 'result.json').read_text())
    events = [json.loads(p.read_text()) for p in sorted(directory.glob('accepted-*.json'))]
    actions = [e for e in events if 'action' in e]
    replies = iter(e['observation']['observation'] for e in actions if e['action']['name'] == 'respond')

    class RecordedCustomer:
        def reset(self, instruction):
            return 'Recorded opening; no model call needed for action replay.'

        def step(self, message):
            return next(replies)

        def get_total_cost(self):
            return None

    with patch('tau_bench.envs.base.load_user', return_value=RecordedCustomer()):
        env = MockRetailDomainEnv(task_index=result['task_id'], task_split=result['task_split'])
    episode = Episode(env, TauAction)
    episode.start(result['task_id'])
    for event in actions:
        actual = episode.step(Action(**event['action']))
        if asdict(actual) != event['observation']:
            raise AssertionError('Replayed environment observation differs')
    if result['status'] == 'terminal':
        assert episode.outcome() == result['outcome'], 'Official reward or termination differs on replay'
    usage = {}
    for actor in ('agent', 'customer'):
        responses = [json.loads(p.read_text()) for p in directory.glob(actor + '-*-response.json')]
        counts = {'input_tokens': 0, 'output_tokens': 0, 'cached_input_tokens': 0}
        for response in responses:
            u = response['usage']
            counts['input_tokens'] += u['input_tokens']
            counts['output_tokens'] += u['output_tokens']
            counts['cached_input_tokens'] += u['input_tokens_details']['cached_tokens']
        expected = result[actor + '_usage']
        assert len(responses) == expected['attempts']
        for key, value in counts.items():
            assert expected['measured_' + key] == value, 'Provider token totals differ'
        usage[actor] = counts
    return {'condition': result['condition'], 'replayed_actions': len(actions),
            'observations_match': True, 'terminal_reward_recomputed': result['status'] == 'terminal',
            'success': episode.outcome()['success'], 'tokens': usage}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--records', type=Path, required=True)
    args = parser.parse_args()
    source_manifest(args.source)
    sys.path.insert(0, str(args.source.resolve()))
    os.environ['LITELLM_LOCAL_MODEL_COST_MAP'] = 'True'
    print(json.dumps([verify(p.parent) for p in sorted(args.records.glob('*/result.json'))], indent=2))


if __name__ == '__main__':
    main()
