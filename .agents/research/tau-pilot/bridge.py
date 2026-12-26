"""Research-only, observation-allowlisted adapter for a pinned original tau-bench.

No model client, shell tool, prompt construction, or production Host changes.
The controller retains this object; models receive only public_context()/View.
"""
from __future__ import annotations

import argparse
import copy
from dataclasses import dataclass
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
import subprocess
from typing import Any, Callable, Mapping

from jsonschema import Draft7Validator

TAU_COMMIT = "59a200c6d575d595120f1cb70fea53cef0632f6b"


class InvalidAction(ValueError):
    """Rejected before environment execution; the controller counts the attempt."""


class EpisodeClosed(RuntimeError):
    """No further action is permitted in this episode."""


class EnvironmentFailure(RuntimeError):
    """An action may have taken effect. Preserve the episode and do not replay it."""


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise InvalidAction("Duplicate JSON key")
        obj[key] = value
    return obj


def _reject_constant(value):
    raise InvalidAction("Non-finite JSON value")


@dataclass(frozen=True)
class Action:
    name: str
    arguments: dict[str, Any]


def parse_action(text: str) -> Action:
    """The same body format in every arm; no fences, extra fields or batch calls."""
    try:
        value = json.loads(text, object_pairs_hook=_unique_object,
                           parse_constant=_reject_constant)
    except (json.JSONDecodeError, TypeError, RecursionError):
        raise InvalidAction("Expected one JSON action object") from None
    if (not isinstance(value, dict) or set(value) != {"name", "arguments"}
            or not isinstance(value["name"], str)
            or not isinstance(value["arguments"], dict)):
        raise InvalidAction("Expected exactly name (string) and arguments (object)")
    try:
        json.dumps(value, allow_nan=False)
    except (ValueError, TypeError, RecursionError):
        raise InvalidAction("Non-finite or invalid JSON value") from None
    return Action(value["name"], value["arguments"])


@dataclass(frozen=True)
class View:
    """Only these explicit fields may enter any agent's next context."""
    observation: str
    source: str
    done: bool


class Episode:
    """Single-use environment boundary. Never pass this object to model tools.

    Inject the upstream Action constructor to avoid requiring benchmark imports
    during discovery. env.reset/step remain the upstream implementation, including
    the official terminal reward calculation. No task metadata is returned.
    """

    def __init__(self, env, action_type: Callable, *, max_actions: int = 30):
        if type(max_actions) is not int or max_actions < 1:
            raise ValueError("max_actions must be positive")
        self._env, self._action_type = env, action_type
        self._phase = "new"
        self._actions = 0
        self._max_actions = max_actions
        self._reward = None
        self._tools = []
        self._validators = {}
        for item in env.tools_info:
            function = copy.deepcopy(item["function"])
            name = function["name"]
            if name == "respond" or name in self._validators:
                raise ValueError("Conflicting benchmark action name")
            schema = function["parameters"]
            Draft7Validator.check_schema(schema)
            self._validators[name] = Draft7Validator(schema)
            self._tools.append(function)
        self._validators["respond"] = Draft7Validator({
            "type": "object", "properties": {"content": {"type": "string"}},
            "required": ["content"], "additionalProperties": False,
        })
        self._tools.append({"name": "respond", "description": "Send a message to the simulated customer.",
                            "parameters": copy.deepcopy(self._validators["respond"].schema)})

    def public_context(self) -> dict:
        return {"policy": self._env.wiki, "actions": copy.deepcopy(self._tools)}

    def start(self, task_index: int) -> View:
        if self._phase != "new":
            raise EpisodeClosed("Episode already started")
        if type(task_index) is not int or not 0 <= task_index < len(self._env.tasks):
            raise ValueError("Task index out of range")
        self._phase = "resetting"
        try:
            result = self._env.reset(task_index=task_index)
            view = self._view(result, "user", False)
        except Exception:
            self._phase = "environment_error"
            raise EnvironmentFailure("Environment reset failed; do not retry this episode") from None
        self._phase = "running"
        return view

    @staticmethod
    def _view(result, source, done):
        if not isinstance(result.observation, str):
            raise ValueError("Expected a text observation")
        return View(result.observation, source, done)

    def step(self, action: Action) -> View:
        if self._phase != "running":
            raise EpisodeClosed("Episode is not running")
        if self._actions >= self._max_actions:
            self._phase = "action_limit"
            raise EpisodeClosed("Action allowance exhausted")
        if not isinstance(action, Action) or action.name not in self._validators:
            raise InvalidAction("Unknown benchmark action")
        if not isinstance(action.arguments, dict):
            raise InvalidAction("Arguments must be an object")
        # Upstream schemas do not consistently forbid undeclared kwargs. Reject
        # them here for all arms instead of letting Python raise inside a tool.
        schema = self._validators[action.name].schema
        if set(action.arguments) - set(schema.get("properties", {})):
            raise InvalidAction("Undeclared argument")
        if not self._validators[action.name].is_valid(action.arguments):
            raise InvalidAction("Arguments do not match the benchmark schema")
        arguments = copy.deepcopy(action.arguments)
        self._actions += 1
        self._phase = "executing"
        try:
            response = self._env.step(self._action_type(name=action.name, kwargs=arguments))
            if type(response.done) is not bool:
                raise ValueError("Expected a Boolean termination flag")
            view = self._view(response, "user" if action.name == "respond" else action.name,
                              response.done)
            if response.done:
                reward = float(response.reward)
                if not math.isfinite(reward) or reward not in (0.0, 1.0):
                    raise ValueError("Unexpected official reward")
                self._reward = reward
        except Exception:
            self._phase = "environment_error"
            raise EnvironmentFailure("Environment action failed; effects are uncertain, do not replay") from None
        self._phase = "terminal" if view.done else "running"
        return view

    def stop(self):
        if self._phase != "running":
            raise EpisodeClosed("Episode is not running")
        self._phase = "early_stop"

    def outcome(self) -> dict:
        """Controller-only metrics, never model input. No hidden task content."""
        return {"termination": self._phase, "environment_actions": self._actions,
                "official_reward": self._reward,
                "success": self._phase == "terminal" and self._reward == 1.0}


def _field(obj, key, default=None):
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _count(value):
    if type(value) is not int or value < 0:
        raise ValueError("Expected a nonnegative token count")
    return value


class UsageLedger:
    """Per-attempt accounting; unknown usage/cost is not reported as zero."""

    def __init__(self):
        self.attempts = []

    def begin(self, actor: str, request_id: str) -> dict:
        if actor not in {"agent", "customer"} or not request_id:
            raise ValueError("Expected actor and request identity")
        if any(row["actor"] == actor and row["request_id"] == request_id for row in self.attempts):
            raise ValueError("Duplicate request identity")
        row = {"actor": actor, "request_id": request_id, "status": "started",
               "usage": None, "cost_usd": None}
        self.attempts.append(row)
        return row

    def complete(self, row: dict, response):
        if not any(existing is row for existing in self.attempts) or row["status"] != "started":
            raise ValueError("Unknown or already finalized attempt")
        usage = _field(response, "usage")
        normalized = None
        if usage is not None:
            inp = _field(usage, "input_tokens", _field(usage, "prompt_tokens"))
            out = _field(usage, "output_tokens", _field(usage, "completion_tokens"))
            details = _field(usage, "input_tokens_details", _field(usage, "prompt_tokens_details"))
            cached = _field(details, "cached_tokens")
            normalized = {"input_tokens": _count(inp), "output_tokens": _count(out),
                          "cached_input_tokens": None if cached is None else _count(cached)}
            if cached is not None and cached > inp:
                raise ValueError("Cached input exceeds total input")
        reported_cost = _field(_field(response, "_hidden_params", {}), "response_cost")
        cost = None if reported_cost is None else Decimal(str(reported_cost))
        if cost is not None and (not cost.is_finite() or cost < 0):
            raise ValueError("Invalid provider-reported cost")
        row.update(status="completed", usage=normalized,
                   cost_usd=None if cost is None else str(cost))

    def totals(self, actor: str) -> dict:
        rows = [row for row in self.attempts if row["actor"] == actor]
        measured = [row["usage"] for row in rows if row["usage"] is not None]
        costs = [Decimal(row["cost_usd"]) for row in rows if row["cost_usd"] is not None]
        return {"attempts": len(rows), "unmeasured_attempts": len(rows) - len(measured),
                "measured_input_tokens": sum(u["input_tokens"] for u in measured),
                "measured_output_tokens": sum(u["output_tokens"] for u in measured),
                "measured_cached_input_tokens": sum(u["cached_input_tokens"] or 0 for u in measured),
                "unknown_cache_attempts": sum(u["cached_input_tokens"] is None for u in measured),
                "reported_cost_usd": str(sum(costs, Decimal(0))) if len(costs) == len(rows) else None}


class MeteredCompletion:
    """Wrap a provider callable before simulator construction to include setup.

    Exceptions are propagated to the trusted controller, never to agent context.
    Each wrapper has a separate actor and shares the episode's ledger.
    """

    def __init__(self, completion: Callable, ledger: UsageLedger, actor: str):
        self.completion, self.ledger, self.actor = completion, ledger, actor
        self.sequence = 0

    def __call__(self, *args, **kwargs):
        self.sequence += 1
        row = self.ledger.begin(self.actor, str(self.sequence))
        try:
            response = self.completion(*args, **kwargs)
            self.ledger.complete(row, response)
        except Exception:
            row["status"] = "failed"
            raise
        return response


def source_manifest(root: Path) -> dict:
    """Read-only discovery, without importing the benchmark or contacting APIs."""
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    dirty = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=normal"],
                                    cwd=root, text=True).strip()
    if revision != TAU_COMMIT or dirty:
        raise ValueError("Expected a clean checkout of the pinned tau-bench revision")
    files = {}
    for path in sorted((root / "tau_bench").rglob("*")):
        if path.is_file() and path.suffix in {".py", ".json", ".md"}:
            files[str(path.relative_to(root))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"repository": "https://github.com/sierra-research/tau-bench", "commit": revision,
            "files_sha256": files, "model_calls": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Clean pinned tau-bench checkout")
    args = parser.parse_args()
    print(json.dumps(source_manifest(args.source), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
