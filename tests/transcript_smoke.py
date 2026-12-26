"""Opt-in real-worker transcript diagnostic. No model calls or production volumes.

Run after building the candidate image:
    python tests/transcript_smoke.py --image bootstrap-graph:transcript-prototype
"""
import argparse
import json
import subprocess


PROGRAM = r'''
import json, os
from pathlib import Path
from bootstrap_graph.executor import Executor
from bootstrap_graph.transcript_exchange import TranscriptExchange
from bootstrap_graph.graph_exchange import RejectedProposal
from bootstrap_graph.turtle_transcript import parse_source
from bootstrap_graph.viewer import render

root = Path('/tmp/transcript-smoke');root.mkdir(mode=0o755)
private = root/'private';private.mkdir(mode=0o700)
(private/'protected.txt').write_text('Host-only test material')
for name in ('work', 'state'):
    path=root/name;path.mkdir(mode=0o700);os.chown(path,10001,10001)
executor=Executor(root/'work',root/'state',worker_user='bootstrap-worker')
initial=executor.call('initialize',graph_text="""@prefix q: <urn:bootstrap:> .
q:Process q:entryPoint q:Orient .
q:Orient a q:Operation ; q:procedure "Inspect actual results." .
q:Task q:status "working" .
""",base_iri='https://bootstrap.invalid/')
code = """import json,os
from pathlib import Path
def readable(path):
    try:
        with open(path,'rb') as stream: stream.read(1)
        return True
    except PermissionError:return False
assert os.getuid()==10001
assert 'OPENAI_API_KEY' not in os.environ
assert not readable('/tmp/transcript-smoke/private/protected.txt')
assert not readable('/proc/CONTROLLER_PID/environ')
assert Path('/tmp/transcript-smoke/state/current/graph.ttl').is_file()
counter=Path('count.txt')
counter.write_text(str((int(counter.read_text()) if counter.exists() else 0)+1))
print(json.dumps({'uid':os.getuid(),'credentials_filtered':True,'private_files_protected':True}))
"""
code=code.replace('CONTROLLER_PID',str(os.getpid()))
shell="python - <<'PY'\n"+code+"PY\n"
fragment='q:Finding q:text "retained between commands" .\n# command c1 shell boundary=END_C1\n'+''.join('# '+line+'\n' for line in shell.split('\n')[:-1])+'# END_C1\n'
def fault(phase):
    if phase=='outcome_saved':raise RuntimeError('Injected interruption after actual execution')
exchange=TranscriptExchange(private/'exchange',executor,fault=fault)
try:exchange.submit(fragment,initial['revision'],ticket='ticket1')
except RuntimeError as error:
    assert str(error).startswith('Injected interruption')
else:raise AssertionError('Fault hook was not reached')
exchange=TranscriptExchange(private/'exchange',executor)
first,directive=exchange.recover()
assert directive=='append'
assert first['graph'].startswith(initial['graph']+fragment)
assert 'credentials_filtered' in first['graph']
replay,_=exchange.submit(fragment,initial['revision'],ticket='ticket1')
assert replay['revision']==first['revision']

second_fragment='# command c2 shell boundary=END_C2\n# cat count.txt\n# END_C2\n'
second,_=exchange.submit(second_fragment,first['revision'],ticket='ticket2')
assert second['graph'].startswith(first['graph'])
assert '# 1\n' in second['graph']
bad='# prune boundary=END_P\n# q:Task q:status "absent" .\n# END_P\n# consolidate\n'
try:exchange.submit(bad,second['revision'],ticket='bad')
except RejectedProposal:pass
else:raise AssertionError('Invalid consolidation accepted')
assert executor.call('read_state')['graph']==second['graph']

consolidate='# prune boundary=END_P\n# q:Task q:status "working" .\n# END_P\nq:Task q:status "complete" .\n# consolidate\n'
final,directive=exchange.submit(consolidate,second['revision'],ticket='ticket3')
assert directive=='consolidate'
assert '# command' not in final['graph'] and '# result' not in final['graph']
assert 'retained between commands' in final['graph']
assert '"working"' not in final['graph']
assert parse_source(final['graph']).graph
assert 'retained between commands' in render(final['graph'],'Transcript diagnostic')
print(json.dumps({'worker_uid':10001,'credentials_filtered':True,'private_files_protected':True,
 'source_prefix_preserved':True,'recovered_without_reexecution':True,'failed_consolidation_preserved_history':True,
 'consolidation_passed':True,'viewer_rendered':True,'model_calls':0}))
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True)
    args = parser.parse_args()
    command = ['docker', 'run', '--rm', '--network', 'none', '--read-only', '--cap-drop', 'ALL']
    for capability in ('CHOWN','DAC_OVERRIDE','SETUID','SETGID'):
        command += ['--cap-add', capability]
    command += ['--security-opt','no-new-privileges','--memory','512m','--pids-limit','128',
                '--tmpfs','/tmp:rw,nosuid,nodev,size=64m','--env','OPENAI_API_KEY=BOUNDARY-ONLY',
                '--entrypoint','/opt/bootstrap-graph/venv/bin/python',args.image,'-I','-c',PROGRAM]
    result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout or 'Container diagnostic failed')
    report = json.loads(result.stdout)
    print(json.dumps(report, sort_keys=True))


if __name__ == '__main__':
    main()
