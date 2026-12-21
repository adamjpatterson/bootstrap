"""Command-line entry point for instance homes and model execution."""
import argparse
import fcntl
import json
import math
import os
import sys
import tempfile
import tomllib
import uuid
from pathlib import Path
from contextlib import contextmanager

from .endpoints import resolve_base_url
from .executor import Executor
from .archives import archive_name, prune_records, validate_count
from .defaults import template_path
from .progress import JSONProgress, Progress
from .human import ask_human
from .reflection import validate_reflection_roles
from .host_graph import BOOTSTRAP_TEMPLATE, compile_host_graph
from .retries import RetryPolicy
from .runtime import Journal, Limits, OpenAIModel, Runtime, load_resume


def absolute(path):
    return Path(path).expanduser().absolute()


def parser():
    result = argparse.ArgumentParser(prog="bootstrap-graph", description="Bootstrap fresh model contexts from a mutable graph")
    result.add_argument("command", nargs="?", choices=("init", "inspect", "run", "migrate", "adopt-system-graph"))
    result.add_argument("--serve", action="store_true", help="Start the control panel server")
    result.add_argument("--port", type=int, help="Control panel port (default: choose an available port)")
    result.add_argument("--bind", help="Control panel listening IP address (default: 127.0.0.1)")
    result.add_argument("--browse-root", type=Path, help="Initial GUI directory-tree root (default: remembered root or launch directory)")
    result.add_argument("--open", action="store_true", help="Open the control panel in a browser")
    result.add_argument("--home", type=Path, help="Instance home (CLI default: .bootstrap; GUI default: none)")
    result.add_argument("--config", type=Path, help="Override the instance runtime.toml")
    result.add_argument("--resume", type=Path, help="Resume a paused invocation from its records directory")
    result.add_argument("--workspace", type=Path, help="Shell workspace (default: <home>/work)")
    result.add_argument("--graph", type=Path, help="Initial graph file; defaults to a local or bundled graph.ttl")
    result.add_argument("--purpose", help="Initial purpose for a new instance (init only)")
    result.add_argument("--entry-point", help="Absolute operation IRI for an explicit legacy migration")
    instruction_source = result.add_mutually_exclusive_group()
    instruction_source.add_argument("--instructions", type=Path, help="Use legacy Markdown instructions")
    instruction_source.add_argument("--system-graph", type=Path, help="Use an operator-owned System graph")
    result.add_argument("--state-dir", type=Path, help="Override <home>/state")
    result.add_argument("--log-dir", type=Path, help="Override <home>/records")
    result.add_argument("--verbose", action="store_true", help="Print live cycle, API, and tool progress; --json selects JSON Lines on stdout")
    result.add_argument("--json", action="store_true", help="Use JSON output; with --verbose, stream complete events as JSON Lines on stdout")
    result.add_argument("--local", action="store_true", help="Same-user controlled tests; refuses root")
    return result


def instruction_text(home, source=None, system_source=None, prepare=True):
    system_target = home / "system.ttl"
    legacy_target = home / "instructions.md"
    if system_source is not None:
        return system_graph_text(home, absolute(system_source), prepare=prepare)
    if source is None:
        if system_target.exists() or system_target.is_symlink():
            return system_graph_text(home, system_target, prepare=prepare)
        if not (legacy_target.exists() or legacy_target.is_symlink()):
            if not prepare:
                raise ValueError("Missing prepared system instructions; run init first")
            local_system = Path.cwd() / "system.ttl"
            local_legacy = Path.cwd() / "instructions.md"
            if local_system.exists() or local_system.is_symlink():
                return system_graph_text(home, local_system)
            if local_legacy.exists() or local_legacy.is_symlink():
                source = local_legacy
            else:
                return system_graph_text(home, template_path("system.ttl"))
    target = home / "instructions.md"
    if source is not None:
        path = absolute(source)
    else:
        path = target
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError("Runtime instructions must not be empty")
    if prepare and not target.exists():
        atomic_write(target, text.encode("utf-8"))
    return text


def system_graph_text(home, source, replace=False, prepare=True):
    text = source.read_text(encoding="utf-8")
    bootstrap = home / "bootstrap.md"
    if not prepare and not bootstrap.is_file():
        raise ValueError("Missing prepared bootstrap.md; run init first")
    bootstrap_source = bootstrap if bootstrap.exists() or bootstrap.is_symlink() else BOOTSTRAP_TEMPLATE
    instructions = compile_host_graph(text, bootstrap=bootstrap_source)
    if prepare and not (bootstrap.exists() or bootstrap.is_symlink()):
        atomic_write(bootstrap, bootstrap_source.read_bytes())
    target = home / "system.ttl"
    if prepare and (replace or not (target.exists() or target.is_symlink())):
        atomic_write(target, text.encode("utf-8"))
    return instructions


def initialize_state(home, executor, source=None, prepared=False):
    """Expose the starting graph without privileged reads of external graph files."""
    seed = home / "initial-graph.ttl"
    state = executor.call("read_state_optional")
    if state is None:
        if source is not None:
            state = executor.call("initialize", graph_path=str(absolute(source)))
        elif seed.exists() or seed.is_symlink():
            # The home and this input belong to the Operator, not the worker.
            state = executor.call("initialize", graph_text=seed.read_text(encoding="utf-8"),
                                  base_iri=seed.absolute().as_uri())
        else:
            if prepared:
                raise ValueError("Missing prepared initial-graph.ttl; run init first")
            state = executor.call("initialize", graph_path=str(template_path("graph.ttl")))
    if not prepared and state.get("parent") is None and not (seed.exists() or seed.is_symlink()):
        # Copy validated worker-returned text, not the external source with Host privileges.
        # This also recovers a failed input-copy write after the initial state committed.
        atomic_write(seed, state["graph"].encode("utf-8"))
    return state


def prepare_purpose(home, executor, source, purpose):
    """Create a purpose-specific seed without replacing existing inputs or state."""
    seed = home / "initial-graph.ttl"
    if seed.exists() or seed.is_symlink():
        raise ValueError("--purpose requires a new starting graph; initial-graph.ttl already exists")
    source = absolute(source) if source is not None else template_path("graph.ttl")
    initial = executor.call("read_graph_input", graph_path=str(source), purpose=purpose)
    atomic_write(seed, initial["graph"].encode("utf-8"))


def prepare_inputs(home, executor, *, purpose=None, graph=None, instructions=None, system_graph=None):
    """Prepare missing inputs under the caller's instance lock, without active state."""
    if purpose is not None:
        if not isinstance(purpose, str) or not purpose.strip():
            raise ValueError("Purpose must not be empty")
        prepare_purpose(home, executor, graph, purpose)
    instruction_text(home, instructions, system_graph)
    seed = home / "initial-graph.ttl"
    if not (seed.exists() or seed.is_symlink()):
        source = absolute(graph) if graph is not None else template_path("graph.ttl")
        initial = executor.call("read_graph_input", graph_path=str(source))
        atomic_write(seed, initial["graph"].encode("utf-8"))
    return seed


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
def instance_lock(home):
    with (home / ".runtime.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("Another Host owns this instance home") from error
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
    raise ValueError("Migration outcome is unresolved; pending recovery blocks execution. Inspect the instance before retrying migrate")


def migrate_instance(home, executor, source, entry_point):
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
        raise ValueError("Instance already uses graph-only state")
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


def validate_configuration(config):
    """Validate settings shared by the CLI and control panel without starting work."""
    allowed = {"model", "api_key_env", "reasoning_effort", "worker_user", "workspace",
               "log_dir", "tool_timeout", "output_limit", "max_revisions", "max_records", "base_url",
               "reflection_roles", "limits", "api_retries", "retry_initial_delay", "retry_max_delay"}
    unknown = config.keys() - allowed
    if unknown:
        raise ValueError("Unknown configuration fields: " + ", ".join(sorted(unknown)))
    for name in ("model", "api_key_env", "reasoning_effort", "worker_user", "workspace", "log_dir"):
        if name in config and (not isinstance(config[name], str) or not config[name].strip()):
            raise ValueError(f"{name} must be nonempty text")
    timeout = config.get("tool_timeout", 60)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("tool_timeout must be positive and finite")
    output_limit = config.get("output_limit", 32000)
    if type(output_limit) is not int or output_limit <= 0:
        raise ValueError("output_limit must be a positive integer")
    validate_count(config.get("max_revisions", 0), "max_revisions")
    base_url = resolve_base_url(config.get("base_url"))
    max_records = validate_count(config.get("max_records", 0), "max_records")
    reflection_roles = validate_reflection_roles(config.get("reflection_roles", ["user"]))
    limits = Limits(**config.get("limits", {})).validate()
    retry_policy = RetryPolicy(**{name: config[name] for name in RetryPolicy.__dataclass_fields__
                                  if name in config}).validate()
    return base_url, max_records, reflection_roles, limits, retry_policy


def main(argv=None, *, interface=None):
    argument_parser = parser()
    args = argument_parser.parse_args(argv)
    if args.serve:
        if args.command or any((args.config, args.resume, args.workspace, args.graph,
                                args.purpose, args.entry_point, args.instructions,
                                args.system_graph, args.state_dir, args.log_dir,
                                args.verbose, args.json)):
            argument_parser.error("--serve accepts only --home, --local, --bind, --port, --browse-root, and --open")
        from .web import serve
        try:
            return serve(args.home, local=args.local or os.geteuid() != 0,
                         port=args.port or 0,
                         bind=args.bind if args.bind is not None else "127.0.0.1",
                         open_browser=args.open, browse_root=args.browse_root)
        except (ValueError, OSError) as error:
            print(f"bootstrap-graph: {error}", file=sys.stderr)
            return 1
    if args.command is None:
        argument_parser.error("choose a command or --serve")
    if args.port is not None or args.open or args.bind is not None or args.browse_root is not None:
        argument_parser.error("--bind, --port, --browse-root, and --open require --serve")
    args.home = args.home or Path(".bootstrap")
    report = interface.report if interface is not None else print
    try:
        if args.purpose is not None:
            if args.command != "init":
                raise ValueError("--purpose is only available with init")
            if not args.purpose.strip():
                raise ValueError("Purpose must not be empty")
        if args.command == "run" and args.graph is not None:
            raise ValueError("--graph is an init input; run init --graph first")
        if args.resume and args.command != "run":
            raise ValueError("--resume is only available with run")
        if args.entry_point and args.command != "migrate":
            raise ValueError("--entry-point is only available with migrate")
        if args.command == "migrate" and (not args.entry_point or not args.instructions):
            raise ValueError("migrate requires --entry-point and an explicit --instructions file")
        if args.system_graph and args.command not in ("init", "run", "adopt-system-graph"):
            raise ValueError("--system-graph is supported by init, run, and adopt-system-graph")
        if args.resume and args.system_graph:
            raise ValueError("Resume uses the saved instructions; omit --system-graph")
        if args.command == "adopt-system-graph" and args.instructions:
            raise ValueError("adopt-system-graph requires a System graph, not --instructions")
        home = absolute(args.home)
        config_path = absolute(args.config) if args.config else home / "runtime.toml"
        if args.command == "init" and not args.config and not config_path.exists() and not config_path.is_symlink():
            home.mkdir(parents=True, exist_ok=True, mode=0o755)
            with instance_lock(home):
                reject_pending_migration(home)
                if not config_path.exists() and not config_path.is_symlink():
                    template = template_path("runtime.example.toml")
                    atomic_write(config_path, template.read_bytes())
        if args.command == "run" and not config_path.is_file():
            raise ValueError(f"Missing prepared configuration: {config_path}; run init first")
        config = tomllib.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() or config_path.is_symlink() else {}
        if args.config and not config_path.exists():
            raise ValueError(f"Configuration does not exist: {config_path}")
        base_url, max_records, reflection_roles, limits, retry_policy = validate_configuration(config)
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
                            config.get("tool_timeout", 60), config.get("output_limit", 32000),
                            max_revisions=config.get("max_revisions", 0))
        if args.command == "inspect":
            report(json.dumps(executor.call("read_state"), ensure_ascii=False, indent=2))
            return 0
        if args.command == "run":
            if not home.is_dir():
                raise ValueError("Missing instance home; run init first")
            if not args.resume:
                system = home / "system.ttl"
                legacy = home / "instructions.md"
                if not (system.exists() or system.is_symlink() or legacy.exists() or legacy.is_symlink()):
                    raise ValueError("Missing prepared system instructions; run init first")
        else:
            home.mkdir(parents=True, exist_ok=True, mode=0o755)
        if args.command == "init":
            with instance_lock(home):
                reject_pending_migration(home)
                seed = prepare_inputs(home, executor, purpose=args.purpose, graph=args.graph,
                                      instructions=args.instructions, system_graph=args.system_graph)
            report(json.dumps({"home": str(home), "initial_graph": str(seed)}))
            return 0
        if args.command == "adopt-system-graph":
            with instance_lock(home):
                reject_pending_migration(home)
                state = executor.call("read_state")
                source = absolute(args.system_graph) if args.system_graph else template_path("system.ttl")
                system_graph_text(home, source, replace=True)
            report(json.dumps({"home": str(home), "revision": state["revision"],
                              "system_graph": str(home / "system.ttl")}))
            return 0
        if args.command == "migrate":
            with instance_lock(home):
                state = migrate_instance(home, executor, args.instructions, args.entry_point)
                if state.get("retention_warning"):
                    report(state["retention_warning"], file=sys.stderr)
            report(json.dumps({"home": str(home), "revision": state["revision"], "state_dir": str(state_dir)}))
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
        with instance_lock(home):
            reject_pending_migration(home)
            resume = None
            if args.resume:
                resume = load_resume(args.resume, executor, config["model"], args.local, base_url=base_url)
                instructions = resume["instructions"]
            else:
                instructions = instruction_text(home, args.instructions, args.system_graph, prepare=False)
            json_output = JSONProgress(sys.stdout) if args.json else None
            progress = (json_output if args.json else Progress(sys.stderr)) if args.verbose else None
            if interface is not None:
                progress = interface.observe
            journal = Journal(log_dir / archive_name(), observer=progress)
            journal.start(home, resume_source=resume["source"] if resume else None)
            executor.invocation_id = journal.directory.name
            journal.event("configuration", model=config["model"], base_url=base_url, local=args.local, home=str(home),
                          invocation_id=journal.directory.name,
                          resume_source=resume["source"] if resume else None,
                          worker_user=config.get("worker_user"), state_dir=str(state_dir),
                          workspace=str(workspace), instructions=instructions, config=config)
            if resume is None:
                initialized = initialize_state(home, executor, prepared=True)
                journal.event("state_ready", revision=initialized["revision"], invocation_id=journal.directory.name)
                if initialized.get("retention_warning"):
                    report(initialized["retention_warning"], file=sys.stderr)
                executor.call("prepare_workspace")
            report(f"Records: {journal.directory}", file=sys.stderr, flush=True)
            model = OpenAIModel(config["model"], key, config.get("reasoning_effort"), base_url=base_url)
            emit = interface.emit if interface is not None else (
                (lambda text: None) if args.json else (progress.line if progress is not None else print))
            human_options = {}
            if args.json:
                # Keep prompts off the machine-readable output stream.
                human_options["human"] = lambda question, timeout: ask_human(question, timeout, stdout=sys.stderr)
            if interface is not None:
                human_options.update(human=interface.ask, request=interface.request, send=lambda text: None,
                                     inbox=interface.drain,
                                     should_stop=interface.stopping.is_set,
                                     sleep=interface.stopping.wait)
            runtime = Runtime(model, executor, instructions, journal, limits, emit=emit, instance_home=home,
                              reflection_roles=reflection_roles, retry_policy=retry_policy, **human_options)
            try:
                result = runtime.run(resume=resume)
            except KeyboardInterrupt:
                journal.event("interrupted")
                if json_output is not None:
                    json_output.result({"status": "interrupted", "reason": "interrupted",
                                        "calls": runtime.calls, "home": str(home),
                                        "records": str(journal.directory)}, streaming=args.verbose)
                else:
                    report(f"Interrupted. Records: {journal.directory}")
                return 130
            finally:
                client = getattr(model, "client", None)
                if client is not None:
                    client.close()
            try:
                journal.finish(result["status"])
                prune_records(log_dir, home, journal.directory, max_records,
                              resume_source=resume["source"] if resume else None)
            except Exception as error:
                warning = f"Run outcome unchanged; execution-record retention failed: {type(error).__name__}: {error}"
                try:
                    report(warning, file=sys.stderr)
                except (OSError, ValueError):
                    pass
                try:
                    journal.event("record_retention_warning", warning=warning)
                except (OSError, ValueError):
                    pass
            payload = {**result, "home": str(home), "records": str(journal.directory)}
            if interface is not None:
                interface.completed(payload)
            if json_output is not None:
                json_output.result(payload, streaming=args.verbose)
            else:
                report(json.dumps(payload))
            return 2 if result["status"] == "paused" else 0
    except (ValueError, TypeError, OSError, RuntimeError) as error:
        report(f"bootstrap-graph: {error}", file=sys.stderr)
        return 1
