"""Trusted tool implementation. Execute this file as the worker, with Python -I.

All reads of worker-controlled paths happen here, including initial graph loading.
The API process never opens those paths with its own privileges.
"""
import fcntl
import json
import os
import signal
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from rdflib import BNode, Graph


def parse_graph(text, base=None):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("The graph must contain Turtle statements")
    graph = Graph().parse(data=text, format="turtle", publicID=base or "https://bootstrap.invalid/")
    if not len(graph):
        raise ValueError("The graph must contain at least one triple")
    return graph


def validate(state):
    if not isinstance(state.get("seed"), str) or not state["seed"].strip():
        raise ValueError("The seed must be nonempty text")
    parse_graph(state["graph"], base=state.get("base_iri"))
    return state


def atomic_json(path, value):
    data = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    fd, temporary = tempfile.mkstemp(prefix=".pending-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def load_state(current):
    # Resolve once so a concurrent pointer switch cannot mix two revisions.
    revision = current.resolve(strict=True)
    metadata = json.loads((revision / "metadata.json").read_text(encoding="utf-8"))
    seed_path = revision / "bootstrap.md"
    if not seed_path.exists():
        seed_path = revision / "bootstrap.txt"
    return validate({**metadata, "graph": (revision / "graph.ttl").read_text(encoding="utf-8"),
                     "seed": seed_path.read_text(encoding="utf-8")})


def save_state(directory, graph, seed, parent, reason, base_iri=None):
    state = validate({"revision": uuid.uuid4().hex, "parent": parent,
                      "graph": graph, "seed": seed, "reason": reason, "base_iri": base_iri})
    revisions = directory / "revisions"
    revisions.mkdir(exist_ok=True, mode=0o700)
    revision = revisions / state["revision"]
    revision.mkdir(mode=0o700)
    for name, text in (("graph.ttl", graph), ("bootstrap.md", seed)):
        with (revision / name).open("w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
    atomic_json(revision / "metadata.json", {k: v for k, v in state.items() if k not in ("graph", "seed")})
    descriptor = os.open(revisions, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    # One atomic pointer switch activates both files. Incomplete archives are harmless.
    pending = directory / (".current-" + state["revision"])
    try:
        pending.symlink_to(Path("revisions") / state["revision"], target_is_directory=True)
        os.replace(pending, directory / "current")
        descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    finally:
        if pending.is_symlink():
            pending.unlink()
    return state


def state_action(request):
    directory = Path(request["state_dir"])
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (directory / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        current = directory / "current"
        action = request["action"]
        if action == "initialize":
            if current.exists():
                return load_state(current)
            graph_path = Path(request["graph_path"])
            graph = graph_path.read_text(encoding="utf-8")
            base = graph_path.absolute().as_uri()
            parse_graph(graph, base=base)
            graph = f"@base <{base}> .\n" + graph
            seed = Path(request["seed_path"]).read_text(encoding="utf-8")
            return save_state(directory, graph, seed, None, "initial import", base)
        if not current.exists():
            raise ValueError("State has not been initialized")
        state = load_state(current)
        if action == "read_state":
            return state
        if action != "update_state":
            raise ValueError("Unknown state operation")
        args = request["arguments"]
        if args["expected_revision"] != state["revision"]:
            raise ValueError("Revision conflict: read_state before retrying")
        graph = parse_graph(state["graph"], base=state.get("base_iri"))
        replacement = args.get("graph_turtle")
        add = args.get("add_turtle") or ""
        remove = args.get("remove_turtle") or ""
        if replacement is not None:
            if add or remove:
                raise ValueError("Use graph_turtle or a patch, not both")
            parse_graph(replacement, base=state.get("base_iri"))
            base = state.get("base_iri")
            graph_text = (f"@base <{base}> .\n" if base else "") + replacement
        elif add or remove:
            patches = []
            for text in (remove, add):
                patch = parse_graph(text, base=state.get("base_iri")) if text.strip() else Graph()
                if any(isinstance(term, BNode) for triple in patch for term in triple):
                    raise ValueError("Blank nodes require graph_turtle replacement")
                patches.append(patch)
            removed, added = patches
            if any(triple not in graph for triple in removed):
                raise ValueError("A removal triple is absent; no changes saved")
            for triple in removed:
                graph.remove(triple)
            for triple in added:
                graph.add(triple)
            graph_text = graph.serialize(format="turtle", base=state.get("base_iri"))
        else:
            graph_text = state["graph"]
        seed = state["seed"] if args.get("seed") is None else args["seed"]
        return save_state(directory, graph_text, seed, state["revision"], args["reason"], state.get("base_iri"))


def shell_action(request):
    args = request["arguments"]
    limit = request["output_limit"]
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        process = subprocess.Popen(["/bin/bash", "--noprofile", "--norc", "-c", args["command"]],
                                   cwd=request["workspace"], stdin=subprocess.DEVNULL,
                                   stdout=stdout, stderr=stderr, close_fds=True,
                                   start_new_session=True)
        timed_out = False
        try:
            process.wait(timeout=request["timeout"])
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
        result = {"returncode": process.returncode, "timed_out": timed_out}
        for name, stream in (("stdout", stdout), ("stderr", stderr)):
            stream.seek(0)
            data = stream.read(limit + 1)
            result[name] = data[:limit].decode("utf-8", errors="replace")
            result[name + "_truncated"] = len(data) > limit
        return result


def dispatch(request):
    if request["action"] == "prepare_workspace":
        Path(request["workspace"]).mkdir(parents=True, exist_ok=True, mode=0o700)
        return {"workspace": request["workspace"]}
    if request["action"] == "shell":
        return shell_action(request)
    return state_action(request)


def main():
    os.umask(0o077)
    try:
        request = json.load(sys.stdin)
        result = {"ok": True, "result": dispatch(request)}
    except Exception as error:
        result = {"ok": False, "error": f"{type(error).__name__}: {error}"}
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
