"""Bounded API execution with fresh graph context and revision receipts."""
import copy
import json
import math
import os
import random
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from .diagnostics import api_error_details
from .endpoints import normalize_base_url, resolve_base_url
from .retries import RetryPolicy, classify, retry_after
from .human import ask_human
from .messaging import HumanMessageReferences, human_content, message_id, message_text, valid_id
from .reflection import tools_for_roles, validate_reflection_roles

EXECUTION_POLICY = "fresh_context_on_commit"


def revision_receipt(state, status="saved", reason=None, save_error=False):
    receipt = {"type": "graph_revision", "revision": state["revision"],
               "status": status, "reason": reason or state.get("reason") or "Graph revision loaded"}
    if save_error:
        receipt["save_error"] = True
    if "retention_warning" in state:
        receipt["retention_warning"] = state["retention_warning"]
    return receipt


@dataclass
class Limits:
    max_cycles: int = 1
    max_calls: int = 20
    max_calls_per_cycle: int = 12
    min_call_interval: float = 1.0
    max_output_tokens: int = 4096
    max_input_bytes: int = 1000000
    human_timeout: float = 0.0

    def validate(self):
        for name in ("max_cycles", "max_calls", "max_calls_per_cycle", "max_output_tokens", "max_input_bytes"):
            value = getattr(self, name)
            if type(value) is not int or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        for name in ("min_call_interval", "human_timeout"):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be nonnegative")
        return self


class Journal:
    def __init__(self, directory, observer=None):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=False, mode=0o700)
        self.path = self.directory / "events.jsonl"
        self.observer = observer

    def event(self, kind, *, durable=False, **data):
        event = {"time": time.time(), "event": kind, **data}
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, ensure_ascii=False) + "\n")
            stream.flush()
            if durable:
                os.fsync(stream.fileno())
        if self.observer is not None:
            self.observer(copy.deepcopy(event))

    def start(self, instance_home, resume_source=None):
        from .worker import atomic_json
        self.record = {"invocation_id": self.directory.name,
                       "instance_home": str(Path(instance_home).absolute()),
                       "created_at": time.time(), "status": "running",
                       "resume_source": str(Path(resume_source).absolute()) if resume_source else None}
        atomic_json(self.directory / "record.json", self.record)

    def finish(self, status):
        from .worker import atomic_json
        self.record = {**self.record, "status": status, "finished_at": time.time()}
        atomic_json(self.directory / "record.json", self.record)

    def checkpoint(self, **data):
        from .worker import atomic_json
        atomic_json(self.directory / "checkpoint.json", {**data, "state_format": 2, "execution_policy": data.get("execution_policy", EXECUTION_POLICY)})


def load_resume(directory, executor, model, local, base_url=None):
    """Load a graph-only pause, rejecting changed state and unresolved tool calls.

    Configuration and state snapshots are read from the event log. Runtime-owned
    records are operator-selected input, never a worker-supplied tool argument.
    """
    directory = Path(directory).absolute()
    checkpoint = json.loads((directory / "checkpoint.json").read_text(encoding="utf-8"))
    if checkpoint.get("state_format") != 2:
        raise ValueError("Legacy transcripts cannot be resumed with graph-only execution; use the old version or migrate and start fresh")
    if checkpoint.get("execution_policy") != EXECUTION_POLICY:
        raise ValueError("This pause uses older cycle semantics; start a fresh run from the saved graph without --resume")
    if checkpoint.get("status") != "paused":
        raise ValueError("Only a recorded pause can be resumed; inspect interrupted work first")
    if checkpoint.get("reason") not in {"cycle_call_limit", "run_call_limit", "input_size_limit",
                                         "api_error", "response_without_finish_cycle", "operator_stop"}:
        raise ValueError("This pause cannot be resumed automatically")
    messages = checkpoint.get("messages")
    if not isinstance(messages, list) or not messages:
        raise ValueError("Resume checkpoint has no conversation")
    if not isinstance(checkpoint.get("instructions"), str) or not checkpoint["instructions"].strip():
        raise ValueError("Resume checkpoint has no fixed instructions")
    pending = set()
    for item in messages:
        if not isinstance(item, dict):
            raise ValueError("Resume conversation contains an invalid item")
        if item.get("type") == "function_call":
            pending.add(item["call_id"])
        elif item.get("type") == "function_call_output":
            if item["call_id"] not in pending:
                raise ValueError("Resume checkpoint has unmatched tool results")
            pending.remove(item["call_id"])
    if pending:
        raise ValueError("Resume checkpoint has uncompleted tool calls; inspect before continuing")
    configuration = None
    saved = None
    for line in (directory / "events.jsonl").read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        if event["event"] == "configuration":
            configuration = event
        elif event["event"] in ("cycle_started", "cycle_resumed"):
            saved = event
        elif event["event"] == "tool_result":
            result = event.get("result", {})
            if result.get("ok") and isinstance(result.get("result"), dict):
                candidate = result["result"]
                if all(key in candidate for key in ("revision", "graph")):
                    saved = candidate
    if not configuration or configuration.get("model") != model:
        raise ValueError("Resume requires the same model as the paused run")
    if configuration.get("base_url") is None:
        raise ValueError("This pause has no recorded API endpoint; start a fresh run without --resume")
    if normalize_base_url(configuration["base_url"]) != resolve_base_url(base_url):
        raise ValueError("Resume requires the same API endpoint as the paused run")
    if configuration.get("local") != local:
        raise ValueError("Resume execution mode does not match the paused run")
    if configuration.get("worker_user") != getattr(executor, "worker_user", None):
        raise ValueError("Resume worker identity does not match the paused run")
    current = executor.call("read_state")
    if not saved or any(saved.get(key) != current.get(key) for key in ("revision", "graph")):
        raise ValueError("Saved graph changed after this transcript or belongs to another instance; start a fresh cycle instead")
    return {**checkpoint, "source": str(directory), "saved_state": current}


class OpenAIModel:
    def __init__(self, model, api_key, reasoning_effort=None, base_url=None):
        from openai import OpenAI
        # No hidden retries: every billable attempt passes through Runtime.
        self.base_url = resolve_base_url(base_url)
        self.client = OpenAI(api_key=api_key, base_url=self.base_url, max_retries=0, timeout=120)
        self.model = model
        self.reasoning_effort = reasoning_effort

    def prepare_request(self, instructions, messages, tools, max_output_tokens):
        request = {
            "model": self.model, "instructions": instructions,
            "input": copy.deepcopy(messages), "tools": copy.deepcopy(tools),
            "parallel_tool_calls": False, "store": False,
            "include": ["reasoning.encrypted_content"],
            "max_output_tokens": max_output_tokens,
        }
        if self.reasoning_effort:
            request["reasoning"] = {"effort": self.reasoning_effort}
        return request

    def respond_request(self, request):
        response = self.client.responses.create(**request)
        return response.model_dump(mode="json", exclude_none=True)

    def respond(self, instructions, messages, tools, max_output_tokens):
        return self.respond_request(self.prepare_request(instructions, messages, tools, max_output_tokens))


class RuntimeServices:
    def __init__(self, model, executor, instructions, journal, limits=None,
                 human=ask_human, clock=time.monotonic, sleep=time.sleep, emit=print, instance_home=None,
                 reflection_roles=("user",), retry_policy=None, random_value=random.random, wall_clock=time.time,
                 inbox=None, should_stop=None, request=None, send=None):
        self.inbox = inbox or (lambda: [])
        self.should_stop = should_stop or (lambda: False)
        self.model = model
        self.executor = executor
        if hasattr(executor, "invocation_id"):
            executor.invocation_id = journal.directory.name
        self.instructions = instructions
        self.journal = journal
        self.limits = (limits or Limits()).validate()
        self.retry_policy = (retry_policy or RetryPolicy()).validate()
        self.random_value = random_value
        self.wall_clock = wall_clock
        self.human = human
        self.request = request or (lambda text, timeout, identifier: self.human(text, timeout))
        self.send = emit if send is None else send
        self.human_message_ids = set()
        self.message_references = HumanMessageReferences(instance_home)
        self.clock = clock
        self.sleep = sleep
        self.emit = emit
        self.instance_home = str(Path(instance_home).absolute()) if instance_home is not None else None
        self.last_call = None
        self.calls = 0
        self.total_tokens = 0

    def remember_human_message(self, identifier):
        self.message_references.remember(identifier)
        self.human_message_ids.add(identifier)

    def send_message(self, args, cycle, call_id):
        if set(args) != {"message", "reply_to"}:
            raise ValueError("send_message requires message and reply_to (null for no reference)")
        text = message_text(args["message"])
        reply = args["reply_to"]
        if reply is not None and (not valid_id(reply) or
                (reply not in self.human_message_ids and not self.message_references.contains(reply))):
            raise ValueError("reply_to must identify human input delivered to this instance; use null for an independent message")
        identifier = message_id()
        # Acceptance is durable before display. A later uncertain crash is not replayed.
        self.journal.event("message_sent", durable=True, cycle=cycle, source_call_id=call_id,
                           message_id=identifier, message=text, reply_to=reply)
        try:
            self.send(text)
        except (OSError, ValueError):
            self.journal.event("message_output_unavailable", message_id=identifier)
        return {"status": "accepted", "message_id": identifier, "reply_to": reply}

    def request_message(self, args, cycle, call_id):
        if set(args) != {"message"}:
            raise ValueError("request_message requires exactly message")
        text = message_text(args["message"])
        identifier = message_id()
        self.journal.event("human_request", durable=True, cycle=cycle,
                           source_call_id=call_id, request_id=identifier, message=text)
        returned = self.request(text, self.limits.human_timeout, identifier)
        status = returned.get("status")
        if status not in ("answered", "timeout", "unavailable"):
            raise ValueError("Human request returned an invalid status")
        answer = message_text(returned.get("answer"), allow_empty=True) if status == "answered" else None
        human_id = (returned.get("message_id") or message_id()) if status == "answered" else None
        if human_id is not None:
            if not valid_id(human_id):
                raise ValueError("Human request returned an invalid message ID")
            self.remember_human_message(human_id)
            self.journal.event("human_reply_received", durable=True, cycle=cycle,
                               request_id=identifier, message_id=human_id, answer=answer)
        return {"status": status, "answer": answer, "request_id": identifier, "message_id": human_id}



class Runtime(RuntimeServices):
    """Legacy function-tool execution, retained during graph coverage migration."""

    def __init__(self, *args, reflection_roles=("user",), **kwargs):
        super().__init__(*args, **kwargs)
        self.reflection_roles = validate_reflection_roles(reflection_roles)
        self.tools = tools_for_roles(self.reflection_roles)

    def checkpoint(self, **data):
        self.journal.checkpoint(human_message_ids=sorted(self.human_message_ids), **data)

    def pause(self, reason, cycle, messages):
        self.journal.event("paused", reason=reason, cycle=cycle, calls=self.calls,
                           total_tokens=self.total_tokens)
        self.checkpoint(status="paused", reason=reason, cycle=cycle,
                                calls=self.calls, messages=messages,
                                instructions=self.instructions)
        return {"status": "paused", "reason": reason, "calls": self.calls, "cycles": cycle}

    def run(self, resume=None):
        if resume is not None:
            if resume.get("execution_policy") != EXECUTION_POLICY:
                raise ValueError("This pause uses older cycle semantics; start a fresh run without --resume")
            self.instructions = resume["instructions"]
        self.journal.event("started", limits=asdict(self.limits), retry_policy=asdict(self.retry_policy),
                           execution_policy=EXECUTION_POLICY)
        commit_receipt = None
        for cycle in range(1, self.limits.max_cycles + 1):
            state = self.executor.call("read_state")
            if resume is not None and cycle == 1:
                if any(resume["saved_state"].get(key) != state.get(key) for key in ("revision", "graph")):
                    raise ValueError("State changed while starting the resumed cycle")
                messages = copy.deepcopy(resume["messages"])
                identifiers = resume.get("human_message_ids", [])
                if not isinstance(identifiers, list) or not all(valid_id(value) for value in identifiers):
                    raise ValueError("Resume has invalid human message IDs")
                for identifier in identifiers:
                    self.remember_human_message(identifier)
                self.journal.event("cycle_resumed", cycle=cycle, source=resume["source"],
                                   previous_calls=resume["calls"], previous_cycle=resume["cycle"], revision=state["revision"],
                                   graph=state["graph"])
            else:
                # Completed cycles discard history. A paused cycle keeps it until completion.
                messages = [{"role": "user", "content": state["graph"]}]
                if commit_receipt is None and state.get("parent") is not None:
                    commit_receipt = revision_receipt(state, status="loaded")
                if commit_receipt is not None:
                    if commit_receipt["revision"] != state["revision"]:
                        raise ValueError("Saved graph changed before fresh-context bootstrap; start a fresh run")
                    messages.append({"role": "user", "content": json.dumps(commit_receipt, ensure_ascii=False)})
                    commit_receipt = None
                self.journal.event("cycle_started", cycle=cycle, revision=state["revision"],
                                   graph=state["graph"])
            # Track snapshots supplied in context, not the newest state on disk.
            visible_revision = state["revision"]
            retries = 0
            retry_deadline = 0
            for step in range(self.limits.max_calls_per_cycle):
                if self.should_stop():
                    return self.pause("operator_stop", cycle, messages)
                if self.calls >= self.limits.max_calls:
                    return self.pause("run_call_limit", cycle, messages)
                deadline = retry_deadline
                if self.last_call is not None:
                    deadline = max(deadline, self.last_call + self.limits.min_call_interval)
                delay = deadline - self.clock()
                if delay > 0:
                    self.sleep(delay)
                if self.should_stop():
                    return self.pause("operator_stop", cycle, messages)
                # Drain at the actual request boundary, including input that arrived
                # during rate-limit spacing. Never change an in-progress retry payload.
                if retries == 0:
                    for incoming in self.inbox():
                        messages.append({"role": "user", "content": human_content(incoming["id"], incoming["text"], incoming.get("reply_to"))})
                        self.remember_human_message(incoming["id"])
                        self.journal.event("human_message_delivered", cycle=cycle,
                                           message_id=incoming["id"], text=incoming["text"])
                size = len(json.dumps([self.instructions, messages, self.tools], ensure_ascii=False).encode("utf-8"))
                if size > self.limits.max_input_bytes:
                    return self.pause("input_size_limit", cycle, messages)
                self.last_call = self.clock()
                self.calls += 1
                self.checkpoint(status="before_api", cycle=cycle, calls=self.calls,
                                        messages=messages, instructions=self.instructions)
                # Every call in this response was chosen from this snapshot.
                # A read/save in the same batch cannot silently rebase later edits.
                request_revision = visible_revision
                request = self.model.prepare_request(self.instructions, messages, self.tools,
                                                     self.limits.max_output_tokens)
                self.journal.event("api_request", cycle=cycle, call=self.calls,
                                   input_bytes=size, request=request)
                try:
                    response = self.model.respond_request(request)
                except Exception as error:
                    # Keep SDK exception text and transport headers out of the journal.
                    retryable, status = classify(error)
                    self.journal.event("api_error", cycle=cycle, call=self.calls,
                                       error_type=type(error).__name__, status_code=status, retryable=retryable,
                                       **api_error_details(error, getattr(getattr(self.model, "client", None), "api_key", None)))
                    if retryable and retries < self.retry_policy.api_retries:
                        if self.calls >= self.limits.max_calls:
                            return self.pause("run_call_limit", cycle, messages)
                        if step + 1 >= self.limits.max_calls_per_cycle:
                            return self.pause("cycle_call_limit", cycle, messages)
                        retries += 1
                        delay = self.retry_policy.delay(retries, self.random_value(),
                                                        retry_after(error, self.wall_clock()))
                        retry_deadline = self.clock() + delay
                        self.journal.event("api_retry_scheduled", cycle=cycle, call=self.calls,
                                           retry=retries, delay_seconds=delay)
                        continue
                    return self.pause("api_error", cycle, messages)
                retries = 0
                retry_deadline = 0
                self.journal.event("api_response", cycle=cycle, call=self.calls, response=response)
                usage = response.get("usage") or {}
                self.total_tokens += usage.get("total_tokens", 0)
                output = response.get("output", [])
                # Preserve every output item, including encrypted reasoning and assistant phase.
                messages.extend(output)
                for item in output:
                    if item.get("type") == "message":
                        for content in item.get("content", []):
                            if content.get("type") == "output_text":
                                self.emit(content["text"])
                if response.get("status") != "completed":
                    return self.pause("incomplete_response", cycle, messages)
                calls = [item for item in output if item.get("type") == "function_call"]
                if not calls:
                    return self.pause("response_without_finish_cycle", cycle, messages)
                finished = None
                uncertain_save = False
                reflections = []
                for tool in calls:
                    name = tool["name"]
                    state_precondition = {"expected_revision": request_revision} if name == "update_state" else {}
                    self.journal.event("tool_requested", cycle=cycle, tool=tool, **state_precondition)
                    tool_started = self.clock()
                    try:
                        args = json.loads(tool["arguments"])
                        if not isinstance(args, dict):
                            raise ValueError("Tool arguments must be an object")
                        if finished is not None:
                            raise ValueError("The cycle already ended; subsequent calls are not executed")
                        if name in ("read_state", "update_state", "shell"):
                            worker_args = args
                            if name == "update_state":
                                # Historical callers may provide the old field, but
                                # it must not override the model-visible snapshot.
                                if args.get("expected_revision", request_revision) != request_revision:
                                    raise ValueError("The Host supplies expected_revision from the graph in context; "
                                                     "omit that argument and use read_state to refresh a stale snapshot")
                                worker_args = {**args, "expected_revision": request_revision}
                            result = self.executor.call(name, worker_args)
                            if name in ("read_state", "update_state"):
                                visible_revision = result["revision"]
                                result = {**result, "locations": {**result.get("locations", {}),
                                    "instance_home": self.instance_home,
                                    "records_directory": str(self.journal.directory.absolute())}}
                            if name == "update_state" or (name == "read_state" and result["revision"] != request_revision):
                                state = result
                                commit_receipt = revision_receipt(state,
                                    status="saved" if name == "update_state" else "reloaded",
                                    reason=args.get("reason"))
                                finished = {"summary": commit_receipt["reason"], "continue_running": True,
                                            "cause": "graph_commit" if name == "update_state" else "graph_changed"}
                        elif name == "send_message":
                            result = self.send_message(args, cycle, tool["call_id"])
                        elif name == "request_message":
                            result = self.request_message(args, cycle, tool["call_id"])
                        elif name == "ask_human":
                            result = self.human(args["question"], self.limits.human_timeout)
                        elif name == "reflect":
                            if set(args) != {"prompt", "role"}:
                                raise ValueError("reflect requires exactly prompt and role")
                            prompt, role = args["prompt"], args["role"]
                            if not isinstance(prompt, str) or not prompt.strip():
                                raise ValueError("Reflection prompt must be a nonempty string")
                            if not isinstance(role, str) or role not in self.reflection_roles:
                                raise ValueError("Reflection role is not allowed by the Operator")
                            if any(call["name"] == "finish_cycle" for call in calls):
                                raise ValueError("reflect cannot be combined with finish_cycle in one response")
                            if any(call["name"] == "update_state" for call in calls):
                                raise ValueError("reflect cannot be combined with update_state in one response")
                            reflections.append((tool["call_id"], {"role": role, "content": prompt}))
                            result = {"status": "queued", "role": role,
                                      "source_call_id": tool["call_id"], "authored_by": "model"}
                        elif name == "finish_cycle":
                            if any(call["name"] == "update_state" for call in calls):
                                raise ValueError("finish_cycle cannot be combined with update_state in one response")
                            if type(args.get("continue_running")) is not bool:
                                raise ValueError("continue_running must be boolean")
                            # Validate the actual saved state before discarding this transcript.
                            state = self.executor.call("read_state")
                            result = {"revision": state["revision"], "summary": args["summary"]}
                            finished = args
                        else:
                            raise ValueError("Unknown tool")
                        payload = {"ok": True, "result": result}
                    except Exception as error:
                        payload = {"ok": False, "error": str(error)}
                        if name == "update_state" and finished is None:
                            # A worker can fail after the atomic pointer switch. Never
                            # continue from the old graph when commit acknowledgement is lost.
                            try:
                                observed = self.executor.call("read_state")
                            except Exception:
                                uncertain_save = True
                                finished = {"summary": "Graph save outcome could not be established"}
                            else:
                                if observed["revision"] != request_revision:
                                    state = observed
                                    commit_receipt = revision_receipt(state, status="reloaded", save_error=True)
                                    finished = {"summary": "Reload changed graph after a save error",
                                                "continue_running": True, "cause": "graph_changed"}
                    messages.append({"type": "function_call_output", "call_id": tool["call_id"],
                                     "output": json.dumps(payload, ensure_ascii=False)})
                    self.journal.event("tool_result", cycle=cycle, call_id=tool["call_id"], result=payload,
                                       duration_seconds=max(0, self.clock() - tool_started))
                    self.checkpoint(status="after_tool", cycle=cycle, calls=self.calls,
                                            messages=messages, instructions=self.instructions)
                if uncertain_save:
                    return self.pause("uncertain_graph_commit", cycle, messages)
                # Resolve every native tool call before adding self-authored messages.
                # The original calls, results, and reasoning items stay in the transcript.
                for source_call_id, message in reflections:
                    messages.append(message)
                    self.journal.event("reflection_queued", cycle=cycle, source_call_id=source_call_id,
                                       role=message["role"], prompt=message["content"], authored_by="model")
                if reflections:
                    self.checkpoint(status="after_reflection", cycle=cycle, calls=self.calls,
                                            messages=messages, instructions=self.instructions)
                if finished is not None:
                    self.journal.event("cycle_finished", cycle=cycle, revision=state["revision"],
                                       summary=finished["summary"], continue_running=finished["continue_running"],
                                       cause=finished.get("cause", "finish_cycle"))
                    self.checkpoint(status="between_cycles", cycle=cycle, calls=self.calls,
                                    messages=[], instructions=self.instructions)
                    if not finished["continue_running"]:
                        self.journal.event("stopped", reason="model_requested_stop", calls=self.calls)
                        return {"status": "stopped", "reason": "model_requested_stop",
                                "calls": self.calls, "cycles": cycle}
                    break
            else:
                return self.pause("cycle_call_limit", cycle, messages)
        self.journal.event("stopped", reason="cycle_limit", calls=self.calls)
        return {"status": "stopped", "reason": "cycle_limit", "calls": self.calls,
                "cycles": self.limits.max_cycles}
