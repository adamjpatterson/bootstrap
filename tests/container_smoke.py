"""Opt-in Docker graph-exchange diagnostic; scripted provider, no paid calls."""
import argparse
import json
from urllib.parse import quote
from urllib.request import Request,urlopen
import uuid
from container_helpers import docker,connection,wait_for,PYTHON,HOME,MARKER,WORKER_CHECK

PROVIDER=r'''
import json,uuid
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from rdflib import Graph,Namespace
Q=Namespace('urn:bootstrap:');X=Namespace('urn:bootstrap:exchange:')
WORKER_CHECK=__CHECK__
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_POST(self):
  request=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
  assert not request.get('tools') and 'parallel_tool_calls' not in request
  assert len(request['input'])==2,'Previous transcript survived a graph round'
  graph=Graph().parse(data=request['input'][0]['content'],format='turtle')
  step=int(graph.value(Q.ContainerTrial,Q.step) or 0)
  extra='';body='';action=None
  if step==0:
   step=1;action='shell';body="python - <<'WORKER_CHECK'\n"+WORKER_CHECK+'\nWORKER_CHECK'
  elif step==1:
   step=2;action='request_message';body='Which marker should I save?'
  elif step==2:
   status=str(graph.value(Q.ContainerResult,X.messageStatus))
   if status=='answered':
    answer=str(graph.value(Q.ContainerResult,X.answer));identifier=str(graph.value(Q.ContainerResult,X.messageId))
    step=3;action='send_message';body='Saved: '+answer
    extra='x:Round x:replyTo '+json.dumps(identifier)+' .\nq:ContainerTrial q:marker '+json.dumps(answer)+' .\n'
   else:
    assert status=='unavailable',status
    step=3
  directive='execute' if action else 'stop'
  text='Edit: set\nq:ContainerTrial q:step '+str(step)+' .\nx:Round x:directive x:'+directive
  if action:text+=' ; x:action '+json.dumps(action)+' ; x:result q:ContainerResult'
  text+=' .\n'+extra+'---BOOTSTRAP-BODY---\n'+body
  identifier=uuid.uuid4().hex
  value={'id':'resp_'+identifier,'object':'response','created_at':0,'status':'completed',
   'model':'container-fixture','output':[{'type':'message','id':'msg_'+identifier,'role':'assistant',
   'status':'completed','content':[{'type':'output_text','text':text,'annotations':[]}]}],
   'usage':{'input_tokens':0,'output_tokens':0,'total_tokens':0}}
  data=json.dumps(value).encode();self.send_response(200);self.send_header('Content-Type','application/json')
  self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
ThreadingHTTPServer(('0.0.0.0',9000),Handler).serve_forever()
'''.replace('__CHECK__',repr(WORKER_CHECK))

def run(image,browser=False,screenshot=None):
 name='bootstrap-graph-smoke-'+uuid.uuid4().hex[:10]
 host,provider,volume=name+'-host',name+'-provider',name+'-volume'
 docker('network','create',name)
 try:
  docker('volume','create',volume)
  docker('run','-d','--name',provider,'--network',name,'--network-alias','provider',
         '--entrypoint',PYTHON,image,'-I','-u','-c',PROVIDER)
  docker('run','-d','--name',host,'--network',name,'-p','127.0.0.1::8080',
         '--mount',f'type=volume,source={volume},target=/srv/bootstrap-graph',
         '--security-opt','no-new-privileges:true','-e','OPENAI_API_KEY=dummy-container-check',
         '-e','NO_PROXY=provider',image)
  url,token=connection(host)
  home=HOME
  def api(route,body=None):
   headers={'X-Bootstrap-Token':token,'X-Bootstrap-Instance':quote(home,safe='')}
   data=None
   if body is not None:headers['Content-Type']='application/json';data=json.dumps(body).encode()
   with urlopen(Request(url+'api/'+route,data=data,headers=headers),timeout=15) as stream:return json.load(stream)
  def initialize(name):
   api('create',{'parent':'/srv/bootstrap-graph/instances','name':name})
   config=api('config');assert config['values']['execution_protocol']=='turtle_transcript'
   draft=api('config/preview',{'text':config['draft_text'],'values':{
      'execution_protocol':'graph','model':'container-fixture','base_url':'http://provider:9000/v1','reasoning_effort':None,
      'limits.min_call_interval':0,'limits.max_calls':2,'limits.max_cycles':8}})['text']
   api('init',{'text':draft,'digest':config['digest'],'purpose':'Test graph exchange with the human.'})
  initialize('trial')
  queued=api('message',{'text':'Human input carried by the graph.'})
  api('start',{})
  pending=wait_for(lambda:api('status')['pending'])
  api('answer',{'id':pending['id'],'text':MARKER})
  wait_for(lambda:not api('status')['active'])
  status=api('status');assert status['result']['reason']=='run_call_limit',status['result']
  records=api('records');assert records[0]['resumable']
  api('start',{'resume':records[0]['path']})
  wait_for(lambda:not api('status')['active'])
  status=api('status');assert status['result']['reason']=='model_requested_stop',status['result']
  assert any(m.get('text')=='Saved: '+MARKER for m in status['conversation'])
  state=api('state');assert MARKER in state['graph'] and 'Human input carried by the graph.' in state['graph']
  assert docker('exec','-u','10001:10001',host,'cat',HOME+'/work/counter.txt')=='1'
  if browser:
   import shutil
   from playwright.sync_api import sync_playwright
   with sync_playwright() as playwright:
    launch={'executable_path':shutil.which('google-chrome') or shutil.which('chromium')} if shutil.which('google-chrome') or shutil.which('chromium') else {}
    with playwright.chromium.launch(**launch) as chrome:
     page=chrome.new_page(viewport={'width':1440,'height':1000});errors=[]
     page.on('pageerror',lambda error:errors.append(str(error)));page.goto(url)
     page.frame_locator('#graph-frame').get_by_text('Process graph',exact=False).first.wait_for()
     page.locator('#messages .bubble').filter(has_text='Saved: '+MARKER).wait_for()
     page.get_by_role('button',name='Configuration',exact=True).click()
     page.locator('#config-fields').wait_for()
     assert page.locator('#setting-reflection_roles').count()==0
     assert page.locator('#start').is_enabled()
     assert page.locator('#stop').is_disabled() and page.locator('#resume').is_disabled()
     page.get_by_role('button',name='Activity',exact=True).click()
     page.get_by_role('button',name='Graph',exact=True).click()
     page.frame_locator('#graph-frame').get_by_text('Process graph',exact=False).first.wait_for()
     if screenshot:page.screenshot(path=screenshot)
     assert not errors,errors
  print('PASS: explicit compatibility graph protocol, queued input, real worker boundary, graph-only handoff, request/reply/send, and resume without replay')
  home='/srv/bootstrap-graph/instances/pause'
  initialize('pause');api('start',{})
  wait_for(lambda:api('status')['pending'])
  api('stop',{})
  wait_for(lambda:not api('status')['active'])
  assert api('status')['result']['reason']=='operator_stop'
  assert 'unavailable' in api('state')['graph']
  paused=api('records')[0];assert paused['resumable']
  docker('stop','--time','120',host);assert json.loads(docker('inspect',host))[0]['State']['ExitCode']==0
  docker('start',host);url,token=connection(host,previous_token=token)
  api('select',{'home':home});api('start',{'resume':paused['path']})
  wait_for(lambda:not api('status')['active'])
  assert api('status')['result']['reason']=='model_requested_stop'
  assert docker('exec','-u','10001:10001',host,'cat',home+'/work/counter.txt')=='1'
  print('PASS: Pause during a question, durable unavailable result, server restart, and safe Resume')
 finally:
  docker('rm','-f',host,provider,check=False);docker('volume','rm',volume,check=False);docker('network','rm',name,check=False)

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--image',default='bootstrap-graph:graph-exchange-review')
 parser.add_argument('--browser',action='store_true');parser.add_argument('--screenshot')
 args=parser.parse_args();run(args.image,args.browser,args.screenshot)
