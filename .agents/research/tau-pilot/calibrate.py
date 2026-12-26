"""Bounded live calibration and development pilot over three continuation conditions.

Run only in an isolated VPN-connected container. API credentials stay in the
controller process. Models receive no execution tools other than the listed
benchmark actions. Raw records are private and must be outside this repository.
"""
from __future__ import annotations
import argparse
from dataclasses import asdict
from datetime import datetime, timezone
from decimal import Decimal
import importlib.metadata
import json
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

from bridge import Episode, EnvironmentFailure, InvalidAction, UsageLedger, source_manifest
from contexts import Context, initial_graph

MODEL = 'gpt-6.2-sol'
MAX_OUTPUT = 4096
MAX_INPUT_BYTES = 100000
# Conservative Standard short-context estimate: charge every input token at the
# higher 30-minute cache-write rate and take no cache-read discount. This is not
# a provider invoice. The byte-based preflight reserves output allowance too.
INPUT_RATE = Decimal('2.50')
OUTPUT_RATE = Decimal('10')
PRICING_SOURCE = 'https://developers.openai.com/api/docs/models/gpt-6.2-sol'


class BudgetStop(RuntimeError):
    pass


class Budget:
    def __init__(self, ceiling=Decimal('2')):
        self.ceiling = Decimal(ceiling)
        self.estimate = Decimal(0)

    def reserve(self, request):
        size = len(json.dumps(request, ensure_ascii=False).encode('utf-8'))
        if size > MAX_INPUT_BYTES:
            raise BudgetStop('input_limit')
        # One byte is a conservative text-token bound, with framing headroom.
        amount = (Decimal(size + 1024) * INPUT_RATE + Decimal(MAX_OUTPUT) * OUTPUT_RATE) / 1000000
        if self.estimate + amount > self.ceiling:
            raise BudgetStop('budget_limit')
        self.estimate += amount
        return amount

    def settle(self, reserved, usage):
        if usage is None:
            return  # Unknown billable usage keeps the full reservation.
        amount = (Decimal(usage['input_tokens']) * INPUT_RATE + Decimal(usage['output_tokens']) * OUTPUT_RATE) / 1000000
        self.estimate += amount - reserved


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


class API:
    def __init__(self, client, directory, budget, ledger):
        self.client, self.directory, self.budget, self.ledger = client, directory, budget, ledger
        self.counts = {'agent': 0, 'customer': 0}
        self.blocked = None
        self.episode_started = time.monotonic()

    def request(self, actor, messages, instructions=''):
        if time.monotonic() - self.episode_started > 1200:
            self.blocked = 'time_limit'
            raise BudgetStop(self.blocked)
        if self.counts[actor] >= 60:
            self.blocked = actor + '_call_limit'
            raise BudgetStop(self.blocked)
        request = {'model': MODEL, 'input': messages, 'instructions': instructions,
                   'reasoning': {'effort': 'medium'}, 'max_output_tokens': MAX_OUTPUT,
                   'store': False, 'service_tier': 'default'}
        try:
            reserved = self.budget.reserve(request)
        except BudgetStop as error:
            self.blocked = str(error)
            raise
        self.counts[actor] += 1
        identity = f'{actor}-{self.counts[actor]:03d}'
        row = self.ledger.begin(actor, identity)
        save(self.directory / (identity + '-request.json'), request)
        started = time.monotonic()
        try:
            response = self.client.responses.create(**request).model_dump(mode='json', exclude_none=True)
            save(self.directory / (identity + '-response.json'), response)
            self.ledger.complete(row, response)
            self.budget.settle(reserved, row['usage'])
            if response.get('status') != 'completed':
                raise RuntimeError('Incomplete provider response')
            texts = [part['text'] for item in response.get('output', []) if item.get('type') == 'message'
                     for part in item.get('content', []) if part.get('type') == 'output_text']
            if len(texts) != 1:
                raise RuntimeError('Expected one public text response')
        except Exception as error:
            if row['status'] == 'started':
                row['status'] = 'failed'
            save(self.directory / (identity + '-error.json'), {'type': type(error).__name__,
                  'status_code': getattr(error, 'status_code', None)})
            raise
        finally:
            save(self.directory / 'usage.json', self.ledger.attempts)
            print(json.dumps({'event': 'api_attempt', 'actor': actor,
                             'call': self.counts[actor], 'seconds': round(time.monotonic()-started, 2),
                             'estimate_usd': str(self.budget.estimate)}), flush=True)
        return texts[0], response

    def customer(self, **kwargs):
        text, response = self.request('customer', kwargs['messages'])
        message = SimpleNamespace(content=text, model_dump=lambda: {'role': 'assistant', 'content': text})
        # Upstream simulator only needs choices and its obsolete cost getter.
        # Actual usage is recorded directly above; no fabricated zero cost.
        return SimpleNamespace(choices=[SimpleNamespace(message=message)],
                               _hidden_params={'response_cost': None})


def run_episode(condition, source, output, budget, client, *, task_id=0, trial=0):
    from tau_bench.envs.retail.env import MockRetailDomainEnv
    from tau_bench.envs.user import LLMUserSimulationEnv
    from tau_bench.types import Action as TauAction
    output.mkdir(mode=0o700)
    ledger = UsageLedger()
    api = API(client, output, budget, ledger)
    started = time.monotonic()
    episode = None
    context = None
    status = 'initializing'
    invalid = 0
    try:
        with patch('tau_bench.envs.user.completion', api.customer):
            with patch('tau_bench.envs.base.load_user', side_effect=lambda **_: LLMUserSimulationEnv(MODEL, 'openai')):
                env = MockRetailDomainEnv(task_index=task_id, task_split='dev')
            episode = Episode(env, TauAction, max_actions=30)
            opening = episode.start(task_id)
            context = Context(condition, episode.public_context(), initial_graph())
            save(output / 'instructions.json', context.instructions)
            context.observe_initial(opening)
            save(output / 'initial-context.json', context.snapshot())
            for attempt in range(60):
                if episode.outcome()['environment_actions'] >= 30:
                    status = 'action_limit'
                    break
                text, _ = api.request('agent', context.messages(), context.instructions)
                try:
                    submission = context.propose(text)
                except (ValueError, SyntaxError):
                    invalid += 1
                    context.reject(text, 'Invalid submission. Follow the supplied frame, directive, schema and argument requirements.')
                    continue
                if submission.action is not None:
                    try:
                        view = episode.step(submission.action)
                    except InvalidAction:
                        invalid += 1
                        context.reject(text, 'Invalid benchmark action name or arguments. Check the supplied action schema.')
                        continue
                    context.accept(submission, view)
                    save(output / f'accepted-{attempt+1:03d}.json', {'action': asdict(submission.action),
                         'observation': asdict(view), 'context': context.snapshot()})
                    if view.done:
                        status = 'terminal'
                        break
                else:
                    context.accept(submission, None)
                    save(output / f'accepted-{attempt+1:03d}.json', {'directive': submission.directive,
                         'context': context.snapshot()})
                    if submission.directive == 'stop':
                        episode.stop()
                        status = 'early_stop'
                        break
            else:
                status = 'agent_call_limit'
    except BudgetStop as error:
        status = str(error)
    except EnvironmentFailure:
        status = api.blocked or 'environment_error'
    except Exception as error:
        status = 'controller_or_provider_error'
        save(output / 'error.json', {'type': type(error).__name__})
    result = {'condition': condition, 'task_split': 'dev', 'task_id': task_id, 'trial': trial,
              'status': status, 'seconds': round(time.monotonic()-started, 3),
              'invalid_submissions': invalid, 'outcome': None if episode is None else episode.outcome(),
              'agent_usage': ledger.totals('agent'), 'customer_usage': ledger.totals('customer'),
              'cumulative_estimate_usd': str(budget.estimate), 'budget_ceiling_usd': str(budget.ceiling)}
    save(output / 'result.json', result)
    save(output / 'usage.json', ledger.attempts)
    if context is not None:
        save(output / 'final-context.json', context.snapshot())
    return result


def schedule(stage):
    conditions = ['transcript', 'fixed', 'graph']
    if stage == 'calibration':
        return [(0, 0, condition) for condition in conditions]
    # Three trials rotate order within each task, balancing every position.
    return [(task, trial, conditions[(task + trial + position) % 3])
            for task in range(5) for trial in range(3) for position in range(3)]


def remaining_schedule(previous):
    allowed = {'terminal', 'early_stop', 'action_limit', 'agent_call_limit', 'budget_limit'}
    if any(row['status'] not in allowed for row in previous):
        raise ValueError('Only an Operator-budget interruption can continue automatically')
    complete = {(row['task_id'], row['trial'], row['condition']) for row in previous if row['status'] != 'budget_limit'}
    return [entry for entry in schedule('pilot') if entry not in complete]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--ceiling-usd', type=Decimal, help='Operator-selected cumulative estimate ceiling')
    parser.add_argument('--previous-pilot', type=Path, help='Continue only unfinished cases after an Operator budget interruption')
    parser.add_argument('--stage', choices=['calibration', 'pilot'], default='calibration')
    parser.add_argument('--calibration-records', type=Path, help='Required for pilot: earlier calibration directory for cumulative spending')
    parser.add_argument('--live', action='store_true', help='Required explicit authorization to make API requests')
    args = parser.parse_args()
    manifest = source_manifest(args.source)
    if not args.live:
        print(json.dumps({'status': 'not_started', 'model_calls': 0,
                          'reason': 'Supply --live to execute the frozen calibration.'}))
        return
    prior = Decimal(0)
    if args.stage == 'pilot':
        if args.calibration_records is None:
            parser.error('Pilot requires --calibration-records for cumulative spending')
        previous = json.loads((args.calibration_records / 'results.json').read_text())
        if len(previous) != 3 or any(r['status'] != 'terminal' for r in previous):
            parser.error('Expected three completed calibration episodes')
        prior = Decimal(previous[-1]['cumulative_estimate_usd'])
    plan = schedule(args.stage)
    previous_manifest = None
    if args.previous_pilot is not None:
        if args.stage != 'pilot':
            parser.error('--previous-pilot requires --stage pilot')
        previous_manifest = json.loads((args.previous_pilot / 'manifest.json').read_text())
        previous_rows = json.loads((args.previous_pilot / 'results.json').read_text())
        if previous_manifest['stage'] != 'pilot' or previous_rows[-1]['status'] != 'budget_limit':
            parser.error('Expected a pilot stopped by its Operator budget')
        plan = remaining_schedule(previous_rows)
        prior = Decimal(previous_rows[-1]['cumulative_estimate_usd'])
        for filename in ('bridge.py', 'contexts.py'):
            digest = __import__('hashlib').sha256((Path(__file__).parent / filename).read_bytes()).hexdigest()
            if previous_manifest['adapter_sha256'][filename] != digest:
                parser.error('Task-facing adapter changed; require a new study')
    ceiling = args.ceiling_usd if args.ceiling_usd is not None else Decimal('2' if args.stage == 'calibration' else '5')
    if not ceiling.is_finite() or ceiling <= prior:
        parser.error('Ceiling must be finite and exceed prior spending estimate')
    os.umask(0o077)
    args.output.mkdir(parents=True, exist_ok=False, mode=0o700)
    manifest.pop('model_calls')
    manifest['adapter_sha256'] = {path.name: __import__('hashlib').sha256(path.read_bytes()).hexdigest()
                                  for path in Path(__file__).parent.glob('*.py')}
    manifest.update({'agent_model': MODEL, 'customer_model': MODEL, 'reasoning_effort': 'medium',
                     'schedule': plan, 'stage': args.stage,
                     'continued_from': None if args.previous_pilot is None else args.previous_pilot.name,
                     'task_split': 'dev', 'task_ids': [0] if args.stage == 'calibration' else list(range(5)),
                     'trials': 1 if args.stage == 'calibration' else 3,
                     'max_actions': 30, 'max_calls_per_actor_per_episode': 60,
                     'max_output_tokens': MAX_OUTPUT, 'max_input_bytes': MAX_INPUT_BYTES,
                     'episode_seconds': 1200, 'ceiling_usd': str(ceiling),
                     'prior_estimate_usd': str(prior), 'automatic_retries': 0,
                     'pricing_source': PRICING_SOURCE, 'conservative_input_rate_per_million': str(INPUT_RATE),
                     'output_rate_per_million': str(OUTPUT_RATE),
                     'started_at': datetime.now(timezone.utc).isoformat(),
                     'packages': sorted(f'{p.metadata["Name"]}=={p.version}' for p in importlib.metadata.distributions())})
    if previous_manifest is not None:
        for field in ('commit', 'agent_model', 'customer_model', 'reasoning_effort', 'max_actions',
                      'max_calls_per_actor_per_episode', 'max_output_tokens', 'max_input_bytes', 'episode_seconds', 'packages'):
            if manifest[field] != previous_manifest[field]:
                raise ValueError('Continuation configuration differs: ' + field)
    save(args.output / 'manifest.json', manifest)
    from openai import OpenAI
    client = OpenAI(api_key=os.environ['OPENAI_API_KEY'], base_url='https://api.openai.com/v1', max_retries=0, timeout=90)
    sys.path.insert(0, str(args.source.resolve()))
    os.environ['LITELLM_LOCAL_MODEL_COST_MAP'] = 'True'
    budget = Budget(manifest['ceiling_usd'])
    budget.estimate = prior
    results = []
    for task_id, trial, condition in manifest['schedule']:
        name = condition if args.stage == 'calibration' else f'task-{task_id:03d}-trial-{trial:02d}-{condition}'
        result = run_episode(condition, args.source, args.output / name, budget, client,
                             task_id=task_id, trial=trial)
        results.append(result)
        save(args.output / 'results.json', results)
        print(json.dumps({'event': 'episode_finished', **result}), flush=True)
        if result['status'] not in {'terminal', 'early_stop', 'action_limit', 'agent_call_limit'}:
            break  # Preserve the first infrastructure/budget failure, no retry.
    client.close()


if __name__ == '__main__':
    main()
