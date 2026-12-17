"""Command-line entry point for initialization, inspection, and execution."""
import argparse
import fcntl
import hashlib
import json
import os
import sys
import time
import tomllib
import uuid
from pathlib import Path

from .executor import Executor
from .runtime import Journal, Limits, OpenAIModel, Runtime, load_resume


def parser():
    result = argparse.ArgumentParser(description="Bootstrap fresh model contexts from a mutable graph and seed")
    result.add_argument("command", choices=("init", "inspect", "run"))
    result.add_argument("--config", type=Path)
    result.add_argument("--resume", type=Path, help="Resume a paused invocation from its records directory")
    result.add_argument("--workspace", type=Path, default=Path.cwd())
    result.add_argument("--graph", type=Path, default=Path("graph.ttl"))
    result.add_argument("--seed", type=Path, default=Path("bootstrap.txt"))
    result.add_argument("--instructions", type=Path, default=Path("instructions.txt"))
    result.add_argument("--state-dir", type=Path)
    result.add_argument("--log-dir", type=Path)
    result.add_argument("--local", action="store_true", help="Same-user controlled tests; refuses root")
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.resume and args.command != "run":
            raise ValueError("--resume is only available with run")
        config = tomllib.loads(args.config.read_text()) if args.config else {}
        allowed = {"model", "api_key_env", "reasoning_effort", "worker_user", "log_dir", "tool_timeout", "output_limit", "limits"}
        unknown = config.keys() - allowed
        if unknown:
            raise ValueError("Unknown configuration fields: " + ", ".join(sorted(unknown)))
        workspace = args.workspace.absolute()
        state_dir = args.state_dir.absolute() if args.state_dir else workspace / ".bootstrap"
        executor = Executor(workspace, state_dir, config.get("worker_user"), args.local,
                            config.get("tool_timeout", 60), config.get("output_limit", 32000))
        limits = Limits(**config.get("limits", {})).validate()
        resolve = lambda p: p if p.is_absolute() else workspace / p
        if args.command == "init":
            state = executor.call("initialize", graph_path=str(resolve(args.graph)), seed_path=str(resolve(args.seed)))
            print(json.dumps({"revision": state["revision"], "state_dir": str(state_dir)}))
            return 0
        if args.command == "inspect":
            print(json.dumps(executor.call("read_state"), ensure_ascii=False, indent=2))
            return 0
        if not config.get("model"):
            raise ValueError("Set model in runtime.toml")
        key = os.environ.get(config.get("api_key_env", "OPENAI_API_KEY"))
        if not key:
            raise ValueError("The configured API key environment variable is not set")
        log_dir = args.log_dir or Path(config.get("log_dir", str(Path.home() / ".local/state/graph-bootstrap")))
        log_dir = log_dir.expanduser().absolute()
        log_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        # The lock is runtime-owned. Parallel runtimes must use the same log directory.
        lock_name = hashlib.sha256(str(state_dir).encode()).hexdigest()[:24]
        with (log_dir / (lock_name + ".lock")).open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise ValueError("Another runtime owns this state directory") from error
            resume = None
            if args.resume:
                resume = load_resume(args.resume, executor, config["model"], args.local)
                instructions = resume["instructions"]
            else:
                executor.call("initialize", graph_path=str(resolve(args.graph)), seed_path=str(resolve(args.seed)))
                instructions = resolve(args.instructions).read_text(encoding="utf-8")
            if not instructions.strip():
                raise ValueError("Runtime instructions must not be empty")
            journal = Journal(log_dir / (time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]))
            journal.event("configuration", model=config["model"], local=args.local,
                          worker_user=config.get("worker_user"), state_dir=str(state_dir),
                          instructions=instructions)
            print(f"Records: {journal.directory}", file=sys.stderr, flush=True)
            model = OpenAIModel(config["model"], key, config.get("reasoning_effort"))
            runtime = Runtime(model, executor, instructions, journal, limits)
            try:
                result = runtime.run(resume=resume)
            except KeyboardInterrupt:
                journal.event("interrupted")
                print(f"Interrupted. Records: {journal.directory}")
                return 130
            print(json.dumps({**result, "records": str(journal.directory)}))
            return 2 if result["status"] == "paused" else 0
    except (ValueError, TypeError, OSError, RuntimeError) as error:
        print(f"bootstrap: {error}", file=sys.stderr)
        return 1
