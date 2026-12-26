"""Model-authored graph frames with one result-bearing action per fresh context."""
import copy
import json
from pathlib import Path
import uuid

from .diagnostics import api_error_details
from .endpoints import normalize_base_url, resolve_base_url
from .graph_exchange import ContextConflict, DATA_ERRORS, Exchange, RejectedProposal, fresh_input, materialize
from .graph_frame import parse_frame, response_text
from .messaging import message_text, valid_id
from .retries import classify, retry_after
from .runtime import RuntimeServices

POLICY = "graph_exchange_v1"
SAFE_PAUSES = {"operator_stop", "run_call_limit", "cycle_call_limit", "cycle_limit", "input_size_limit", "api_error"}


def load_graph_resume(directory, executor, model, local, base_url=None):
    return load_source_resume(directory, executor, model, local, base_url, policy=POLICY)


def load_source_resume(directory, executor, model, local, base_url=None, *, policy):
    directory = Path(directory).absolute()
    value = json.loads((directory / "checkpoint.json").read_text(encoding="utf-8"))
    if not isinstance(value, dict) or value.get("state_format") != 2 or value.get("execution_policy") != policy or value.get("status") != "paused" or value.get("reason") not in SAFE_PAUSES:
        raise ValueError("This graph-exchange pause requires inspection rather than automatic resume")
    if not isinstance(value.get("messages"), list) or not value["messages"] or not isinstance(value.get("instructions"), str) or not value["instructions"].strip():
        raise ValueError("Incomplete graph-exchange checkpoint")
    identifiers = value.get("human_message_ids", [])
    if not isinstance(identifiers, list) or not all(valid_id(item) for item in identifiers):
        raise ValueError("Invalid human message IDs in graph-exchange checkpoint")
    configuration = None
    for line in (directory / "events.jsonl").read_text(encoding="utf-8").split("\n"):
        if not line:
            continue
        event = json.loads(line)
        if not isinstance(event, dict):
            raise ValueError("Invalid event in graph-exchange record")
        if event.get("event") == "configuration":
            configuration = event
    if not configuration or configuration.get("model") != model or configuration.get("local") != local:
        raise ValueError("Resume requires the same model and execution mode")
    if configuration.get("worker_user") != getattr(executor, "worker_user", None):
        raise ValueError("Resume requires the same worker identity")
    if configuration.get("base_url") is None or normalize_base_url(configuration["base_url"]) != resolve_base_url(base_url):
        raise ValueError("Resume requires the same recorded API endpoint")
    state = executor.call("read_state")
    if not all(isinstance(item, dict) for item in value["messages"]):
        raise ValueError("Invalid graph-exchange checkpoint messages")
    if value['messages'][0].get('role') != 'user' or value['messages'][0].get('content') != state['graph']:
        raise ValueError('Resume conversation does not describe the saved graph')
    if not isinstance(value.get("saved_state"), dict) or any(value["saved_state"].get(k) != state.get(k) for k in ("revision", "graph", "base_iri")):
        raise ValueError("The saved graph changed after this pause; start fresh instead")
    if any(item.get("type") in {"function_call", "function_call_output"} for item in value["messages"]):
        raise ValueError("Native tool transcripts cannot be resumed as graph exchange")
    return {**value, "source": str(directory), "saved_state": state}


class GraphRuntime(RuntimeServices):
    """Use existing provider, human interface, limits and worker identity boundaries."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.tools = []
        location = Path(self.instance_home) if self.instance_home else self.journal.directory
        self.exchange = Exchange(location / ".graph-exchange", self.executor, self.journal,
                                 stable=True, action_handler=self.execute_action,
                                 validate_action=self.validate_action, compact=True)
        self.state = None
        self.cycle = 0

    def checkpoint(self, **data):
        self.journal.checkpoint(execution_policy=POLICY, human_message_ids=sorted(self.human_message_ids),
                                saved_state=self.state, **data)

    def validate_action(self, request):
        if request['action'] == 'send_message':
            reference = request['arguments']['reply_to']
            if reference is not None and reference not in self.human_message_ids and not self.message_references.contains(reference):
                raise ValueError('replyTo must identify human input delivered to this instance')

    def execute_action(self, request, ticket):
        action, args = request['action'], request['arguments']
        descriptor = {'name': action, 'call_id': ticket, 'arguments': json.dumps(args, ensure_ascii=False)}
        self.journal.event('tool_requested', durable=True, cycle=self.cycle, tool=descriptor, source='graph')
        started = self.clock()
        try:
            if action == 'send_message':
                result = self.send_message(args, self.cycle, ticket)
            elif action == 'request_message':
                result = self.request_message(args, self.cycle, ticket)
            else:
                result = self.exchange.execute_worker(request)
        except Exception as error:
            self.journal.event('tool_result', durable=True, cycle=self.cycle, call_id=ticket,
                               result={'ok': False, 'error': str(error)}, duration_seconds=max(0, self.clock()-started))
            raise
        self.journal.event('tool_result', durable=True, cycle=self.cycle, call_id=ticket,
                           result={'ok': True, 'result': result}, duration_seconds=max(0, self.clock()-started))
        return result

    def pause(self, reason, cycle, messages):
        prior_state = self.state
        try:
            self.state = self.executor.call('read_state')
            if reason in SAFE_PAUSES and prior_state is not None and any(prior_state.get(k) != self.state.get(k) for k in ('revision', 'graph')):
                messages = fresh_input(self.state, True)
        except Exception:
            self.state = None
        self.journal.event('paused', durable=True, reason=reason, cycle=cycle, calls=self.calls,
                           total_tokens=self.total_tokens)
        self.checkpoint(status='paused', reason=reason, cycle=cycle, calls=self.calls,
                        messages=messages, instructions=self.instructions)
        return {'status': 'paused', 'reason': reason, 'calls': self.calls, 'cycles': cycle}

    def deliver_input(self):
        changed = False
        for incoming in self.inbox():
            identifier, text = incoming['id'], message_text(incoming['text'], allow_empty=True)
            if not valid_id(identifier):
                raise ValueError('Invalid incoming human message ID')
            self.state = self.exchange.human_event(identifier, text, incoming.get('reply_to'))
            self.remember_human_message(identifier)
            self.journal.event('human_message_delivered', durable=True, cycle=self.cycle,
                               message_id=identifier, text=text, reply_to=incoming.get('reply_to'))
            changed = True
        return changed

    def reject(self, response, messages, cycle, error):
        self.journal.event('proposal_rejected', durable=True, cycle=cycle, error=str(error))
        messages.extend(response.get('output', []))
        messages.append({'role': 'user', 'content': json.dumps({'origin': 'Host', 'code': 'proposal_rejected',
                         'error': str(error), 'state_unchanged': True, 'action_started': False})})

    def run(self, resume=None):
        if resume is not None:
            if resume.get('execution_policy') != POLICY:
                raise ValueError('Cannot resume native tools as graph exchange')
            self.instructions = resume['instructions']
            for identifier in resume.get('human_message_ids', []):
                self.remember_human_message(identifier)
        self.journal.event('started', execution_policy=POLICY)
        try:
            other = self.exchange.directory.parent / '.turtle-transcript' / 'ledger.json'
            if other.exists():
                other_ledger = json.loads(other.read_text())
                if other_ledger.get('pending') or other_ledger.get('queued_human'):
                    raise ValueError('Recover the pending Turtle transcript work before switching protocols')
            ledger = self.exchange.load()
            binding = {'worker_user': getattr(self.executor, 'worker_user', None),
                       'workspace': str(self.executor.workspace),
                       'state_dir': str(self.executor.state_dir)}
            if (ledger.get('pending') or ledger.get('human_pending')) and ledger.get('execution_identity') != binding:
                raise ValueError('Pending graph exchange belongs to a different execution identity')
            ledger['execution_identity'] = binding
            self.exchange.persist(ledger)
            pending_human = ledger.get('human_pending')
            self.state, recovered = self.exchange.recover()
            fresh_input(self.state, True)  # Validate pending focus before entering the request loop.
            if pending_human:
                self.remember_human_message(pending_human['identifier'])
                self.journal.event('human_message_delivered', durable=True, cycle=1,
                                   message_id=pending_human['identifier'], text=pending_human['message'])
            if recovered == 'uncertain':
                return self.pause('exchange_uncertain', 1, fresh_input(self.state, True))
        except Exception as error:
            self.journal.event('exchange_error', error_type=type(error).__name__)
            return self.pause('exchange_error', 1, [])
        for cycle in range(1, self.limits.max_cycles + 1):
            self.cycle = cycle
            if resume is not None and cycle == 1:
                if any(resume['saved_state'].get(k) != self.state.get(k) for k in ('revision', 'graph')):
                    raise ValueError('Graph changed while starting resume')
                messages = copy.deepcopy(resume['messages'])
                self.journal.event('cycle_resumed', cycle=cycle, source=resume['source'],
                                   revision=self.state['revision'], graph=self.state['graph'])
            else:
                messages = fresh_input(self.state, True)
                self.journal.event('cycle_started', cycle=cycle, revision=self.state['revision'], graph=self.state['graph'])
            retries, retry_deadline = 0, 0
            for step in range(self.limits.max_calls_per_cycle):
                if self.should_stop():
                    return self.pause('operator_stop', cycle, messages)
                if self.calls >= self.limits.max_calls:
                    return self.pause('run_call_limit', cycle, messages)
                deadline = max(retry_deadline, (self.last_call + self.limits.min_call_interval) if self.last_call is not None else 0)
                if deadline > self.clock():
                    self.sleep(deadline-self.clock())
                if self.should_stop():
                    return self.pause('operator_stop', cycle, messages)
                if retries == 0:
                    try:
                        if self.deliver_input():
                            messages = fresh_input(self.state, True)
                            self.journal.event('graph_input_delivered', cycle=cycle, revision=self.state['revision'])
                    except Exception as error:
                        self.journal.event('exchange_error', error_type=type(error).__name__)
                        return self.pause('input_delivery_error', cycle, messages)
                request = self.model.prepare_request(self.instructions, messages, [], self.limits.max_output_tokens)
                request.pop('tools', None)
                request.pop('parallel_tool_calls', None)
                size = len(json.dumps(request, ensure_ascii=False).encode('utf-8'))
                if size > self.limits.max_input_bytes:
                    return self.pause('input_size_limit', cycle, messages)
                self.calls += 1
                self.last_call = self.clock()
                self.checkpoint(status='before_api', cycle=cycle, calls=self.calls,
                                messages=messages, instructions=self.instructions)
                self.journal.event('api_request', durable=True, cycle=cycle, call=self.calls, input_bytes=size, request=request)
                try:
                    response = self.model.respond_request(request)
                except Exception as error:
                    retryable, status = classify(error)
                    self.journal.event('api_error', cycle=cycle, call=self.calls, retryable=retryable,
                                       error_type=type(error).__name__, status_code=status,
                                       **api_error_details(error, getattr(getattr(self.model, 'client', None), 'api_key', None)))
                    if retryable and retries < self.retry_policy.api_retries:
                        retries += 1
                        delay = self.retry_policy.delay(retries, self.random_value(), retry_after(error, self.wall_clock()))
                        retry_deadline = self.clock()+delay
                        self.journal.event('api_retry_scheduled', cycle=cycle, call=self.calls, retry=retries, delay_seconds=delay)
                        continue
                    return self.pause('api_error', cycle, messages)
                retries, retry_deadline = 0, 0
                self.journal.event('api_response', durable=True, cycle=cycle, call=self.calls, response=response)
                self.total_tokens += (response.get('usage') or {}).get('total_tokens', 0)
                if response.get('status') != 'completed':
                    return self.pause('incomplete_response', cycle, messages)
                if any(item.get('type') == 'function_call' for item in response.get('output', [])):
                    return self.pause('invalid_graph_response', cycle, messages)
                try:
                    frame_text = response_text(response)
                    frame = parse_frame(frame_text)
                    candidate = materialize(self.state, frame.edits, frame.body, stable=True)
                except DATA_ERRORS as error:
                    self.reject(response, messages, cycle, error)
                    continue
                ticket = uuid.uuid4().hex
                self.journal.event('frame_submitted', durable=True, cycle=cycle, frame=frame_text,
                                   execution=ticket, bound_revision=self.state['revision'])
                try:
                    self.state, directive = self.exchange.submit(candidate, 'Model graph submission',
                                                                 self.state['revision'], submission_id=ticket, body=frame.body)
                except RejectedProposal as error:
                    self.reject(response, messages, cycle, error)
                    continue
                except Exception as error:
                    self.journal.event('exchange_error', error_type=type(error).__name__)
                    return self.pause('exchange_conflict' if isinstance(error, ContextConflict) else 'exchange_error', cycle, messages)
                self.journal.event('cycle_finished', durable=True, cycle=cycle, revision=self.state['revision'],
                                   directive=directive, summary='Graph exchange completed', continue_running=directive in {'continue', 'reflect'}, cause='graph_exchange')
                messages = fresh_input(self.state, True)
                self.checkpoint(status='between_cycles', cycle=cycle, calls=self.calls,
                                messages=[], instructions=self.instructions)
                if directive == 'uncertain':
                    return self.pause('exchange_uncertain', cycle, messages)
                if directive in {'stop', 'wait'}:
                    reason = 'model_requested_stop' if directive == 'stop' else 'model_requested_wait'
                    status = 'stopped' if directive == 'stop' else 'waiting'
                    self.journal.event('stopped', durable=True, reason=reason, calls=self.calls)
                    return {'status': status, 'reason': reason, 'calls': self.calls, 'cycles': cycle}
                break
            else:
                return self.pause('cycle_call_limit', cycle, messages)
        return self.pause('cycle_limit', self.limits.max_cycles, fresh_input(self.state, True))
