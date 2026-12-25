"""Opt-in Docker workflow test with a scripted provider; makes no paid API calls.

Build the image first, then run:
    python tests/container_smoke.py --image bootstrap-graph:local
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import time
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen
import uuid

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

PROVIDER = r'''
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import uuid
WORKER_CHECK = __WORKER_CHECK__
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        inputs = body['input']
        calls = {item['name']: item['call_id'] for item in inputs if item.get('type') == 'function_call'}
        results = {item['call_id']: json.loads(item['output']) for item in inputs if item.get('type') == 'function_call_output'}
        def result(name):
            value = results[calls[name]]
            assert value['ok'], value
            return value['result']
        receipt = None
        if len(inputs) == 2 and inputs[1].get('role') == 'user':
            try:
                receipt = json.loads(inputs[1]['content'])
            except (KeyError, TypeError, ValueError):
                pass
        if isinstance(receipt, dict) and receipt.get('status') == 'saved':
            assert receipt['type'] == 'graph_revision'
            assert not calls and not results, 'A commit carried the old transcript forward'
            assert __MARKER__ in inputs[0]['content']
            name, args = 'finish_cycle', {'continue_running': False, 'summary': 'Stopped from the committed graph in fresh context.'}
        elif 'read_state' not in calls:
            name, args = 'read_state', {}
        elif 'shell' not in calls:
            name, args = 'shell', {'command': "python - <<'WORKER_CHECK'\n" + WORKER_CHECK + '\nWORKER_CHECK'}
        elif 'request_message' not in calls:
            assert result('shell')['returncode'] == 0, result('shell')
            name, args = 'request_message', {'message': 'Which marker should I save?'}
        elif result('request_message')['status'] != 'answered':
            name, args = 'finish_cycle', {'continue_running': False, 'summary': 'Resumed the completed unavailable request without replaying the shell.'}
        elif 'send_message' not in calls:
            answer = result('request_message')
            name, args = 'send_message', {'message': 'Preparing to save: ' + answer['answer'], 'reply_to': answer['message_id']}
        elif 'update_state' not in calls:
            result('send_message')
            answer = result('request_message')['answer']
            name, args = 'update_state', {
                'set_turtle': '<urn:bootstrap:ContainerTrial> <urn:bootstrap:note> ' + json.dumps(answer) + ' .',
                'add_turtle': None, 'remove_turtle': None, 'graph_turtle': None, 'reason': 'Save the human-supplied marker.'}
        else:
            raise AssertionError('The save result must not be continued in its old cycle')
        identifier = uuid.uuid4().hex
        value = {'id': 'resp_' + identifier, 'object': 'response', 'created_at': 0,
                 'status': 'completed', 'model': 'container-fixture',
                 'output': [{'type': 'function_call', 'id': 'fc_' + identifier,
                             'call_id': 'call_' + identifier, 'name': name,
                             'arguments': json.dumps(args), 'status': 'completed'}],
                 'usage': {'input_tokens': 0, 'output_tokens': 0, 'total_tokens': 0}}
        data = json.dumps(value).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)
ThreadingHTTPServer(('0.0.0.0', 9000), Handler).serve_forever()
'''.replace('__WORKER_CHECK__', repr(WORKER_CHECK)).replace('__MARKER__', repr(MARKER))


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


def run(image, browser=False, screenshot=None):
    name = 'bootstrap-smoke-' + uuid.uuid4().hex[:12]
    host, provider, volume = name + '-host', name + '-provider', name + '-data'
    docker('network', 'create', name)
    try:
        docker('volume', 'create', volume)
        docker('run', '-d', '--name', provider, '--network', name, '--network-alias', 'provider',
               '--entrypoint', PYTHON, image, '-I', '-u', '-c', PROVIDER)
        docker('run', '-d', '--name', host, '--network', name,
               '-p', '127.0.0.1::8080', '--mount', f'type=volume,source={volume},target=/srv/bootstrap-graph',
               '--security-opt', 'no-new-privileges:true', '-e', 'OPENAI_API_KEY=dummy-container-check',
               '-e', 'NO_PROXY=provider', image)
        url, token = connection(host)
        def api(route, body=None):
            headers = {'X-Bootstrap-Token': token, 'X-Bootstrap-Instance': quote(HOME, safe='')}
            data = None
            if body is not None:
                headers['Content-Type'] = 'application/json'
                data = json.dumps(body).encode()
            try:
                with urlopen(Request(url + 'api/' + route, data=data, headers=headers), timeout=10) as stream:
                    return json.load(stream)
            except HTTPError as error:
                raise AssertionError(f'{route}: {error.read().decode()}') from error
        wait_for(lambda: api('status'))
        api('create', {'parent': '/srv/bootstrap-graph/instances', 'name': 'trial'})
        config = api('config')
        assert config['values']['worker_user'] == 'bootstrap-worker'
        draft = api('config/preview', {'text': config['draft_text'], 'values': {
            'execution_protocol': 'native', 'model': 'container-fixture', 'base_url': 'http://provider:9000/v1',
            'reasoning_effort': None, 'limits.min_call_interval': 0}})['text']
        api('init', {'text': draft, 'digest': config['digest'], 'purpose': 'Check container continuity.'})
        assert api('status')['inputs_ready']
        assert api('state')['revision'] == 'starting graph'
        api('start', {})
        pending = wait_for(lambda: api('status')['pending'])
        api('answer', {'id': pending['id'], 'text': MARKER})
        wait_for(lambda: not api('status')['active'])
        status = api('status')
        assert status['result']['reason'] == 'model_requested_stop', status['result']
        assert any(item.get('text') == 'Preparing to save: ' + MARKER for item in status['conversation'])
        state = api('state')
        assert MARKER in state['graph']
        revision = state['revision']
        records = api('records')
        events = api('events?record=' + quote(records[0]['path'], safe=''))
        commits = [item for item in events if item['event'] == 'cycle_finished'
                   and item.get('cause') == 'graph_commit']
        assert len(commits) == 1, commits
        assert len([item for item in events if item['event'] == 'cycle_started']) == 2
        committed = next(item['result']['result'] for item in events
                         if item['event'] == 'tool_result'
                         and item.get('result', {}).get('result', {}).get('revision') == revision
                         and item['result']['result'].get('reason') == 'Save the human-supplied marker.')
        fresh = next(item['request']['input'] for item in events
                     if item['event'] == 'api_request' and item['cycle'] == 2)
        assert len(fresh) == 2 and fresh[0] == {'role': 'user', 'content': committed['graph']}
        assert json.loads(fresh[1]['content'])['revision'] == revision
        shell = next(item['result']['result'] for item in events
                     if item['event'] == 'tool_result' and 'stdout' in item.get('result', {}).get('result', {}))
        assert json.loads(shell['stdout'])['boundary'] == 'passed'
        if browser:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as playwright:
                launch = {'executable_path': shutil.which('google-chrome')} if shutil.which('google-chrome') else {}
                with playwright.chromium.launch(**launch) as chrome:
                    page = chrome.new_page(viewport={'width': 1440, 'height': 1000})
                    errors = []
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.goto(url)
                    page.frame_locator('#graph-frame').get_by_text('Process graph', exact=False).first.wait_for()
                    page.locator('#messages .bubble').filter(has_text='Preparing to save: ' + MARKER).wait_for()
                    if screenshot:
                        page.screenshot(path=screenshot)
                    assert not errors, errors
        print('PASS: GUI/API initialization, real worker permissions, commit-triggered fresh context, messaging, and completion')
        api('start', {})
        wait_for(lambda: api('status')['pending'])
        docker('stop', '--time', '120', host)
        assert json.loads(docker('inspect', host))[0]['State']['ExitCode'] == 0
        docker('start', host)
        url, token = connection(host, previous_token=token)
        api('select', {'home': HOME})
        assert api('state')['revision'] == revision
        assert docker('exec', '-u', '10001:10001', host, 'cat', HOME + '/work/counter.txt') == '2'
        paused = api('records')[0]
        assert paused['resumable'] and paused['status'] == 'paused', paused
        api('start', {'resume': paused['path']})
        wait_for(lambda: not api('status')['active'])
        assert api('status')['result']['reason'] == 'model_requested_stop'
        assert docker('exec', '-u', '10001:10001', host, 'cat', HOME + '/work/counter.txt') == '2'
        assert api('state')['revision'] == revision
        inspected = json.loads(docker('exec', host, PYTHON, '-I', '-m', 'bootstrap_graph',
                                      'inspect', '--home', HOME, '--json'))
        assert inspected['revision'] == revision
        print('PASS: graceful stop, durable graph/workspace, fresh server selection, and resume without tool replay')
    finally:
        docker('rm', '-f', host, provider, check=False)
        docker('volume', 'rm', volume, check=False)
        docker('network', 'rm', name, check=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', default='bootstrap-graph:local')
    parser.add_argument('--browser', action='store_true', help='Also check the GUI with optional Playwright')
    parser.add_argument('--screenshot', help='Optional screenshot path when --browser is enabled')
    arguments = parser.parse_args()
    run(arguments.image, arguments.browser, arguments.screenshot)
