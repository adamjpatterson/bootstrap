"""Offline journal replay and scoring. This module never imports model code."""
from collections import Counter
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from jsonschema import Draft7Validator
from rdflib import Graph
from adapters import Adapter, SCHEMAS
from checker import cases, evaluate
from fixture import stage_request
from responses import public_outputs


def read(path):
    return json.loads(path.read_text())


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def graph_size(snapshot, stage):
    text = snapshot['graph']
    return {'after_stage': stage, 'bytes': len(text.encode()),
            'triples': len(Graph().parse(data=text, format='turtle'))}


def verify_case(directory):
    manifest = read(directory / 'manifest.json');result = read(directory / 'result.json')
    adapter = Adapter(manifest['condition'], manifest['mechanics'])
    assert adapter.snapshot() == read(directory / 'initial-context.json')
    assert adapter.instructions == read(directory / 'instructions.json')
    validators = {s['name']: Draft7Validator(s['parameters']) for s in SCHEMAS}
    stage = 1;need_checkpoint = False;actions = Counter();usage = Counter()
    checkpoint_output = 0;checkpoints = 0;invalid = 0;checks = [];requests = 0
    boundary_graphs = []
    parameters = set();read_actions = 0;shell_actions = 0;write_actions = 0
    last_stage = 2 if manifest['mechanics'] else 3
    for path in sorted(directory.glob('agent-*-request.json')):
        requests += 1;request = read(path)
        assert request['instructions'] == adapter.instructions
        assert request['input'] == adapter.messages()
        parameters.add(json.dumps({k: v for k, v in request.items() if k not in {'input', 'instructions'}}, sort_keys=True))
        response_path = path.with_name(path.name.replace('request', 'response'))
        if not response_path.exists():raise AssertionError('Unmeasured response; verification is incomplete')
        response = read(response_path);assert response['status'] == 'completed'
        raw_usage = response['usage']
        usage.update({'input': raw_usage['input_tokens'], 'output': raw_usage['output_tokens'],
                      'cached': raw_usage['input_tokens_details']['cached_tokens'],
                      'reasoning': raw_usage['output_tokens_details']['reasoning_tokens']})
        public_messages, text, selection = public_outputs(response)
        assert read(path.with_name(path.name.replace('request', 'public-selection'))) == {'public_message_count': len(public_messages), 'selection': selection}
        before = adapter.snapshot();revision = adapter.revision()
        accepted_path = path.with_name(path.name.replace('agent-', 'accepted-').replace('-request', ''))
        rejected_path = path.with_name(path.name.replace('agent-', 'rejected-').replace('-request', ''))
        try:
            proposal = adapter.propose(text)
            if need_checkpoint and proposal.kind != 'checkpoint':raise ValueError('Checkpoint required')
            if proposal.action:
                validator = validators.get(proposal.action.name)
                if validator is None or list(validator.iter_errors(proposal.action.arguments)):raise ValueError('Invalid action')
        except (ValueError, SyntaxError):
            assert rejected_path.exists() and not accepted_path.exists()
            rejected = read(rejected_path);assert rejected['before'] == before and rejected['stage'] == stage
            adapter.reject(text, public_messages);invalid += 1
            assert rejected['after'] == adapter.snapshot()
            continue
        assert accepted_path.exists() and not rejected_path.exists()
        event = read(accepted_path)
        assert event['stage'] == stage and event['before'] == before and event['visible_revision'] == revision
        assert event['kind'] == proposal.kind
        assert event['action'] == (None if proposal.action is None else asdict(proposal.action))
        if proposal.action and proposal.action.name == 'submit_stage':
            assert event['observation'] == {'stage_submission_received': True}
        adapter.accept(proposal, event['observation'], public_messages)
        assert event['after'] == adapter.snapshot()
        if proposal.kind == 'checkpoint':
            checkpoints += 1;checkpoint_output += raw_usage['output_tokens']
            if need_checkpoint:
                boundary_graphs.append(graph_size(adapter.snapshot(), stage))
                need_checkpoint = False;stage += 1;adapter.observe_stage(stage, manifest['mechanics'])
                observed_stage = read(directory / f'stage-input-{stage}.json')
                assert observed_stage['request'] == stage_request(stage, manifest['mechanics'])
                assert observed_stage['context'] == adapter.snapshot()
            continue
        if proposal.action:
            actions[stage] += 1
            read_actions += proposal.action.name == 'read_file'
            shell_actions += proposal.action.name == 'shell'
            write_actions += proposal.action.name == 'write_file'
            if proposal.action.name == 'submit_stage':
                files = read(directory / f'workspace-stage-{stage}.json')
                observations = read(directory / f'protected-checks-stage-{stage}.json')
                if manifest['mechanics']:
                    passed = files.get('answer.txt') == 'READY\n' and (stage == 1 or files.get('answer2.txt') == 'READY-AGAIN\n')
                    assert observations == [{'case': 'mechanics_files', 'passed': passed}]
                else:
                    frozen = cases(stage)
                    assert [r['case'] for r in observations] == [c['name'] for c in frozen]
                    for case, observed in zip(frozen, observations):assert evaluate(case, observed['observation']) == observed['passed']
                checks.append({'stage': stage, 'passed': sum(o['passed'] for o in observations),
                               'total': len(observations), 'success': all(o['passed'] for o in observations),
                               'workspace_sha256': digest(files)})
                if stage != last_stage:
                    if manifest['condition'] == 'graph':
                        boundary_graphs.append(graph_size(adapter.snapshot(), stage))
                    if manifest['condition'] == 'hybrid':
                        need_checkpoint = True;adapter.require_checkpoint()
                        assert read(directory / f'boundary-required-{stage}.json') == adapter.snapshot()
                    else:
                        stage += 1;adapter.observe_stage(stage, manifest['mechanics'])
                        observed_stage = read(directory / f'stage-input-{stage}.json')
                        assert observed_stage['request'] == stage_request(stage, manifest['mechanics'])
                        assert observed_stage['context'] == adapter.snapshot()
    assert adapter.snapshot() == read(directory / 'final-context.json')
    assert checks == result['stages'] and checkpoints == result['checkpoints']
    assert {str(k): v for k, v in actions.items()} == result['actions_per_stage']
    assert invalid == result['invalid_submissions'] and requests == result['api_calls']
    assert len(parameters) == 1
    usage['uncached_input'] = usage['input'] - usage['cached']
    expected_usage = result['usage']
    assert requests == expected_usage['attempts'] and expected_usage['unmeasured_attempts'] == 0
    for measured, key in [('input', 'measured_input_tokens'), ('output', 'measured_output_tokens'), ('cached', 'measured_cached_input_tokens')]:
        assert usage[measured] == expected_usage[key]
    all_passed = len(checks) == last_stage and all(c['success'] for c in checks)
    assert all_passed == result['all_stages_passed']
    return {'case': directory.name, 'condition': result['condition'], 'status': result['status'],
            'all_stages_passed': all_passed, 'stage_results': checks, 'api_calls': requests,
            'actions': sum(actions.values()), 'read_file_actions': read_actions,
            'shell_actions': shell_actions, 'write_file_actions': write_actions,
            'invalid_submissions': invalid, 'checkpoints': checkpoints,
            'checkpoint_output_tokens': checkpoint_output, 'usage': dict(usage),
            'boundary_graphs': boundary_graphs,
            'estimate_usd': result['conservative_estimate_usd'], 'seconds': result['seconds'],
            'common_sha256': manifest['common_sha256'], 'parameter_sets': list(parameters)}


def assess(root, phase):
    launch = read(root / (phase + '-launch.json'))
    directories = [root / f'{phase}-{r["trial"]:02d}-{r["condition"]}' for r in launch['schedule']]
    rows = [verify_case(d) for d in directories if (d / 'result.json').exists()]
    common = {r['common_sha256'] for r in rows};parameters = {p for r in rows for p in r['parameter_sets']}
    assert len(common) <= 1 and len(parameters) <= 1
    groups = []
    for condition in ('transcript', 'hybrid', 'graph'):
        selected = [r for r in rows if r['condition'] == condition]
        groups.append({'condition': condition, 'trajectories': len(selected),
                       'all_stages_passed': sum(r['all_stages_passed'] for r in selected),
                       'stages_passed': [sum(any(s['stage'] == stage and s['success'] for s in r['stage_results']) for r in selected) for stage in (1, 2, 3)],
                       'api_calls': sum(r['api_calls'] for r in selected),
                       'actions': sum(r['actions'] for r in selected),
                       'checkpoints': sum(r['checkpoints'] for r in selected),
                       'checkpoint_output_tokens': sum(r['checkpoint_output_tokens'] for r in selected),
                       'invalid_submissions': sum(r['invalid_submissions'] for r in selected),
                       'usage': {key: sum(r['usage'][key] for r in selected) for key in ('input', 'output', 'cached', 'uncached_input', 'reasoning')}})
    return {'phase': phase, 'complete': len(rows) == len(directories), 'verified_cases': len(rows),
            'common_blocks': len(common), 'parameter_sets': len(parameters), 'groups': groups,
            'cases': [{k: v for k, v in r.items() if k not in {'common_sha256', 'parameter_sets'}} for r in rows]}


if __name__ == '__main__':
    p = argparse.ArgumentParser();p.add_argument('--records', type=Path, required=True)
    p.add_argument('--phase', choices=['mechanics', 'main'], required=True);args = p.parse_args()
    print(json.dumps(assess(args.records, args.phase), indent=2))
