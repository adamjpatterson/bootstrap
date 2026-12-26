"""Opt-in integrated Turtle transcript diagnostic; isolated Docker, scripted API."""
import argparse
import json
from urllib.parse import quote
from urllib.request import Request, urlopen
import uuid

from container_helpers import docker, connection, wait_for, PYTHON, HOME, MARKER, WORKER_CHECK


PROVIDER = r'''
import json, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from rdflib import Graph, Namespace
Q = Namespace('urn:bootstrap:')
CHECK = __CHECK__
class Handler(BaseHTTPRequestHandler):
 def log_message(self, *args): pass
 def do_POST(self):
  request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
  assert not request.get('tools') and 'parallel_tool_calls' not in request
  assert len(request['input']) == 1
  source = request['input'][0]['content']
  graph = Graph().parse(data=source, format='turtle')
  Graph().parse(data=request['instructions']+'\n'+source, format='turtle')
  if not graph.value(Q.Trial, Q.started):
   body = "python - <<'CHECK'\n"+CHECK+'\nCHECK\n'
   text = 'q:Trial q:started true .\n# command c1 shell boundary=END_C1\n'
   text += ''.join('# '+line+'\n' for line in body.splitlines())+'# END_C1\n'
  elif '# command c2 request_message' not in source and not graph.value(Q.Trial, Q.saved):
   assert 'boundary' in source and 'passed' in source
   text = '# command c2 request_message boundary=END_C2\n# Which marker should I save?\n# END_C2\n'
  elif not graph.value(Q.Trial, Q.saved):
   assert __MARKER__ in source
   text = 'q:Trial q:saved '+json.dumps(__MARKER__)+' .\n# consolidate\n'
  elif '# command c3 send_message' not in source:
   assert '# command c1 shell' not in source, 'Temporary command history survived consolidation'
   text = '# command c3 send_message boundary=END_C3\n# Saved: '+__MARKER__+'\n# END_C3\n'
  else:
   text = '# stop\n'
  value = {'id':'resp_'+uuid.uuid4().hex,'object':'response','created_at':0,'status':'completed',
   'model':'container-fixture','output':[{'type':'message','role':'assistant','status':'completed',
   'content':[{'type':'output_text','text':text,'annotations':[]}]}],
   'usage':{'input_tokens':0,'output_tokens':0,'total_tokens':0}}
  data=json.dumps(value).encode();self.send_response(200);self.send_header('Content-Type','application/json')
  self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
ThreadingHTTPServer(('0.0.0.0',9000),Handler).serve_forever()
'''.replace('__CHECK__', repr(WORKER_CHECK)).replace('__MARKER__', repr(MARKER))


def run(image, browser=False, screenshot=None):
    name = 'bootstrap-transcript-smoke-'+uuid.uuid4().hex[:10]
    host, provider, volume = name+'-host', name+'-provider', name+'-volume'
    docker('network', 'create', name)
    try:
        docker('volume', 'create', volume)
        docker('run', '-d', '--name', provider, '--network', name, '--network-alias', 'provider',
               '--entrypoint', PYTHON, image, '-I', '-u', '-c', PROVIDER)
        docker('run', '-d', '--name', host, '--network', name, '-p', '127.0.0.1::8080',
               '--mount', f'type=volume,source={volume},target=/srv/bootstrap-graph',
               '--security-opt', 'no-new-privileges:true', '-e', 'OPENAI_API_KEY=dummy-test',
               '-e', 'NO_PROXY=provider', image)
        url, token = connection(host)

        def api(route, body=None):
            headers = {'X-Bootstrap-Token': token, 'X-Bootstrap-Instance': quote(HOME, safe='')}
            data = None
            if body is not None:
                headers['Content-Type'] = 'application/json'
                data = json.dumps(body).encode()
            with urlopen(Request(url+'api/'+route, data=data, headers=headers), timeout=15) as stream:
                return json.load(stream)

        api('create', {'parent': '/srv/bootstrap-graph/instances', 'name': 'trial'})
        config = api('config')
        assert config['values']['execution_protocol'] == 'turtle_transcript'
        draft = api('config/preview', {'text': config['draft_text'], 'values': {
            'model': 'container-fixture',
            'base_url': 'http://provider:9000/v1', 'reasoning_effort': None,
            'limits.min_call_interval': 0, 'limits.max_calls': 2, 'limits.max_cycles': 8}})['text']
        api('init', {'text': draft, 'digest': config['digest'], 'purpose': 'Test transcript integration.'})
        assert api('config')['ready']
        api('message', {'text': 'Human input carried by Turtle.'})
        api('start', {})
        pending = wait_for(lambda: api('status')['pending'])
        api('answer', {'id': pending['id'], 'text': MARKER})
        wait_for(lambda: not api('status')['active'])
        assert api('status')['result']['reason'] == 'run_call_limit'
        paused = api('records')[0]
        assert paused['resumable'] and paused['execution_policy'] == 'turtle_transcript_v1'
        # Restart the server too, so this checks durable continuation rather than memory.
        docker('stop', '--time', '120', host)
        docker('start', host)
        url, token = connection(host, previous_token=token)
        api('select', {'home': HOME})
        api('start', {'resume': paused['path']})
        wait_for(lambda: not api('status')['active'])
        assert api('status')['result']['reason'] == 'run_call_limit'
        api('start', {'resume': api('records')[0]['path']})
        wait_for(lambda: not api('status')['active'])
        status = api('status')
        assert status['result']['reason'] == 'model_requested_stop', status['result']
        assert any(m.get('text') == 'Saved: '+MARKER+'\n' for m in status['conversation'])
        assert MARKER in api('state')['graph']
        assert docker('exec', '-u', '10001:10001', host, 'cat', HOME+'/work/counter.txt') == '1'
        if browser:
            import shutil
            from playwright.sync_api import sync_playwright
            with sync_playwright() as playwright:
                executable = shutil.which('google-chrome') or shutil.which('chromium')
                with playwright.chromium.launch(**({'executable_path': executable} if executable else {})) as chrome:
                    page = chrome.new_page(viewport={'width': 1440, 'height': 1000})
                    errors = []
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.goto(url)
                    page.frame_locator('#graph-frame').get_by_text('Process graph', exact=False).first.wait_for()
                    page.locator('#messages .bubble').filter(has_text='Saved: '+MARKER).wait_for()
                    for tab in ('Configuration', 'Activity', 'Graph'):
                        page.get_by_role('button', name=tab, exact=True).click()
                    page.frame_locator('#graph-frame').get_by_text('Process graph', exact=False).first.wait_for()
                    if screenshot:
                        page.screenshot(path=screenshot)
                    assert not errors, errors
        print('PASS: transcript initialization, worker boundary, human exchange, consolidation, server restart, and resume without replay')
    finally:
        docker('rm', '-f', host, provider, check=False)
        docker('volume', 'rm', volume, check=False)
        docker('network', 'rm', name, check=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True)
    parser.add_argument('--browser', action='store_true')
    parser.add_argument('--screenshot')
    args = parser.parse_args()
    run(args.image, args.browser, args.screenshot)
