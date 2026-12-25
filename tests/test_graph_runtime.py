"""Graph-mode messaging, fresh context, bounded calls and safe continuation."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import httpx
from openai import APIConnectionError
from rdflib import Graph,URIRef
from bootstrap_graph.endpoints import resolve_base_url
from bootstrap_graph.graph_exchange import X
from bootstrap_graph.graph_runtime import GraphRuntime,load_graph_resume
from bootstrap_graph.runtime import Journal,Limits,OpenAIModel
from bootstrap_graph.retries import RetryPolicy
from test_graph_candidate import Worker,SEED


def frame(action=None,body='',extra='',directive=None):
    directive=directive or ('execute' if action else 'stop')
    fields=f'x:Round x:directive x:{directive}'
    if action:fields+=f' ; x:action "{action}" ; x:result <urn:result:current>'
    return 'Edit: set\n@prefix x: <urn:bootstrap:exchange:> .\n'+fields+' .\n'+extra+'\n---BOOTSTRAP-BODY---\n'+body

def response(text):
    return {'status':'completed','output':[{'type':'message','role':'assistant','content':[{'type':'output_text','text':text}]}],'usage':{'total_tokens':1}}

class Model:
    model='test-model'
    reasoning_effort=None
    prepare_request=OpenAIModel.prepare_request
    def __init__(self,outputs):self.outputs=iter(outputs);self.requests=[]
    def respond_request(self,request):
        self.requests.append(copy.deepcopy(request));value=next(self.outputs)
        if isinstance(value,Exception):raise value
        return value(request) if callable(value) else response(value)

class GraphRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name);self.worker=Worker(self.home);self.number=0
    def build(self,outputs,limits=None,**kwargs):
        self.number+=1;journal=Journal(self.home/'records'/str(self.number));journal.start(self.home)
        journal.event('configuration',model='test-model',base_url=resolve_base_url(),local=True,worker_user=None)
        model=Model(outputs)
        runtime=GraphRuntime(model,self.worker,'Fixed graph contract',journal,
             limits or Limits(max_cycles=16,max_calls=20,min_call_interval=0,max_input_bytes=1000000),
             instance_home=self.home,emit=lambda _:None,**kwargs)
        return runtime,model,journal
    def graph(self):return Graph().parse(data=self.worker.call('read_state')['graph'],format='turtle')
    def test_one_action_then_fresh_graph_without_native_tools(self):
        rt,model,_=self.build([frame('shell','printf exact'),frame()]);result=rt.run()
        self.assertEqual(result['reason'],'model_requested_stop');self.assertEqual(len(self.worker.calls),1)
        self.assertEqual(len(model.requests[1]['input']),2)
        self.assertIn('printf exact',model.requests[1]['input'][0]['content'])
        self.assertNotIn('tools',model.requests[0]);self.assertNotIn('parallel_tool_calls',model.requests[0])
        self.assertTrue(all(i['role']=='user' for i in model.requests[1]['input']))
    def test_request_reply_send_and_continue_across_three_contexts(self):
        sent=[];human='a'*32
        def after_question(request):
            g=Graph().parse(data=request['input'][0]['content'],format='turtle')
            self.assertEqual(str(g.value(URIRef('urn:result:current'),X.answer)),'Answer')
            self.assertEqual(str(g.value(URIRef('urn:result:current'),X.messageId)),human)
            return response(frame('send_message','Received your answer.',f'x:Round x:replyTo "{human}" .'))
        rt,model,journal=self.build([frame('request_message','Question?'),after_question,frame()],
             request=lambda *args:{'status':'answered','answer':'Answer','message_id':human},send=sent.append)
        result=rt.run();self.assertEqual(result['calls'],3);self.assertEqual(sent,['Received your answer.'])
        self.assertEqual(len(model.requests[2]['input']),2)
        events=[json.loads(v) for v in journal.path.read_text().splitlines()]
        self.assertEqual(sum(e['event']=='message_sent' for e in events),1)
        self.assertEqual(str(self.graph().value(URIRef('urn:result:current'),X.replyTo)),human)
    def test_invalid_reply_is_rejected_before_save_or_send(self):
        sent=[];initial=self.worker.call('read_state')['revision']
        def corrected(request):
            self.assertEqual(self.worker.call('read_state')['revision'],initial)
            return response(frame())
        rt,_,j=self.build([frame('send_message','Invalid reply.',f'x:Round x:replyTo "{"b"*32}" .'),corrected],send=sent.append)
        self.assertEqual(rt.run()['reason'],'model_requested_stop');self.assertEqual(sent,[])
        self.assertIn('proposal_rejected',j.path.read_text())
    def test_queued_message_is_in_graph_before_first_request(self):
        inbox=[{'id':'c'*32,'text':'A new inquiry.'}]
        rt,model,_=self.build([frame()],inbox=lambda:[inbox.pop()] if inbox else [])
        rt.run();text=model.requests[0]['input'][0]['content']
        self.assertIn('A new inquiry.',text);self.assertIn('c'*32,text);self.assertEqual(len(model.requests[0]['input']),2)
    def test_model_can_prune_delivered_human_content(self):
        inbox=[{'id':'d'*32,'text':'A removable message.'}]
        replacement='Edit: replace\n'+SEED+'\n@prefix x: <urn:bootstrap:exchange:> . x:Round x:directive x:execute ; x:action "shell" ; x:result <urn:r> .\n---BOOTSTRAP-BODY---\nprintf done'
        rt,model,_=self.build([replacement,frame()],inbox=lambda:[inbox.pop()] if inbox else [])
        rt.run();self.assertNotIn('A removable message.',model.requests[1]['input'][0]['content'])
    def test_resume_after_call_limit_does_not_repeat_action(self):
        rt,_,j=self.build([frame('shell','once')],Limits(max_cycles=8,max_calls=1,min_call_interval=0))
        self.assertEqual(rt.run()['reason'],'run_call_limit')
        saved=load_graph_resume(j.directory,self.worker,'test-model',True)
        rt,model,_=self.build([frame()]);self.assertEqual(rt.run(saved)['reason'],'model_requested_stop')
        self.assertEqual(len(self.worker.calls),1);self.assertEqual(len(model.requests[0]['input']),2)
    def test_resume_rejects_changed_graph(self):
        rt,_,j=self.build([frame('shell','once')],Limits(max_cycles=8,max_calls=1,min_call_interval=0));rt.run()
        state=self.worker.call('read_state')
        self.worker.call('update_state',{'expected_revision':state['revision'],'graph_turtle':SEED,'reason':'outside change'})
        with self.assertRaises(ValueError):load_graph_resume(j.directory,self.worker,'test-model',True)
    def test_pause_while_waiting_preserves_unavailable_result(self):
        stopped=[False]
        def request(*args):stopped[0]=True;return {'status':'unavailable','answer':None}
        rt,model,j=self.build([frame('request_message','Question?')],request=request,should_stop=lambda:stopped[0])
        self.assertEqual(rt.run()['reason'],'operator_stop');self.assertEqual(len(model.requests),1)
        self.assertEqual(str(self.graph().value(URIRef('urn:result:current'),X.messageStatus)),'unavailable')
        saved=load_graph_resume(j.directory,self.worker,'test-model',True)
        rt,_,_=self.build([frame()]);self.assertEqual(rt.run(saved)['reason'],'model_requested_stop')
    def test_retry_keeps_payload_and_does_not_redeliver_input(self):
        inbox_calls=[]
        def inbox():inbox_calls.append(1);return []
        rt,model,_=self.build([APIConnectionError(request=httpx.Request('POST','https://example.test')),frame()],inbox=inbox,
             retry_policy=RetryPolicy(api_retries=1),clock=lambda:0,sleep=lambda _:None)
        self.assertEqual(rt.run()['calls'],2);self.assertEqual(model.requests[0],model.requests[1]);self.assertEqual(len(inbox_calls),1)
    def test_input_limit_before_api(self):
        rt,model,_=self.build([],Limits(max_input_bytes=1));self.assertEqual(rt.run()['reason'],'input_size_limit');self.assertEqual(model.requests,[])
    def test_cycle_limit_is_resumable_from_fresh_context(self):
        rt,_,j=self.build([frame('shell','once')],Limits(max_cycles=1,min_call_interval=0))
        self.assertEqual(rt.run()['reason'],'cycle_limit')
        saved=load_graph_resume(j.directory,self.worker,'test-model',True)
        self.assertEqual(len(saved['messages']),2)
    def test_claimed_action_is_not_repeated_after_crash(self):
        rt,_,_=self.build([frame('shell','once')])
        def crash(phase):
            if phase=='after_execution':raise KeyboardInterrupt()
        rt.exchange.fault=crash
        with self.assertRaises(KeyboardInterrupt):rt.run()
        rt,model,_=self.build([]);self.assertEqual(rt.run()['reason'],'exchange_uncertain')
        self.assertEqual(len(self.worker.calls),1);self.assertEqual(model.requests,[])
    def test_lost_result_ack_is_recovered_on_next_start(self):
        original=self.worker.call;updates=[]
        def call(action,args=None):
            if action=='update_state':
                updates.append(1)
                if len(updates)==2:self.worker.ack_failure=True
            return original(action,args)
        self.worker.call=call
        rt,_,_=self.build([frame('shell','once')]);self.assertEqual(rt.run()['reason'],'exchange_error')
        rt,_,_=self.build([frame()]);self.assertEqual(rt.run()['reason'],'model_requested_stop');self.assertEqual(len(self.worker.calls),1)
    def test_human_input_ack_loss_is_recovered_without_reinsertion(self):
        inbox=[{'id':'e'*32,'text':'Recover this input.'}];self.worker.ack_failure=True
        rt,model,_=self.build([],inbox=lambda:[inbox.pop()] if inbox else [])
        self.assertEqual(rt.run()['reason'],'input_delivery_error');self.assertEqual(model.requests,[])
        rt,model,_=self.build([frame()]);self.assertEqual(rt.run()['reason'],'model_requested_stop')
        self.assertIn('Recover this input.',model.requests[0]['input'][0]['content'])
    def test_wait_is_a_terminal_result_not_a_busy_loop(self):
        rt,model,_=self.build([frame(directive='wait')]);result=rt.run()
        self.assertEqual(result['status'],'waiting');self.assertEqual(len(model.requests),1)

if __name__=='__main__':unittest.main()
