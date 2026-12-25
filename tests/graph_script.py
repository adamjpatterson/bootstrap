"""Explicit graph-frame fixtures for shared CLI/Operator tests (no protocol conversion)."""
import copy
import json
from bootstrap_graph.runtime import OpenAIModel
from test_graph_runtime import frame

class RequestModel:
    model='test-model'
    reasoning_effort=None
    prepare_request=OpenAIModel.prepare_request
    def respond_request(self, request):
        return self.respond(request['instructions'],request['input'],[],request['max_output_tokens'])

class ScriptedModel(RequestModel):
    def __init__(self,responses):
        self.responses=iter(responses); self.requests=[]
    def respond(self,instructions,messages,tools,max_output_tokens):
        self.requests.append(copy.deepcopy(messages))
        result=next(self.responses)
        if isinstance(result,Exception): raise result
        return result

def message(text):
    return {'type':'message','role':'assistant','content':[{'type':'output_text','text':text}]}

def response(*output,status='completed'):
    return {'status':status,'output':list(output),'usage':{'total_tokens':17}}

def finish(continue_running=True):
    return message(frame(directive='continue' if continue_running else 'stop'))

def tool(name,args,identifier=None):
    """Construct an explicit graph submission for an Operator fixture action."""
    if name=='read_state': return finish(True) # Snapshot is already in the input.
    if name=='update_state':
        if args.get('graph_turtle'):
            return message('Edit: replace\n@prefix x: <urn:bootstrap:exchange:> .\n'+args['graph_turtle']+'\nx:Round x:directive x:continue .\n---BOOTSTRAP-BODY---\n')
        remove=args.get('remove_turtle')
        add=args.get('add_turtle') or '<urn:fixture:edit> <urn:fixture:value> "retained" .'
        if remove:
            return message('Edit: patch\n@prefix x: <urn:bootstrap:exchange:> .\n'+remove+'\n---BOOTSTRAP-ADD---\n'+add+'\nx:Round x:directive x:continue .\n---BOOTSTRAP-BODY---\n')
        return message(frame(extra=add,directive='continue'))
    if name=='shell': return message(frame('shell',args['command']))
    if name in ('request_message','ask_human'):
        return message(frame('request_message',args.get('message',args.get('question'))))
    if name=='send_message':
        extra='x:Round x:replyTo '+json.dumps(args['reply_to'])+' .' if args.get('reply_to') else ''
        return message(frame('send_message',args['message'],extra))
    raise AssertionError('No graph fixture for '+name)

# Worker fixture used only by shared boundary tests.
def MemoryExecutor():
    from test_runtime import MemoryExecutor as WorkerFixture
    return WorkerFixture()
