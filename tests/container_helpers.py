"""Shared isolated-container diagnostic utilities; no provider or runtime dispatch."""
import json
import subprocess
import time
from urllib.parse import urlsplit

PYTHON = '/opt/bootstrap-graph/venv/bin/python'
HOME = '/srv/bootstrap-graph/instances/trial'
MARKER = 'container-smoke-retained'

WORKER_CHECK = r'''
import json, os
from pathlib import Path
import bootstrap_graph, rdflib
assert os.getuid() == 10001
assert not any(name in os.environ for name in ('OPENAI_API_KEY', 'OPENROUTER_API_KEY'))
for path in (Path('/proc/1/environ'), Path('/srv/bootstrap-graph/instances/trial/runtime.toml')):
    try:
        path.read_bytes()
    except PermissionError:
        pass
    else:
        raise AssertionError('Worker can read protected Host information: ' + str(path))
try:
    list(Path('/srv/bootstrap-graph/instances/trial/records').iterdir())
except PermissionError:
    pass
else:
    raise AssertionError('Worker can read Host records')
try:
    fd = os.open(bootstrap_graph.__file__, os.O_WRONLY)
except PermissionError:
    pass
else:
    os.close(fd)
    raise AssertionError('Worker can modify the installation')
assert Path('/srv/bootstrap-graph/instances/trial/state/current/graph.ttl').is_file()
counter = Path('counter.txt')
count = int(counter.read_text()) + 1 if counter.exists() else 1
counter.write_text(str(count))
print(json.dumps({'boundary': 'passed', 'uid': os.getuid(), 'shell_count': count}))
'''

def docker(*args, check=True):
    result = subprocess.run(['docker', *args], text=True, capture_output=True, timeout=180)
    if check and result.returncode:
        raise RuntimeError(f'Docker {args[0]} failed: {result.stderr.strip()}')
    return result.stdout.strip()


def wait_for(callback, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = callback()
        if value:
            return value
        time.sleep(.1)
    raise AssertionError('Timed out waiting for the container workflow')


def connection(container, previous_token=None):
    def discover():
        lines = docker('logs', container).splitlines()
        for line in reversed(lines):
            try:
                descriptor = json.loads(line)
            except ValueError:
                continue
            if descriptor.get('event') == 'server_started' and descriptor.get('token') != previous_token:
                return descriptor
    descriptor = wait_for(discover)
    port = docker('port', container, '8080/tcp').rsplit(':', 1)[1]
    return 'http://127.0.0.1:' + port + urlsplit(descriptor['url']).path, descriptor['token']


