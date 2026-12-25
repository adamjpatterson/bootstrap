"""Bounded API execution with fresh graph context and revision receipts."""
import copy
import json
import math
import os
import random
import time
from dataclasses import dataclass
from pathlib import Path

from .endpoints import resolve_base_url
from .retries import RetryPolicy
from .human import ask_human
from .messaging import HumanMessageReferences, message_id, message_text, valid_id

EXECUTION_POLICY = "graph_exchange_v1"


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
                 retry_policy=None, random_value=random.random, wall_clock=time.time,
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
