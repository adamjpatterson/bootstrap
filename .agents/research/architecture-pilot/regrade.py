"""Run inside the frozen image without API credentials to recheck saved code."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, '/opt/study')
import worker
from checker import cases, evaluate
from fixture import public_files


MATERIALIZE = '''import json,shutil
from pathlib import Path
root=Path("/work")
for child in root.iterdir():
    if child.is_dir() and not child.is_symlink():shutil.rmtree(child)
    else:child.unlink()
for name,text in json.load(__import__("sys").stdin).items():
    relative=Path(name)
    if relative.is_absolute() or ".." in relative.parts:raise ValueError("Invalid path")
    path=root/relative;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text)
'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--records', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    worker.prepare(public_files())
    rows = []
    for directory in sorted(args.records.glob('main-*')):
        if not directory.is_dir() or not (directory / 'result.json').exists():continue
        result = json.loads((directory / 'result.json').read_text())
        for stage in result['stages']:
            number = stage['stage']
            files = json.loads((directory / f'workspace-stage-{number}.json').read_text())
            materialized = worker.invoke([worker.PYTHON, '-I', '-c', MATERIALIZE], stdin=json.dumps(files))
            if materialized['code'] != 0:raise RuntimeError('Worker materialization failed')
            worker.evaluation_copy(files)
            original = json.loads((directory / f'protected-checks-stage-{number}.json').read_text())
            assert [r['case'] for r in original] == [c['name'] for c in cases(number)]
            passed = []
            for case, old in zip(cases(number), original):
                observed = worker.probe(case['request'], '/evaluation')
                value = evaluate(case, observed)
                if value != old['passed']:
                    raise AssertionError((directory.name, number, case['name']))
                passed.append(value)
            rows.append({'case': directory.name, 'stage': number, 'passed': sum(passed), 'total': len(passed), 'matches_original': True})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({'stages_reexecuted': len(rows), 'checks_reexecuted': sum(r['total'] for r in rows), 'results': rows}, indent=2) + '\n')
    print(json.dumps({'stages_reexecuted': len(rows), 'all_match': True}))


if __name__ == '__main__':main()
