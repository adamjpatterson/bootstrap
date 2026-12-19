"""Command-line entry point for entity homes and model execution."""
import argparse
import fcntl
import json
import os
import sys
import tempfile
import time
import tomllib
import uuid
from pathlib import Path
from contextlib import contextmanager

from .executor import Executor
from .defaults import template_path
from .progress import Progress
from .runtime import Journal, Limits, OpenAIModel, Runtime, load_resume


def absolute(path):
    return Path(path).expanduser().absolute()


def parser():
    result = argparse.ArgumentParser(prog="bootstrap-graph", description="Bootstrap fresh model contexts from a mutable graph")
    result.add_argument("command", choices=("init", "inspect", "run", "migrate"))
    result.add_argument("--home", type=Path, default=Path(".bootstrap"), help="Entity home (default: .bootstrap)")
    result.add_argument("--config", type=Path, help="Override the entity runtime.toml")
    result.add_argument("--resume", type=Path, help="Resume a paused invocation from its records directory")
    result.add_argument("--workspace", type=Path, help="Shell workspace (default: <home>/work)")
    result.add_argument("--graph", type=Path, help="Initial graph file; defaults to a local or bundled graph.ttl")
    result.add_argument("--entry-point", help="Absolute operation IRI for an explicit legacy migration")
    result.add_argument("--instructions", type=Path, help="Override the entity instructions.md")
    result.add_argument("--state-dir", type=Path, help="Override <home>/state")
    result.add_argument("--log-dir", type=Path, help="Override <home>/records")
    result.add_argument("--verbose", action="store_true", help="Print live cycle, API, and tool progress to stderr")
    result.add_argument("--local", action="store_true", help="Same-user controlled tests; refuses root")
    return result


def instruction_text(home, source=None):
    target = home / "instructions.md"
    if source is not None:
        path = absolute(source)
    elif target.exists():
        path = target
    else:
        path = template_path("instructions.md")
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError("Runtime instructions must not be empty")
    if not target.exists():
        target.write_text(text, encoding="utf-8")
        target.chmod(0o600)
    return text


def atomic_write(target, data):
    descriptor, temporary = tempfile.mkstemp(prefix=".pending-", dir=target.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        directory = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(temporary).unlink(missing_ok=True)


@contextmanager
def entity_lock(home):
    with (home / ".runtime.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("Another Host owns this entity home") from error
        yield


def reject_pending_migration(home):
    if (home / ".migration.json").exists():
        raise ValueError("Migration recovery is pending; rerun the migrate command before init or run")


def clear_migration(path):
    path.unlink()
    descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def recover_migration(home, executor):
    """Reconcile a durable operator-owned intent with worker-owned commit evidence."""
    path = home / ".migration.json"
    intent = json.loads(path.read_text(encoding="utf-8"))
    try:
        state = executor.call("migration_status")
    except Exception as error:
        raise RuntimeError("Migration recovery is pending; restore worker access and rerun migrate") from error
    target = home / "instructions.md"
    if state.get("format_version") == 2 and state.get("migration_id") == intent["migration_id"]:
        atomic_write(target, intent["instructions_after"].encode("utf-8"))
        clear_migration(path)
        return state
    if state.get("revision") == intent["previous_revision"] and state.get("format_version") == intent["previous_format"]:
        previous = intent["instructions_before_hex"]
        if previous is None:
            target.unlink(missing_ok=True)
        else:
            atomic_write(target, bytes.fromhex(previous))
        clear_migration(path)
        return None
    raise ValueError("Migration outcome is unresolved; pending recovery blocks execution. Inspect the entity before retrying migrate")


def migrate_entity(home, executor, source, entry_point):
    pending = home / ".migration.json"
    if pending.exists():
        state = recover_migration(home, executor)
        if state is None:
            raise ValueError("Previous migration did not commit; original instructions restored. Retry migrate to begin again")
        return state
    text = absolute(source).read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError("Migration instructions must not be empty")
    before = executor.call("migration_status")
    if before.get("format_version") == 2:
        raise ValueError("Entity already uses graph-only state")
    if before.get("format_version") not in (None, 1):
        raise ValueError("Unsupported legacy state format")
    target = home / "instructions.md"
    intent = {"migration_id": uuid.uuid4().hex,
              "previous_revision": before["revision"], "previous_format": before.get("format_version"),
              "instructions_before_hex": target.read_bytes().hex() if target.exists() else None,
              "instructions_after": text}
    atomic_write(pending, (json.dumps(intent, ensure_ascii=False) + "\n").encode("utf-8"))
    try:
        atomic_write(target, text.encode("utf-8"))
        state = executor.call("migrate_state", entry_point=entry_point,
                              expected_revision=before["revision"], migration_id=intent["migration_id"])
    except Exception:
        # A failed response does not imply a failed commit. Keep the durable intent
        # if the worker cannot tell us which revision is active.
        recovered = recover_migration(home, executor)
        if recovered is not None:
            return recovered
        raise
    clear_migration(pending)
    return state


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.resume and args.command != "run":
            raise ValueError("--resume is only available with run")
        if args.entry_point and args.command != "migrate":
            raise ValueError("--entry-point is only available with migrate")
        if args.command == "migrate" and (not args.entry_point or not args.instructions):
            raise ValueError("migrate requires --entry-point and an explicit --instructions file")
        home = absolute(args.home)
        config_path = absolute(args.config) if args.config else home / "runtime.toml"
        if args.command in ("init", "run") and not args.config and not args.resume and not config_path.exists() and not config_path.is_symlink():
            home.mkdir(parents=True, exist_ok=True, mode=0o755)
            with entity_lock(home):
                reject_pending_migration(home)
                if not config_path.exists() and not config_path.is_symlink():
                    template = template_path("runtime.example.toml")
                    atomic_write(config_path, template.read_bytes())
        config = tomllib.loads(config_path.read_text()) if config_path.exists() else {}
        if args.config and not config_path.exists():
            raise ValueError(f"Configuration does not exist: {config_path}")
        allowed = {"model", "api_key_env", "reasoning_effort", "worker_user", "workspace",
                   "log_dir", "tool_timeout", "output_limit", "limits"}
        unknown = config.keys() - allowed
        if unknown:
            raise ValueError("Unknown configuration fields: " + ", ".join(sorted(unknown)))
        if args.workspace:
            workspace = absolute(args.workspace)
        elif config.get("workspace"):
            workspace = absolute(config_path.parent / config["workspace"])
        else:
            workspace = home / "work"
        state_dir = absolute(args.state_dir) if args.state_dir else home / "state"
        if not args.state_dir and (home / "current").exists() and not (state_dir / "current").exists():
            raise ValueError("Existing state is directly under the home; move it into state/ or select --state-dir explicitly")
        executor = Executor(workspace, state_dir, config.get("worker_user"), args.local,
                            config.get("tool_timeout", 60), config.get("output_limit", 32000))
        limits = Limits(**config.get("limits", {})).validate()
        if args.command == "inspect":
            print(json.dumps(executor.call("read_state"), ensure_ascii=False, indent=2))
            return 0
        home.mkdir(parents=True, exist_ok=True, mode=0o755)
        if args.command == "init":
            with entity_lock(home):
                reject_pending_migration(home)
                instruction_text(home, args.instructions)
                executor.call("prepare_workspace")
                state = executor.call("initialize", graph_path=str(absolute(args.graph) if args.graph is not None else template_path("graph.ttl")))
            print(json.dumps({"home": str(home), "revision": state["revision"], "state_dir": str(state_dir)}))
            return 0
        if args.command == "migrate":
            with entity_lock(home):
                state = migrate_entity(home, executor, args.instructions, args.entry_point)
            print(json.dumps({"home": str(home), "revision": state["revision"], "state_dir": str(state_dir)}))
            return 0
        reject_pending_migration(home)
        if not config.get("model"):
            raise ValueError(f"Set model in {home / 'runtime.toml'}, or provide --config")
        key = os.environ.get(config.get("api_key_env", "OPENAI_API_KEY"))
        if not key:
            raise ValueError("The configured API key environment variable is not set")
        configured_logs = config.get("log_dir")
        log_dir = absolute(args.log_dir) if args.log_dir else (
            absolute(config_path.parent / configured_logs) if configured_logs else home / "records")
        log_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        # Operator-owned home lock is independent of the configurable records directory.
        with entity_lock(home):
            reject_pending_migration(home)
            resume = None
            if args.resume:
                resume = load_resume(args.resume, executor, config["model"], args.local)
                instructions = resume["instructions"]
            else:
                instructions = instruction_text(home, args.instructions)
                executor.call("prepare_workspace")
                executor.call("initialize", graph_path=str(absolute(args.graph) if args.graph is not None else template_path("graph.ttl")))
            journal = Journal(log_dir / (time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]),
                              observer=Progress(sys.stderr) if args.verbose else None)
            journal.event("configuration", model=config["model"], local=args.local, home=str(home),
                          worker_user=config.get("worker_user"), state_dir=str(state_dir),
                          workspace=str(workspace), instructions=instructions, config=config)
            print(f"Records: {journal.directory}", file=sys.stderr, flush=True)
            model = OpenAIModel(config["model"], key, config.get("reasoning_effort"))
            emit = (lambda text: print(text, file=sys.stderr, flush=True)) if args.verbose else print
            runtime = Runtime(model, executor, instructions, journal, limits, emit=emit, entity_home=home)
            try:
                result = runtime.run(resume=resume)
            except KeyboardInterrupt:
                journal.event("interrupted")
                print(f"Interrupted. Records: {journal.directory}")
                return 130
            print(json.dumps({**result, "home": str(home), "records": str(journal.directory)}))
            return 2 if result["status"] == "paused" else 0
    except (ValueError, TypeError, OSError, RuntimeError) as error:
        print(f"bootstrap-graph: {error}", file=sys.stderr)
        return 1
