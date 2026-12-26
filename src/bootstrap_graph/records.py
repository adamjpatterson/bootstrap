"""Read Host invocation records without launching a model or worker."""
from collections import Counter, deque
import json
import math
import stat
from pathlib import Path


def _object(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def list_records(directory, instance_home=None, limit=0):
    """List newest names first, attributing shared logs by their recorded owner.

    The instance's own records directory can include legacy or relocated records.
    A shared log directory requires ownership metadata matching this home.
    """
    directory = Path(directory).absolute()
    home = Path(instance_home).absolute() if instance_home is not None else None
    try:
        mode = directory.stat().st_mode
    except FileNotFoundError:
        return []
    if not stat.S_ISDIR(mode):
        raise NotADirectoryError(f"Records path is not a directory: {directory}")
    result = []
    for folder in sorted(directory.iterdir(), reverse=True):
        if not folder.is_dir() or not (folder / "events.jsonl").is_file():
            continue
        metadata = _object(folder / "record.json")
        owner = metadata.get("instance_home")
        if home is not None and directory.resolve() != (home / "records").resolve():
            if not isinstance(owner, str) or Path(owner).resolve() != home.resolve():
                continue
        created = metadata.get("created_at")
        if isinstance(created, bool) or not isinstance(created, (int, float)) or not math.isfinite(created):
            created = None
        status = metadata.get("status", "unknown")
        if status not in ("running", "paused", "stopped", "waiting", "interrupted", "error"):
            status = "unknown"
        checkpoint = _object(folder / "checkpoint.json")
        result.append({"path": str(folder), "name": folder.name,
                       "resumable": (checkpoint.get("status") == "paused"
                                     and checkpoint.get("state_format") == 2
                                     and checkpoint.get("execution_policy") in {"graph_exchange_v1", "turtle_transcript_v1"}
                                     and checkpoint.get("reason") in {"operator_stop", "run_call_limit", "cycle_call_limit", "cycle_limit", "input_size_limit", "api_error"}),
                       "execution_policy": checkpoint.get('execution_policy'),
                       "created_at": created, "status": status})
        if limit and len(result) >= limit:
            break
    return result


def select_record(records, name=None):
    if not records:
        raise ValueError("No invocation records found for this instance")
    if name is None:
        return records[0]
    for record in records:
        if name == record["name"] or str(Path(name).expanduser().absolute()) == record["path"]:
            return record
    raise ValueError("Select an invocation name or path from this instance's runs")


def events(record, *, cycle=None, kinds=(), tools=(), limit=0):
    """Stream complete journal objects; an unfinished final line is not an event.

    Tool filters correlate native call IDs, rather than attributing surrounding
    API calls to a tool. A limit retains the last matching events in file order.
    """
    selected_tools = set(tools)
    selected_kinds = set(kinds)
    call_tools = {}
    request_tools = {}
    message_tools = {}
    tail = deque(maxlen=limit) if limit else None
    with (Path(record) / "events.jsonl").open("rb") as stream:
        for number, line in enumerate(stream, 1):
            if not line.endswith(b"\n"):
                break
            try:
                event = json.loads(line)
                if not isinstance(event, dict) or not isinstance(event.get("event"), str):
                    raise ValueError("Expected a journal event object")
            except (UnicodeError, ValueError) as error:
                raise ValueError(f"Invalid journal event at line {number}") from error
            tool = event.get("tool")
            if event["event"] == "tool_requested" and isinstance(tool, dict):
                call_tools[(event.get("cycle"), tool.get("call_id"))] = tool.get("name")
            identifier = event.get("call_id", event.get("source_call_id"))
            tool_name = tool.get("name") if isinstance(tool, dict) else call_tools.get((event.get("cycle"), identifier))
            if event["event"] == "human_request":
                request_tools[(event.get("cycle"), event.get("request_id"))] = tool_name
            elif event["event"] == "human_reply_received":
                tool_name = request_tools.get((event.get("cycle"), event.get("request_id")))
            elif event["event"] == "message_sent":
                message_tools[event.get("message_id")] = tool_name
            elif event["event"] == "message_output_unavailable":
                tool_name = message_tools.get(event.get("message_id"))
            if cycle is not None and event.get("cycle") != cycle:
                continue
            if selected_kinds and event["event"] not in selected_kinds:
                continue
            if selected_tools and tool_name not in selected_tools:
                continue
            if tail is not None:
                tail.append(event)
            else:
                yield event
    if tail is not None:
        yield from tail


def summarize(record):
    """Recompute counts and the last recorded outcome without exposing payloads."""
    counts, tool_counts = Counter(), Counter()
    cycles, revisions = set(), set()
    failed_tools = 0
    outcome = None
    for event in events(record["path"]):
        kind = event["event"]
        counts[kind] += 1
        if type(event.get("cycle")) is int:
            cycles.add(event["cycle"])
        revision = event.get("revision")
        if isinstance(revision, str):
            revisions.add(revision)
        result = event.get("result", {})
        if isinstance(result, dict) and isinstance(result.get("result"), dict):
            saved_revision = result["result"].get("revision")
            if isinstance(saved_revision, str):
                revisions.add(saved_revision)
        if kind == "tool_requested" and isinstance(event.get("tool"), dict):
            tool_counts[event["tool"].get("name", "unknown")] += 1
        if kind == "tool_result" and isinstance(event.get("result"), dict) and event["result"].get("ok") is False:
            failed_tools += 1
        if kind in ("paused", "stopped", "interrupted"):
            outcome = {key: event[key] for key in ("event", "reason", "calls", "cycle", "time") if key in event}
    return {"record": record, "event_counts": dict(counts), "tool_counts": dict(tool_counts),
            "api_attempts": counts["api_request"] + counts["api_requested"],
            "cycles": sorted(cycles), "revisions": sorted(revisions),
            "failed_tools": failed_tools, "last_outcome": outcome}
