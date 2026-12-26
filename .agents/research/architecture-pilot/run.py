"""Isolated staged architecture pilot; invoke only in the verified VPN container."""
import argparse
from dataclasses import asdict
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import time
from jsonschema import Draft7Validator
from adapters import Adapter, SCHEMAS
from bridge import UsageLedger, InvalidAction
from fixture import public_files, mechanics_files, stage_request
from checker import cases, evaluate
import worker
from responses import public_outputs

MODEL = 'gpt-6.2-sol'
MAX_CALLS = 150
MAX_ACTIONS_PER_STAGE = 45
MAX_INPUT_BYTES = 250000
MAX_OUTPUT = 8192
MAX_SECONDS = 1800


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    # CAP_CHOWN allows taking ownership before chmod without CAP_FOWNER.
    # Existing journals are observer-owned after their previous successful write.
    os.chown(path, 0, 0)
    path.chmod(0o600)
    os.chown(path, 1000, 1000)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class LimitReached(RuntimeError):
    pass


class API:
    def __init__(self, directory, live):
        self.directory = directory
        self.ledger = UsageLedger()
        self.started = time.monotonic()
        self.calls = 0
        if live:
            from openai import OpenAI
            self.client = OpenAI(max_retries=0, timeout=120)

    def request(self, adapter):
        if self.calls >= MAX_CALLS:
            raise LimitReached('call_limit')
        if time.monotonic() - self.started > MAX_SECONDS:
            raise LimitReached('time_limit')
        request = {'model': MODEL, 'input': adapter.messages(), 'instructions': adapter.instructions,
                   'reasoning': {'effort': 'medium'}, 'max_output_tokens': MAX_OUTPUT,
                   'store': False, 'service_tier': 'default'}
        if len(json.dumps(request, ensure_ascii=False).encode()) > MAX_INPUT_BYTES:
            raise LimitReached('input_limit')
        self.calls += 1
        identity = f'agent-{self.calls:03d}'
        entry = self.ledger.begin('agent', identity)
        save(self.directory / (identity + '-request.json'), request)
        start = time.monotonic()
        try:
            response = self.client.responses.create(**request).model_dump(mode='json', exclude_none=True)
            save(self.directory / (identity + '-response.json'), response)
            self.ledger.complete(entry, response)
            if response.get('status') != 'completed':
                raise RuntimeError('Incomplete provider response')
            self.public_messages, protocol_text, selection = public_outputs(response)
            save(self.directory / (identity + '-public-selection.json'),
                 {'public_message_count': len(self.public_messages), 'selection': selection})
            return protocol_text
        except Exception as error:
            save(self.directory / (identity + '-error.json'), {'type': type(error).__name__, 'status_code': getattr(error, 'status_code', None)})
            raise
        finally:
            save(self.directory / 'usage.json', self.ledger.attempts)
            print(json.dumps({'event': 'api_response', 'call': self.calls, 'seconds': round(time.monotonic() - start, 3)}), flush=True)


def execute(action):
    if action.name == 'shell':
        return worker.invoke(['/bin/bash', '-c', action.arguments['command']])
    if action.name == 'read_file':
        return worker.invoke([worker.PYTHON, '-I', '-c', 'import sys;from pathlib import Path;print(Path(sys.argv[1]).read_text(),end="")', action.arguments['path']])
    if action.name == 'write_file':
        return worker.write_file(action.arguments['path'], action.arguments['content'])
    return {'stage_submission_received': True}


def score_stage(stage, directory, mechanics):
    files = worker.snapshot()
    save(directory / f'workspace-stage-{stage}.json', files)
    worker.evaluation_copy(files)
    observations = []
    if mechanics:
        code = 'import json;from pathlib import Path;print(json.dumps({"one":Path("answer.txt").read_text(),"two":Path("answer2.txt").read_text() if Path("answer2.txt").exists() else None}))'
        result = worker.invoke([worker.PYTHON, '-I', '-c', code])
        try:
            value = json.loads(result['stdout'])
            passed = value['one'] == 'READY\n' and (stage == 1 or value['two'] == 'READY-AGAIN\n')
        except (ValueError, KeyError):
            passed = False
        observations.append({'case': 'mechanics_files', 'passed': passed})
    else:
        for case in cases(stage):
            observed = worker.probe(case['request'], '/evaluation')
            observations.append({'case': case['name'], 'passed': evaluate(case, observed), 'observation': observed})
    save(directory / f'protected-checks-stage-{stage}.json', observations)
    return {'stage': stage, 'passed': sum(x['passed'] for x in observations),
            'total': len(observations), 'success': all(x['passed'] for x in observations),
            'workspace_sha256': digest(files)}


def run(condition, directory, mechanics, live):
    directory.mkdir(parents=True, mode=0o700, exist_ok=False)
    os.chown(directory, 1000, 1000)
    worker.prepare(mechanics_files() if mechanics else public_files())
    save(directory / 'boundary.json', worker.boundary_check(directory))
    adapter = Adapter(condition, mechanics)
    initial = adapter.snapshot()
    manifest = {'condition': condition, 'mechanics': mechanics, 'live': live,
                'model': MODEL, 'reasoning_effort': 'medium', 'max_output_tokens': MAX_OUTPUT,
                'limits': {'api_calls': MAX_CALLS, 'actions_per_stage': MAX_ACTIONS_PER_STAGE,
                           'input_bytes': MAX_INPUT_BYTES, 'seconds': MAX_SECONDS},
                'common_sha256': hashlib.sha256(adapter.common.encode()).hexdigest(),
                'initial_public_files_sha256': digest(mechanics_files() if mechanics else public_files()),
                'stage_request_hashes': [digest(stage_request(i, mechanics)) for i in range(1, 3 if mechanics else 4)]}
    save(directory / 'manifest.json', manifest)
    save(directory / 'instructions.json', adapter.instructions)
    save(directory / 'initial-context.json', initial)
    if not live:
        print(json.dumps({'event': 'audit_complete', 'boundary': True, 'condition': condition}))
        return 0
    api = API(directory, live)
    validators = {s['name']: Draft7Validator(s['parameters']) for s in SCHEMAS}
    stage = 1; last_stage = 2 if mechanics else 3
    need_checkpoint = False; checks = []; action_counts = {}; invalid = 0; checkpoints = 0
    status = 'running'; started = time.monotonic()
    try:
        while True:
            before = adapter.snapshot()
            visible_revision = adapter.revision()
            text = api.request(adapter)
            try:
                proposal = adapter.propose(text)
                if proposal.revision != visible_revision:
                    raise InvalidAction('Revision changed after request')
                if need_checkpoint and proposal.kind != 'checkpoint':
                    raise InvalidAction('A boundary checkpoint is required')
                if proposal.action:
                    validator = validators.get(proposal.action.name)
                    if validator is None or list(validator.iter_errors(proposal.action.arguments)):
                        raise InvalidAction('Invalid action schema')
            except (ValueError, SyntaxError):
                invalid += 1;adapter.reject(text, api.public_messages)
                save(directory / f'rejected-{api.calls:03d}.json', {'stage': stage, 'before': before, 'after': adapter.snapshot()})
                continue
            observation = execute(proposal.action) if proposal.action else None
            adapter.accept(proposal, observation, api.public_messages)
            event = {'stage': stage, 'kind': proposal.kind, 'visible_revision': visible_revision,
                     'action': None if proposal.action is None else asdict(proposal.action),
                     'observation': observation, 'before': before, 'after': adapter.snapshot()}
            save(directory / f'accepted-{api.calls:03d}.json', event)
            if proposal.kind == 'stop':
                status = 'early_stop';break
            if proposal.kind == 'checkpoint':
                checkpoints += 1
                if need_checkpoint:
                    need_checkpoint = False;stage += 1
                    worker.write_file(f'REQUIREMENTS-{stage}.md', stage_request(stage, mechanics) + '\n')
                    adapter.observe_stage(stage, mechanics)
                    save(directory / f'stage-input-{stage}.json', {'stage': stage, 'request': stage_request(stage, mechanics), 'context': adapter.snapshot()})
                continue
            if proposal.action:
                action_counts[stage] = action_counts.get(stage, 0) + 1
                if proposal.action.name == 'submit_stage':
                    check = score_stage(stage, directory, mechanics)
                    checks.append(check)
                    print(json.dumps({'event': 'stage_scored', 'stage': stage, 'passed': check['passed'], 'total': check['total']}), flush=True)
                    if stage == last_stage:
                        status = 'submitted';break
                    if condition == 'hybrid':
                        need_checkpoint = True;adapter.require_checkpoint()
                        save(directory / f'boundary-required-{stage}.json', adapter.snapshot())
                    else:
                        stage += 1
                        worker.write_file(f'REQUIREMENTS-{stage}.md', stage_request(stage, mechanics) + '\n')
                        adapter.observe_stage(stage, mechanics)
                        save(directory / f'stage-input-{stage}.json', {'stage': stage, 'request': stage_request(stage, mechanics), 'context': adapter.snapshot()})
                elif action_counts[stage] >= MAX_ACTIONS_PER_STAGE:
                    status = 'action_limit';break
    except LimitReached as error:
        status = str(error)
    except Exception as error:
        status = 'controller_or_provider_error'
        save(directory / 'error.json', {'type': type(error).__name__})
    usage = api.ledger.totals('agent')
    estimate = (Decimal(usage['measured_input_tokens']) * Decimal('2.50') + Decimal(usage['measured_output_tokens']) * Decimal('10')) / 1000000
    result = {'condition': condition, 'mechanics': mechanics, 'status': status,
              'all_stages_passed': len(checks) == last_stage and all(c['success'] for c in checks),
              'stages': checks, 'actions_per_stage': action_counts, 'invalid_submissions': invalid,
              'checkpoints': checkpoints, 'api_calls': api.calls, 'usage': usage,
              'conservative_estimate_usd': str(estimate), 'seconds': round(time.monotonic() - started, 3)}
    save(directory / 'result.json', result)
    save(directory / 'final-context.json', adapter.snapshot())
    (directory / 'final-graph.ttl').write_text(adapter.engine.graph)
    save(directory / 'final-workspace.json', worker.snapshot())
    print(json.dumps({'event': 'case_finished', **result}), flush=True)
    return 2 if status == 'controller_or_provider_error' else 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--condition', choices=['transcript', 'hybrid', 'graph'], required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--mechanics', action='store_true')
    parser.add_argument('--live', action='store_true')
    args = parser.parse_args()
    raise SystemExit(run(args.condition, args.output, args.mechanics, args.live))
