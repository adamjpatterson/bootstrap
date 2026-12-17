"""Bounded API execution. Only the current seed and graph cross cycle boundaries."""
import copy
import json
import math
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from .human import ask_human
from .tools import TOOLS


@dataclass
class Limits:
    max_cycles: int = 1
    max_calls: int = 20
    max_calls_per_cycle: int = 12
    min_call_interval: float = 1.0
    max_output_tokens: int = 4096
    max_input_bytes: int = 1000000
    human_timeout: float = 10.0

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
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=False, mode=0o700)
        self.path = self.directory / "events.jsonl"

    def event(self, kind, **data):
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({"time": time.time(), "event": kind, **data}, ensure_ascii=False) + "\n")
            stream.flush()

    def checkpoint(self, **data):
        from .worker import atomic_json
        atomic_json(self.directory / "checkpoint.json", data)


class OpenAIModel:
    def __init__(self, model, api_key, reasoning_effort=None):
        from openai import OpenAI
        # No hidden retries: every billable attempt passes through Runtime.
        self.client = OpenAI(api_key=api_key, max_retries=0, timeout=120)
        self.model = model
        self.reasoning_effort = reasoning_effort

    def respond(self, instructions, messages, tools, max_output_tokens):
        kwargs = {}
        if self.reasoning_effort:
            kwargs["reasoning"] = {"effort": self.reasoning_effort}
        response = self.client.responses.create(
            model=self.model, instructions=instructions, input=messages,
            tools=tools, parallel_tool_calls=False, store=False,
            include=["reasoning.encrypted_content"],
            max_output_tokens=max_output_tokens, **kwargs)
        return response.model_dump(mode="json", exclude_none=True)


class Runtime:
    def __init__(self, model, executor, instructions, journal, limits=None,
                 human=ask_human, clock=time.monotonic, sleep=time.sleep, emit=print):
        self.model = model
        self.executor = executor
        self.instructions = instructions
        self.journal = journal
        self.limits = (limits or Limits()).validate()
        self.human = human
        self.clock = clock
        self.sleep = sleep
        self.emit = emit
        self.last_call = None
        self.calls = 0
        self.total_tokens = 0

    def pause(self, reason, cycle, messages):
        self.journal.event("paused", reason=reason, cycle=cycle, calls=self.calls,
                           total_tokens=self.total_tokens)
        self.journal.checkpoint(status="paused", reason=reason, cycle=cycle,
                                calls=self.calls, messages=messages,
                                instructions=self.instructions)
        return {"status": "paused", "reason": reason, "calls": self.calls, "cycles": cycle}

    def run(self):
        self.journal.event("started", limits=asdict(self.limits))
        for cycle in range(1, self.limits.max_cycles + 1):
            state = self.executor.call("read_state")
            # No previous messages, tool results, summaries, or response IDs are carried over.
            messages = [{"role": "user", "content": state["seed"] + "\n\n" + state["graph"]}]
            self.journal.event("cycle_started", cycle=cycle, revision=state["revision"],
                               seed=state["seed"], graph=state["graph"])
            for step in range(self.limits.max_calls_per_cycle):
                if self.calls >= self.limits.max_calls:
                    return self.pause("run_call_limit", cycle, messages)
                size = len(json.dumps([self.instructions, messages, TOOLS], ensure_ascii=False).encode("utf-8"))
                if size > self.limits.max_input_bytes:
                    return self.pause("input_size_limit", cycle, messages)
                if self.last_call is not None:
                    delay = self.limits.min_call_interval - (self.clock() - self.last_call)
                    if delay > 0:
                        self.sleep(delay)
                self.last_call = self.clock()
                self.calls += 1
                self.journal.checkpoint(status="before_api", cycle=cycle, calls=self.calls,
                                        messages=messages, instructions=self.instructions)
                self.journal.event("api_requested", cycle=cycle, call=self.calls, input_bytes=size)
                try:
                    response = self.model.respond(self.instructions, copy.deepcopy(messages),
                                                  copy.deepcopy(TOOLS), self.limits.max_output_tokens)
                except Exception as error:
                    # Do not log SDK exception text, which can contain request or credential data.
                    self.journal.event("api_error", error_type=type(error).__name__)
                    return self.pause("api_error", cycle, messages)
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
                for tool in calls:
                    name = tool["name"]
                    self.journal.event("tool_requested", cycle=cycle, tool=tool)
                    try:
                        args = json.loads(tool["arguments"])
                        if not isinstance(args, dict):
                            raise ValueError("Tool arguments must be an object")
                        if finished is not None:
                            raise ValueError("The cycle already ended; subsequent calls are not executed")
                        if name in ("read_state", "update_state", "shell"):
                            result = self.executor.call(name, args)
                        elif name == "ask_human":
                            result = self.human(args["question"], self.limits.human_timeout)
                        elif name == "finish_cycle":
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
                    messages.append({"type": "function_call_output", "call_id": tool["call_id"],
                                     "output": json.dumps(payload, ensure_ascii=False)})
                    self.journal.event("tool_result", cycle=cycle, call_id=tool["call_id"], result=payload)
                    self.journal.checkpoint(status="after_tool", cycle=cycle, calls=self.calls,
                                            messages=messages, instructions=self.instructions)
                if finished is not None:
                    self.journal.event("cycle_finished", cycle=cycle, revision=state["revision"],
                                       summary=finished["summary"])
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
