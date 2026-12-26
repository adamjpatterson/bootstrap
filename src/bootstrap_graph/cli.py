"""Command-line entry point for instance homes and model execution."""
import argparse
import fcntl
import json
import math
import os
import pwd
import sys
import tempfile
import tomllib
import uuid
from pathlib import Path
from contextlib import contextmanager

from .endpoints import resolve_base_url
from .executor import Executor
from .archives import archive_name, prune_records, validate_count
from .defaults import profile_template, template_path, runtime_text
from .progress import JSONProgress, Progress
from .reflection import validate_reflection_roles
from .host_graph import BOOTSTRAP_TEMPLATE, compile_host_graph, uses_transcript_protocol, validate_execution_instructions
from .retries import RetryPolicy
from .runtime import Journal, Limits, OpenAIModel


def absolute(path):
    return Path(path).expanduser().absolute()


class CollectOption(argparse.Action):
    """Accumulate repeated filters across the root parser and a subcommand."""

    def __call__(self, parser, namespace, value, option_string=None):
        values = parser.repeated_options[self.dest]
        values.append(value)
        setattr(namespace, self.dest, values.copy())


class CLIParser(argparse.ArgumentParser):
    """Keep options usable before or after commands, with focused command help."""

    def parse_args(self, args=None, namespace=None):
        arguments = list(sys.argv[1:] if args is None else args)
        # Subparser errors use the same output contract as the root parser.
        self.json_errors = "--json" in arguments
        self.repeated_options = {"event": [], "tool": []}
        for child in getattr(self, "command_parsers", {}).values():
            child.json_errors = self.json_errors
            child.repeated_options = self.repeated_options
        parsed = super().parse_args(arguments, namespace)
        if parsed.instructions is not None and parsed.system_graph is not None:
            self.error("--instructions and --system-graph are mutually exclusive")
        return parsed

    def error(self, message):
        if getattr(self, "json_errors", False):
            report_error(ValueError(message), True)
            self.exit(2)
        super().error(message)


def report_error(error, as_json=False):
    if as_json:
        JSONProgress()({"status": "error", "error": {"type": type(error).__name__, "message": str(error)}})
    else:
        print(f"bootstrap-graph: {error}", file=sys.stderr)


def records_directory(home, config_path, config, override=None):
    """Use the same records location for execution and read-only inspection."""
    if override is not None:
        return absolute(override)
    configured = config.get("log_dir")
    if configured is None:
        return home / "records"
    if not isinstance(configured, str) or not configured.strip():
        raise ValueError("log_dir must be nonempty text")
    return absolute(config_path.parent / configured)


def inspect_records(args):
    from .records import list_records, select_record, events, summarize
    if args.limit < 0 or (args.cycle is not None and args.cycle < 1):
        raise ValueError("--limit must be nonnegative and --cycle must be positive")
    if any((args.resume, args.workspace, args.graph, args.purpose, args.entry_point,
            args.instructions, args.system_graph, args.state_dir, args.local, args.verbose, args.worker_user)):
        raise ValueError("Record inspection does not accept execution or initialization options")
    if args.command == "runs" and (args.record or args.cycle is not None or args.event or args.tool):
        raise ValueError("runs accepts --limit but no event or record selection")
    if args.command == "summary" and (args.cycle is not None or args.event or args.tool or args.limit):
        raise ValueError("summary accepts --record but no event filters")
    home = absolute(args.home)
    config_path = absolute(args.config) if args.config else home / "runtime.toml"
    if args.log_dir is not None:
        directory = absolute(args.log_dir)
    else:
        if args.config and not config_path.is_file():
            raise ValueError(f"Configuration does not exist: {config_path}")
        config = tomllib.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
        directory = records_directory(home, config_path, config)
    records = list_records(directory, home)
    output = JSONProgress()
    if args.command == "runs":
        output(records[:args.limit] if args.limit else records)
    else:
        record = select_record(records, args.record)
        if args.command == "summary":
            output(summarize(record))
        else:
            for event in events(record["path"], cycle=args.cycle, kinds=args.event,
                                tools=args.tool, limit=args.limit):
                output(event)
                if not output.enabled:
                    break
    return 0


COMMAND_OPTIONS = {
    "init": {"worker_user", "local", "workspace", "state_dir", "purpose", "graph", "instructions", "system_graph"},
    "inspect": {"local", "workspace", "state_dir"},
    "run": {"local", "workspace", "state_dir", "resume", "instructions", "system_graph", "log_dir", "verbose"},
    "migrate": {"local", "workspace", "state_dir", "instructions", "entry_point"},
    "adopt-system-graph": {"local", "workspace", "state_dir", "system_graph"},
    "runs": {"log_dir", "limit"},
    "summary": {"log_dir", "record"},
    "events": {"log_dir", "record", "cycle", "event", "tool", "limit"},
}


def add_options(result, allowed=None):
    def add(*flags, group=None, **kwargs):
        destination = flags[0].removeprefix("--").replace("-", "_")
        # Keep legacy option placement and application validation, while showing
        # only relevant options in each command's help.
        if allowed is not None and destination not in allowed:
            kwargs["help"] = argparse.SUPPRESS
        (group if group is not None else result).add_argument(
            *flags, default=argparse.SUPPRESS, **kwargs)

    add("--record", help="Saved invocation name or path (default: most recent)")
    add("--cycle", type=int, help="Select events from this cycle")
    add("--event", action=CollectOption, help="Select an event type; repeat to include more")
    add("--tool", action=CollectOption, help="Select a tool and its results; repeat to include more")
    add("--limit", type=int, help="Maximum records or matching events (0: all)")
    add("--serve", action="store_true", help="Start the control panel server")
    add("--port", type=int, help="Control panel port (default: choose an available port)")
    add("--bind", help="Control panel listening IP address (default: 127.0.0.1)")
    add("--browse-root", type=Path, help="Initial GUI directory-tree root (default: remembered root or launch directory)")
    add("--open", action="store_true", help="Open the control panel in a browser")
    add("--home", type=Path, help="Instance home (CLI default: .bootstrap; GUI default: none)")
    add("--config", type=Path, help="Override the instance runtime.toml")
    add("--resume", type=Path, help="Resume a paused invocation from its records directory")
    add("--workspace", type=Path, help="Shell workspace (default: <home>/work)")
    add("--graph", type=Path, help="Initial graph file; defaults to a local or bundled graph.ttl")
    add("--purpose", help="Initial purpose for a new instance (init only)")
    add("--entry-point", help="Absolute operation IRI for an explicit legacy migration")
    instruction_source = result.add_mutually_exclusive_group()
    add("--instructions", type=Path, help="Use legacy Markdown instructions", group=instruction_source)
    add("--system-graph", type=Path, help="Use an operator-owned System graph", group=instruction_source)
    add("--state-dir", type=Path, help="Override <home>/state")
    add("--log-dir", type=Path, help="Override <home>/records")
    add("--verbose", action="store_true", help="Print live cycle, API, and tool progress; --json selects JSON Lines on stdout")
    add("--json", action="store_true", help="Machine-readable output and errors; run --verbose streams complete JSON events")
    add("--worker-user", help="Default worker account for new configuration (init or --serve)")
    add("--local", action="store_true", help="Same-user controlled tests; refuses root")


def parser():
    result = CLIParser(prog="bootstrap-graph", description="Bootstrap fresh model contexts from a mutable graph")
    add_options(result)
    commands = result.add_subparsers(dest="command", title="commands")
    result.command_parsers = {}
    for name, options in COMMAND_OPTIONS.items():
        child = commands.add_parser(name, description={
            "init": "Prepare instance inputs for review without starting the model.",
            "inspect": "Read the current Process graph and its revision metadata.",
            "run": "Run from the saved graph, or resume a paused conversation.",
            "migrate": "Explicitly migrate legacy graph state.",
            "adopt-system-graph": "Install graph-form System instructions for an existing instance.",
            "runs": "List this instance's invocation records without starting a worker or model.",
            "summary": "Recompute one invocation's outcomes and counts from its saved journal.",
            "events": "Read complete journal events, optionally filtered by cycle, type, or tool.",
        }[name])
        add_options(child, options | {"home", "config", "json"})
        result.command_parsers[name] = child
    # Root defaults survive subparser parsing; options work before or after a command.
    result.set_defaults(**{name: None for name in (
        "home", "config", "record", "cycle", "port", "bind", "browse_root", "resume",
        "workspace", "graph", "purpose", "entry_point", "instructions", "system_graph", "state_dir", "log_dir", "worker_user")})
    result.set_defaults(serve=False, open=False, verbose=False, json=False, local=False,
                        event=[], tool=[], limit=0)
    return result


def instruction_text(home, source=None, system_source=None, prepare=True, execution_protocol=None):
    system_target = home / "system.ttl"
    legacy_target = home / "instructions.md"
    if system_source is not None:
        return system_graph_text(home, absolute(system_source), prepare=prepare, execution_protocol=execution_protocol)
    if source is None:
        if system_target.exists() or system_target.is_symlink():
            return system_graph_text(home, system_target, prepare=prepare, execution_protocol=execution_protocol)
        if not (legacy_target.exists() or legacy_target.is_symlink()):
            if not prepare:
                raise ValueError("Missing prepared system instructions; run init first")
            local_system = Path.cwd() / "system.ttl"
            local_legacy = Path.cwd() / "instructions.md"
            if local_system.exists() or local_system.is_symlink():
                return system_graph_text(home, local_system, execution_protocol=execution_protocol)
            if local_legacy.exists() or local_legacy.is_symlink():
                source = local_legacy
            else:
                return system_graph_text(home, template_path("system.ttl"), execution_protocol=execution_protocol)
    if execution_protocol == 'turtle_transcript':
        raise ValueError('Turtle transcript execution requires matching System instructions in system.ttl; use --system-graph, or select graph for legacy --instructions')
    target = home / "instructions.md"
    if source is not None:
        path = absolute(source)
    else:
        path = target
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError("Runtime instructions must not be empty")
    if execution_protocol is not None:
        validate_execution_instructions(text, execution_protocol)
    if prepare and not target.exists():
        atomic_write(target, text.encode("utf-8"))
    return text


def system_graph_text(home, source, replace=False, prepare=True, execution_protocol=None):
    text = source.read_text(encoding="utf-8")
    bootstrap = home / "bootstrap.md"
    separate_bootstrap = bootstrap.exists() or bootstrap.is_symlink() or not uses_transcript_protocol(text)
    if separate_bootstrap and not prepare and not bootstrap.is_file():
        raise ValueError("Missing prepared bootstrap.md; run init first")
    bootstrap_source = (bootstrap if bootstrap.exists() or bootstrap.is_symlink() else BOOTSTRAP_TEMPLATE) if separate_bootstrap else None
    instructions = compile_host_graph(text, bootstrap=bootstrap_source)
    if execution_protocol is not None:
        validate_execution_instructions(instructions, execution_protocol)
    if prepare and separate_bootstrap and not (bootstrap.exists() or bootstrap.is_symlink()):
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


def prepare_worker_directories(home, executor):
    """Provision missing direct children without opening worker-owned contents."""
    if os.geteuid() != 0 or not executor.worker_user:
        return
    account = pwd.getpwnam(executor.worker_user)
    descriptor = os.open(home, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(descriptor)
        if info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError("Separate-user initialization requires a root-owned home without group or other write access")
        for path in (executor.state_dir, executor.workspace):
            if path.parent != home:
                continue  # Custom external paths remain explicitly Operator-provisioned.
            try:
                os.mkdir(path.name, mode=0o700, dir_fd=descriptor)
            except FileExistsError:
                continue  # Never change existing ownership or follow a worker-owned link.
            child = os.open(path.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor)
            try:
                os.fchown(child, account.pw_uid, account.pw_gid)
            finally:
                os.close(child)
    finally:
        os.close(descriptor)


def prepare_inputs(home, executor, *, purpose=None, graph=None, instructions=None, system_graph=None, execution_protocol="turtle_transcript"):
    """Prepare missing inputs under the caller's instance lock, without active state."""
    require_graph_execution({"execution_protocol": execution_protocol})
    if graph is None:
        graph = profile_template('graph.ttl', execution_protocol)
    if system_graph is None and instructions is None and not any(
            (home/name).exists() or (home/name).is_symlink() for name in ('system.ttl','instructions.md')):
        legacy = Path.cwd() / 'instructions.md'
        if not (legacy.exists() or legacy.is_symlink()):
            system_graph = profile_template('system.ttl', execution_protocol)
    prepare_worker_directories(home, executor)
    if purpose is not None:
        if not isinstance(purpose, str) or not purpose.strip():
            raise ValueError("Purpose must not be empty")
    instruction_text(home, instructions, system_graph, execution_protocol=execution_protocol)
    if purpose is not None:
        prepare_purpose(home, executor, graph, purpose)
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


def require_graph_execution(config):
    """Keep inspection/configuration repair independent of executable protocol support."""
    if config.get("execution_protocol") not in ("graph", "turtle_transcript"):
        raise ValueError('Execution requires execution_protocol = "graph" or "turtle_transcript". '
                         'Native or unspecified protocols remain available for inspection; '
                         'use the matching older release to execute them. No conversion was made.')


def validate_configuration(config):
    """Validate settings shared by the CLI and control panel without starting work."""
    allowed = {"model", "api_key_env", "reasoning_effort", "worker_user", "workspace",
               "log_dir", "tool_timeout", "output_limit", "max_revisions", "max_records", "base_url",
               "reflection_roles", "execution_protocol", "limits", "api_retries", "retry_initial_delay", "retry_max_delay"}
    unknown = config.keys() - allowed
    if unknown:
        raise ValueError("Unknown configuration fields: " + ", ".join(sorted(unknown)))
    for name in ("model", "api_key_env", "reasoning_effort", "worker_user", "workspace", "log_dir"):
        if name in config and (not isinstance(config[name], str) or not config[name].strip()):
            raise ValueError(f"{name} must be nonempty text")
    if config.get("execution_protocol", "native") not in ("native", "graph", "turtle_transcript"):
        raise ValueError("execution_protocol must be graph, turtle_transcript or native")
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
                                args.verbose, args.record, args.cycle, args.event, args.tool, args.limit)):
            argument_parser.error("--serve accepts only --home, --local, --bind, --port, --browse-root, --open, --worker-user, and --json")
        from .web import serve
        try:
            return serve(args.home, local=args.local or os.geteuid() != 0,
                         port=args.port or 0,
                         bind=args.bind if args.bind is not None else "127.0.0.1",
                         open_browser=args.open, browse_root=args.browse_root,
                         **({"json_output": True} if args.json else {}),
                         **({"worker_user": args.worker_user} if args.worker_user is not None else {}))
        except (ValueError, OSError) as error:
            report_error(error, args.json)
            return 1
    if args.command is None:
        argument_parser.error("choose a command or --serve")
    if args.port is not None or args.open or args.bind is not None or args.browse_root is not None:
        argument_parser.error("--bind, --port, --browse-root, and --open require --serve")
    args.home = args.home or Path(".bootstrap")
    report = interface.report if interface is not None else print
    try:
        if args.command in ("runs", "summary", "events"):
            return inspect_records(args)
        if args.record or args.cycle is not None or args.event or args.tool or args.limit:
            raise ValueError("--record, --cycle, --event, --tool, and --limit are record-inspection options")
        if args.worker_user is not None:
            if args.command != "init":
                raise ValueError("--worker-user is only available with init or --serve; run uses runtime.toml")
            if args.local:
                raise ValueError("Choose --worker-user or --local")
            if not args.worker_user.strip():
                raise ValueError("Worker account must be nonempty text")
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
                    atomic_write(config_path, runtime_text(args.worker_user, template).encode("utf-8"))
        if args.command == "run" and not config_path.is_file():
            raise ValueError(f"Missing prepared configuration: {config_path}; run init first")
        config = tomllib.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() or config_path.is_symlink() else {}
        if args.config and not config_path.exists():
            raise ValueError(f"Configuration does not exist: {config_path}")
        if args.worker_user is not None and config.get("worker_user") != args.worker_user:
            raise ValueError("Existing configuration has a different worker account; edit runtime.toml explicitly")
        base_url, max_records, _reflection_roles, limits, retry_policy = validate_configuration(config)
        if args.command in ("init", "run"):
            require_graph_execution(config)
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
                                      instructions=args.instructions, system_graph=args.system_graph,
                                      execution_protocol=config['execution_protocol'])
            report(json.dumps({"home": str(home), "initial_graph": str(seed)}))
            return 0
        if args.command == "adopt-system-graph":
            with instance_lock(home):
                reject_pending_migration(home)
                state = executor.call("read_state")
                source = absolute(args.system_graph) if args.system_graph else profile_template("system.ttl", config.get("execution_protocol", "graph"))
                system_graph_text(home, source, replace=True, execution_protocol=config.get("execution_protocol"))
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
        log_dir = records_directory(home, config_path, config, args.log_dir)
        log_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        # Operator-owned home lock is independent of the configurable records directory.
        with instance_lock(home):
            reject_pending_migration(home)
            from .graph_runtime import GraphRuntime, load_graph_resume
            transcript = config['execution_protocol'] == 'turtle_transcript'
            runtime_class, resume_loader = GraphRuntime, load_graph_resume
            if transcript:
                from .transcript_runtime import TranscriptRuntime, load_transcript_resume
                runtime_class, resume_loader = TranscriptRuntime, load_transcript_resume
            resume = None
            if args.resume:
                resume = resume_loader(args.resume, executor, config["model"], args.local, base_url=base_url)
                instructions = resume["instructions"]
            else:
                instructions = instruction_text(home, args.instructions, args.system_graph, prepare=False, execution_protocol=config["execution_protocol"])
            if resume is None:
                from .host_graph import validate_execution_instructions
                validate_execution_instructions(instructions, config['execution_protocol'])
                instructions += "\n\n" + template_path('transcript-contract.ttl' if transcript else 'exchange.md').read_text(encoding="utf-8")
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
            if interface is not None:
                human_options.update(human=interface.ask, request=interface.request, send=lambda text: None,
                                     inbox=interface.peek if transcript else interface.drain,
                                     should_stop=interface.stopping.is_set,
                                     sleep=interface.stopping.wait)
            if interface is not None and transcript:
                human_options['inbox_ack'] = interface.acknowledge
            runtime = runtime_class(model, executor, instructions, journal, limits, emit=emit, instance_home=home,
                              retry_policy=retry_policy, **human_options)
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
        if interface is not None:
            report(f"bootstrap-graph: {error}", file=sys.stderr)
        else:
            report_error(error, args.json)
        return 1
