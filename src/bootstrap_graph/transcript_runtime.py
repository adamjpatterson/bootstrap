"""Host services over an accumulating Turtle document; consolidate starts a cycle."""
import json
from pathlib import Path
import uuid

from .diagnostics import api_error_details
from .graph_exchange import ContextConflict, Exchange, RejectedProposal
from .graph_runtime import load_source_resume
from .messaging import message_text
from .retries import classify, retry_after
from .runtime import RuntimeServices
from .transcript_exchange import TranscriptExchange, UncertainExecution
from .turtle_transcript import append_source, comment_block, response_submission

POLICY = 'turtle_transcript_v1'
ACTIONS = ('shell', 'read_file', 'send_message', 'request_message')


def load_transcript_resume(directory, executor, model, local, base_url=None):
    return load_source_resume(directory, executor, model, local, base_url, policy=POLICY)


def command_arguments(command):
    action, body = command['action'], command['body']
    if action == 'shell':
        return {'command': body}
    if action == 'read_file':
        path = body.removesuffix('\n')
        if not path or '\n' in path:
            raise ValueError('read_file requires one literal path line')
        return {'path': path}
    if action in ('send_message', 'request_message'):
        arguments = {'message': message_text(body)}
        if action == 'send_message':
            arguments['reply_to'] = command.get('reply_to')
        return arguments
    raise ValueError('Unsupported transcript action')


class TranscriptRuntime(RuntimeServices):
    def __init__(self, *args, **kwargs):
        self.inbox_ack = kwargs.pop('inbox_ack', lambda identifiers: None)
        super().__init__(*args, **kwargs)
        self.cycle = 1
        self.state = None
        location = Path(self.instance_home) if self.instance_home else self.journal.directory
        self.exchange = TranscriptExchange(location/'.turtle-transcript', self.executor,
            actions=ACTIONS, execute=self.execute_command, validate_command=self.validate_command,
            on_warning=self.retention_warning)

    def retention_warning(self, revision, warning, transaction):
        self.journal.event('revision_retention_warning', durable=True, cycle=self.cycle,
                           revision=revision, warning=warning, transaction=transaction)

    def messages(self):
        return [{'role': 'user', 'content': self.state['graph']}] if self.state else []

    def checkpoint(self, **data):
        self.journal.checkpoint(execution_policy=POLICY, human_message_ids=sorted(self.human_message_ids),
                                saved_state=self.state, instructions=self.instructions, messages=self.messages(), **data)

    def validate_command(self, command):
        args = command_arguments(command)
        if command['action'] == 'send_message':
            ref = args['reply_to']
            if ref is not None and ref not in self.human_message_ids and not self.message_references.contains(ref):
                raise ValueError('reply-to must identify human input delivered to this instance')

    def execute_command(self, command, ticket):
        action = command['action'];arguments = command_arguments(command)
        self.journal.event('tool_requested', durable=True, cycle=self.cycle, source='turtle_transcript',
            tool={'name':action,'call_id':ticket,'arguments':json.dumps(arguments,ensure_ascii=False)})
        started = self.clock()
        try:
            if action == 'send_message':result = self.send_message(arguments,self.cycle,ticket)
            elif action == 'request_message':result = self.request_message(arguments,self.cycle,ticket)
            else:result = Exchange.execute_worker(self, {'action':action,'arguments':arguments})
        except Exception as error:
            self.journal.event('tool_result', durable=True, cycle=self.cycle, call_id=ticket,
                result={'ok':False,'error_type':type(error).__name__},duration_seconds=max(0,self.clock()-started))
            raise
        self.journal.event('tool_result',durable=True,cycle=self.cycle,call_id=ticket,
            result={'ok':True,'result':result},duration_seconds=max(0,self.clock()-started))
        return result

    def deliver_input(self):
        # Clear the durable backlog before accepting another bounded interface batch.
        # The actual GUI/API inbox uses peek/ack so a failed ledger write loses none.
        self.deliver_queued()
        incoming = self.inbox()
        self.exchange.queue_human(incoming)
        self.inbox_ack([item['id'] for item in incoming])
        self.deliver_queued()

    def deliver_queued(self):
        for incoming in self.exchange.load()['queued_human']:
            identifier = incoming['id']
            self.state = self.exchange.human_event(identifier, incoming['text'], incoming.get('reply_to'))
            self.remember_human_message(identifier)
            self.journal.event('human_message_delivered',durable=True,cycle=self.cycle,message_id=identifier,
                text=incoming['text'],reply_to=incoming.get('reply_to'))
            self.journal.event('graph_input_delivered',cycle=self.cycle,revision=self.state['revision'])
            self.journal.event('exchange_commit',durable=True,cycle=self.cycle,origin='Human',revision=self.state['revision'])

    def reject(self, text, error):
        # Quote the public proposal as inert data, so even an invalid proposal can
        # be understood on the next turn without breaking the Turtle document.
        explanation = 'NOT EXECUTED; no proposed changes saved. '+str(error)+'\nPublic proposal:\n'+text
        if '\r' in explanation or '\x00' in explanation:
            explanation = json.dumps(explanation,ensure_ascii=False)
        ticket = uuid.uuid4().hex
        source = append_source(self.state['graph'],comment_block('rejected',ticket,explanation))
        self.state = self.exchange.save(self.state, source, ticket+':rejection')
        self.journal.event('proposal_rejected',durable=True,cycle=self.cycle,error=str(error),
                           action_started=False,revision=self.state['revision'])
        self.journal.event('exchange_commit',durable=True,cycle=self.cycle,origin='rejection_receipt',revision=self.state['revision'])

    def pause(self, reason):
        try:self.state = self.executor.call('read_state')
        except Exception:self.state = None
        self.journal.event('paused',durable=True,reason=reason,cycle=self.cycle,calls=self.calls,total_tokens=self.total_tokens)
        self.checkpoint(status='paused',reason=reason,cycle=self.cycle,calls=self.calls)
        return {'status':'paused','reason':reason,'calls':self.calls,'cycles':self.cycle}

    def run(self, resume=None):
        if resume:
            if resume.get('execution_policy') != POLICY:raise ValueError('Resume protocol mismatch')
            self.instructions = resume['instructions']
        self.journal.event('started',execution_policy=POLICY)
        try:
            if resume and self.exchange.load().get('pending'):
                raise ContextConflict('A different pending transaction needs inspection or a fresh Start before Resume')
            if resume:
                for identifier in resume.get('human_message_ids',[]):self.remember_human_message(identifier)
            other=self.exchange.directory.parent/'.graph-exchange'/'ledger.json'
            if other.exists():
                ledger=json.loads(other.read_text())
                if ledger.get('pending') or ledger.get('human_pending'):
                    raise ContextConflict('Recover pending graph exchange before switching protocols')
            pending_before = self.exchange.load().get('pending')
            self.state, _ = self.exchange.recover()
            for identifier in self.exchange.load()['human']:self.remember_human_message(identifier)
            if pending_before and pending_before.get('human'):
                incoming = pending_before['human']
                self.journal.event('human_message_delivered',durable=True,cycle=1,
                    message_id=incoming['id'],text=incoming['text'],reply_to=incoming.get('reply_to'),recovered=True)
                self.journal.event('exchange_commit',durable=True,cycle=1,origin='Human',revision=self.state['revision'])
            if resume and any(resume['saved_state'].get(k)!=self.state.get(k) for k in ('revision','graph','base_iri')):
                raise ContextConflict('Source changed while starting resume')
        except UncertainExecution:return self.pause('exchange_uncertain')
        except Exception as error:
            self.journal.event('exchange_error',error_type=type(error).__name__)
            return self.pause('exchange_error')
        for cycle in range(1,self.limits.max_cycles+1):
            self.cycle=cycle
            self.journal.event('cycle_resumed' if resume and cycle==1 else 'cycle_started',cycle=cycle,
                               revision=self.state['revision'],graph=self.state['graph'])
            retries=0;retry_deadline=0
            for _ in range(self.limits.max_calls_per_cycle):
                if self.should_stop():return self.pause('operator_stop')
                if self.calls>=self.limits.max_calls:return self.pause('run_call_limit')
                deadline=max(retry_deadline,(self.last_call+self.limits.min_call_interval) if self.last_call is not None else 0)
                if deadline>self.clock():self.sleep(deadline-self.clock())
                if self.should_stop():return self.pause('operator_stop')
                if retries==0:
                    try:self.deliver_input()
                    except Exception as error:
                        self.journal.event('exchange_error',error_type=type(error).__name__)
                        return self.pause('input_delivery_error')
                request=self.model.prepare_request(self.instructions,self.messages(),[],self.limits.max_output_tokens)
                request.pop('tools',None);request.pop('parallel_tool_calls',None)
                size=len(json.dumps(request,ensure_ascii=False).encode())
                if size>self.limits.max_input_bytes:return self.pause('input_size_limit')
                self.calls+=1;self.last_call=self.clock()
                self.checkpoint(status='before_api',cycle=cycle,calls=self.calls)
                self.journal.event('api_request',durable=True,cycle=cycle,call=self.calls,input_bytes=size,request=request)
                try:response=self.model.respond_request(request)
                except Exception as error:
                    retryable,status=classify(error)
                    self.journal.event('api_error',cycle=cycle,call=self.calls,retryable=retryable,status_code=status,
                        error_type=type(error).__name__,**api_error_details(error,getattr(getattr(self.model,'client',None),'api_key',None)))
                    if retryable and retries<self.retry_policy.api_retries:
                        retries+=1
                        delay=self.retry_policy.delay(retries,self.random_value(),retry_after(error,self.wall_clock()))
                        retry_deadline=self.clock()+delay
                        self.journal.event('api_retry_scheduled',cycle=cycle,call=self.calls,retry=retries,delay_seconds=delay)
                        continue
                    return self.pause('api_error')
                retries=0;retry_deadline=0
                self.journal.event('api_response',durable=True,cycle=cycle,call=self.calls,response=response)
                self.total_tokens+=(response.get('usage') or {}).get('total_tokens',0)
                if response.get('status')!='completed':return self.pause('incomplete_response')
                text=''
                try:
                    try:text,commentary=response_submission(response)
                    except ValueError as error:raise RejectedProposal(str(error)) from error
                    ticket=uuid.uuid4().hex
                    self.journal.event('frame_submitted',durable=True,cycle=cycle,frame=text,
                                       execution=ticket,bound_revision=self.state['revision'])
                    self.state,directive=self.exchange.submit(text,self.state,ticket=ticket,commentary=commentary)
                except RejectedProposal as error:
                    try:self.reject(text,error)
                    except Exception:return self.pause('exchange_error')
                    continue
                except UncertainExecution:return self.pause('exchange_uncertain')
                except Exception as error:
                    self.journal.event('exchange_error',error_type=type(error).__name__)
                    return self.pause('exchange_conflict' if isinstance(error,ContextConflict) else 'exchange_error')
                self.journal.event('exchange_commit',durable=True,cycle=cycle,revision=self.state['revision'],directive=directive)
                self.checkpoint(status='between_calls',cycle=cycle,calls=self.calls)
                if directive=='consolidate':
                    self.journal.event('cycle_finished',durable=True,cycle=cycle,revision=self.state['revision'],
                        summary='Turtle transcript consolidated',continue_running=True,cause='consolidation')
                    break
                if directive in ('stop','wait'):
                    reason='model_requested_stop' if directive=='stop' else 'model_requested_wait'
                    self.journal.event('cycle_finished',durable=True,cycle=cycle,revision=self.state['revision'],
                        summary='Turtle transcript finished',continue_running=False,cause=directive)
                    self.journal.event('stopped',durable=True,reason=reason,calls=self.calls)
                    return {'status':'stopped' if directive=='stop' else 'waiting','reason':reason,'calls':self.calls,'cycles':cycle}
            else:return self.pause('cycle_call_limit')
        return self.pause('cycle_limit')
