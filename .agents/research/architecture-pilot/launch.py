"""Host-side isolated Docker launcher. Credentials are referenced, never printed."""
import argparse
import json
from pathlib import Path
import subprocess
import sys


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--records', type=Path, required=True)
    p.add_argument('--resolver', type=Path, required=True)
    p.add_argument('--env-file', type=Path)
    p.add_argument('--image', default='bootstrap-graph:architecture-pilot')
    p.add_argument('--phase', choices=['gates', 'mechanics', 'main'], required=True)
    args = p.parse_args()
    root = args.records.resolve();root.mkdir(parents=True, exist_ok=True, mode=0o700)
    image = subprocess.check_output(['docker', 'image', 'inspect', '--format', '{{.Id}}', args.image], text=True).strip()
    health = subprocess.check_output(['docker', 'inspect', '--format', '{{.State.Health.Status}}', 'bootstrap-graph-vpn-gluetun-1'], text=True).strip()
    if health != 'healthy':raise SystemExit('VPN is not healthy')
    base = ['docker', 'run', '--rm', '--network', 'container:bootstrap-graph-vpn-gluetun-1', '--read-only', '--cap-drop', 'ALL']
    for capability in ('CHOWN', 'DAC_OVERRIDE', 'SETUID', 'SETGID'):
        base += ['--cap-add', capability]
    base += ['--security-opt', 'no-new-privileges', '--pids-limit', '256', '--memory', '768m', '--cpus', '2',
             '--tmpfs', '/tmp:rw,nosuid,nodev,size=128m', '--tmpfs', '/work:rw,nosuid,nodev,size=64m',
             '--tmpfs', '/evaluation:rw,nosuid,nodev,size=64m',
             '--mount', f'type=bind,src={root},dst=/records',
             '--mount', f'type=bind,src={args.resolver.resolve()},dst=/etc/resolv.conf,readonly']
    schedule = ([(0, c) for c in ('transcript', 'hybrid', 'graph')] if args.phase != 'main' else
                [(t, ('transcript', 'hybrid', 'graph')[(t + position) % 3]) for t in range(3) for position in range(3)])
    manifest = {'phase': args.phase, 'image_id': image, 'vpn_health': health,
                'schedule': [{'trial': t, 'condition': c} for t, c in schedule],
                'production_volume_mounted': False, 'worker_uid': 10001, 'controller_uid': 0}
    manifest_path = root / (args.phase + '-launch.json')
    if manifest_path.exists():raise SystemExit('Preserving existing launch; choose a new records directory')
    write(manifest_path, manifest)
    if args.phase == 'gates':
        command = base + ['--env', 'OPENAI_API_KEY=BOUNDARY-ONLY', '--entrypoint', '/opt/bootstrap-graph/venv/bin/python', image,
                          '-m', 'unittest', 'discover', '-s', '/opt/study', '-p', 'test_*.py', '-v']
        with (root / 'offline-tests.log').open('w') as log:
            completed = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
        if completed.returncode:raise SystemExit('Offline tests failed; inspect private log')
        program = '''import json, pathlib
import worker
from fixture import public_files
from reference import solution
from checker import cases,evaluate
from run import save
worker.prepare(public_files())
save(pathlib.Path("/records/repeated-journal-check.json"),{"write":1})
save(pathlib.Path("/records/repeated-journal-check.json"),{"write":2})
assert json.loads(pathlib.Path("/records/repeated-journal-check.json").read_text())=={"write":2}
totals=[]
for stage in (1,2,3):
    worker.evaluation_copy(solution(stage))
    checks=[evaluate(c,worker.probe(c["request"],"/evaluation")) for c in cases(stage)]
    assert all(checks),(stage,[c["name"] for c,p in zip(cases(stage),checks) if not p])
    totals.append({"stage":stage,"passed":sum(checks),"total":len(checks)})
pathlib.Path("/records/worker-reference.json").write_text(json.dumps(totals,indent=2))
print(json.dumps(totals))
'''
        result = subprocess.run(base + ['--entrypoint', '/opt/bootstrap-graph/venv/bin/python', image, '-c', program], capture_output=True, text=True)
        (root / 'worker-reference-console.log').write_text(result.stdout + result.stderr)
        if result.returncode:raise SystemExit('Worker reference check failed; inspect private log')
    elif not args.env_file:
        raise SystemExit('--env-file is required for live runs')
    results = []
    for trial, condition in schedule:
        identity = f'{args.phase}-{trial:02d}-{condition}'
        command = base + (['--env', 'OPENAI_API_KEY=BOUNDARY-ONLY'] if args.phase == 'gates' else ['--env-file', str(args.env_file.resolve())])
        command += ['--name', 'bootstrap-architecture-' + identity, image,
                    '--condition', condition, '--output', '/records/' + identity]
        if args.phase == 'mechanics':command += ['--mechanics', '--live']
        if args.phase == 'main':command += ['--live']
        with (root / (identity + '-console.log')).open('w') as out, (root / (identity + '-stderr.log')).open('w') as err:
            process = subprocess.run(command, stdout=out, stderr=err)
        if process.returncode:
            raise SystemExit('Container failed: ' + identity + '; inspect private records')
        if args.phase != 'gates':
            result = json.loads((root / identity / 'result.json').read_text())
            results.append({'trial': trial, **result})
            write(root / (args.phase + '-results.json'), results)
            print(json.dumps({'case': identity, 'status': result['status'], 'all_stages_passed': result['all_stages_passed'],
                              'calls': result['api_calls'], 'estimate_usd': result['conservative_estimate_usd']}), flush=True)
            if args.phase == 'mechanics' and not result['all_stages_passed']:
                raise SystemExit('Mechanics outcome needs inspection before main runs')
        else:
            print(json.dumps({'case': identity, 'worker_boundary_passed': True}), flush=True)
    if args.phase == 'gates':
        packets = [json.loads((root / ('gates-00-' + c) / 'manifest.json').read_text()) for c in ('transcript', 'hybrid', 'graph')]
        assert len({r['common_sha256'] for r in packets}) == 1
        assert len({r['initial_public_files_sha256'] for r in packets}) == 1
        assert len({tuple(r['stage_request_hashes']) for r in packets}) == 1
        write(root / 'gate-result.json', {'offline_tests_passed': True, 'worker_reference_passed': True,
              'worker_boundary_passed': True, 'identical_common_instructions': True,
              'identical_fixture_and_requests': True, 'image_id': image})


if __name__ == '__main__':main()
