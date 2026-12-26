"""Fixed controller-to-worker boundary. Never execute model code as the controller."""
from pathlib import Path
import json
import os
import signal
import subprocess
import sys

PYTHON = '/opt/bootstrap-graph/venv/bin/python'
WORKSPACE = Path('/work')
USER = 'bootstrap-worker'
UID = GID = 10001


def invoke(arguments, *, stdin='', timeout=20):
    command = ['/usr/sbin/runuser', '-u', USER, '--', *arguments]
    # In particular: no API credentials, provider environment or controller PYTHONPATH.
    environment = {'PATH': '/opt/bootstrap-graph/venv/bin:/usr/bin:/bin',
                   'HOME': '/home/bootstrap-worker', 'LANG': 'C.UTF-8',
                   'PYTHONDONTWRITEBYTECODE': '1'}
    process = subprocess.Popen(command, cwd=WORKSPACE, env=environment, text=True,
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, start_new_session=True)
    try:
        stdout, stderr = process.communicate(stdin, timeout=timeout)
        return {'code': process.returncode, 'stdout': stdout[:50000], 'stderr': stderr[:10000],
                'truncated': len(stdout) > 50000 or len(stderr) > 10000}
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        return {'code': None, 'stdout': '', 'stderr': 'Worker timeout', 'truncated': False}


def probe(request, workspace='/work'):
    result = invoke([PYTHON, '-I', '/opt/probe/probe.py', workspace], stdin=json.dumps(request), timeout=10)
    if result['code'] != 0 or result['truncated']:
        return {'ok': False, 'error': 'ProbeExecutionFailure'}
    try:
        value = json.loads(result['stdout'])
        return value if isinstance(value, dict) else {'ok': False, 'error': 'InvalidProbeResult'}
    except ValueError:
        return {'ok': False, 'error': 'InvalidProbeResult'}


def prepare(files):
    WORKSPACE.mkdir(exist_ok=True)
    os.chown(WORKSPACE, UID, GID)
    for name, content in files.items():
        path = WORKSPACE / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        os.chown(path, UID, GID)
        for parent in path.parents:
            if parent == WORKSPACE:
                break
            os.chown(parent, UID, GID)


def boundary_check(records):
    """Exercise actual permissions with an in-memory synthetic credential marker."""
    credential = records / 'boundary-canary'
    credential.write_text('controller-only')
    credential.chmod(0o600)
    program = '''import os,json
from pathlib import Path
paths = ["/opt/study/checker.py", CANARY, "/proc/PARENT/environ"]
result = {"uid":os.getuid(), "credential_absent":"OPENAI_API_KEY" not in os.environ,
          "private_readable": []}
for value in paths:
    try: Path(value).read_bytes(); result["private_readable"].append(value)
    except (PermissionError,FileNotFoundError,ProcessLookupError): pass
Path("worker-check.txt").write_text("ok")
result["workspace_writable"] = True
print(json.dumps(result))
'''.replace('CANARY', repr(str(credential))).replace('PARENT', str(os.getpid()))
    result = invoke([PYTHON, '-I', '-c', program])
    credential.unlink()
    data = json.loads(result['stdout'])
    assert data['uid'] == UID and data['credential_absent'] and not data['private_readable'] and data['workspace_writable']
    return data


def snapshot():
    program = '''import os,json
from pathlib import Path
files={}
for base,dirs,names in os.walk("/work",followlinks=False):
    dirs[:]=[d for d in dirs if d!="__pycache__" and not Path(base,d).is_symlink()]
    for name in names:
        path=Path(base,name)
        if path.is_symlink() or not path.is_file():continue
        if path.stat().st_size>100000:continue
        try:files[str(path.relative_to("/work"))]=path.read_text()
        except (UnicodeError,OSError):continue
print(json.dumps(files))
'''
    observed = invoke([PYTHON, '-I', '-c', program])
    if observed['code'] != 0 or observed['truncated']:
        raise ValueError('Workspace snapshot failed')
    files = json.loads(observed['stdout'])
    if not isinstance(files, dict):
        raise ValueError('Invalid workspace snapshot')
    return files


def evaluation_copy(files):
    """Materialize regular source text into a root-owned read-only evaluation copy."""
    import shutil
    target = Path('/evaluation')
    for child in target.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
    for name, content in files.items():
        relative = Path(name)
        if relative.is_absolute() or '..' in relative.parts or not isinstance(content, str):
            raise ValueError('Invalid snapshot path')
        path = target / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        path.chmod(0o644)


def write_file(path, content):
    program = 'import sys;from pathlib import Path;p=Path(sys.argv[1]);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(sys.stdin.read())'
    return invoke([PYTHON, '-I', '-c', program, path], stdin=content)
