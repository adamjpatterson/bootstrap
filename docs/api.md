# Host API

> This document is agent-maintained and has not yet undergone human review. Human review is planned.

You can use the Host API to control an instance from another agent or application.
It is the same HTTP and Server-Sent Events interface used by the GUI. You do not
need to launch a browser.

## Connect

```bash
bootstrap-graph --serve --json
```

The server prints one JSON object when it is ready:

```json
{"event":"server_started","url":"http://127.0.0.1:8080/TOKEN/","api_url":"http://127.0.0.1:8080/TOKEN/api/","token":"TOKEN","bind":"127.0.0.1","port":8080}
```

The actual port and token are chosen at startup unless you specify a port. Keep
this process running and use `api_url` as the base for the routes below. Protect
the URL and token: they grant access to the panel. You can add `--home PATH` to
select an instance at launch, or select one through the API. `--open` is optional.

For a container, you can specify `--bind 0.0.0.0 --port 8080` and publish that port.
Replace the URL's host and port with the published address, keeping its path.
Binding does not add TLS or user authentication; see [deployment](deployment.md).
Paths always refer to the Host's filesystem.

All POST requests need `Content-Type: application/json`, a JSON object body of at
most 1 MB, and `X-Bootstrap-Token: TOKEN`. For requests concerning a selected
instance, also send `X-Bootstrap-Instance` with its absolute home path, percent-encoded.
The Host checks that header under its selection lock and rejects stale selections.
It remains optional for existing clients. Selection is shared across clients of
one server; the server runs at most one instance at a time.

GET requests use the capability path but do not need the mutation token header.
When you send an `Origin` header, its HTTP or HTTPS authority must match `Host`.
Loopback listeners also require the exact Host authority printed by the server.
The Host does not interpret forwarded headers.

## Read state and records

| Method and route | Input | Response |
| --- | --- | --- |
| `GET status` | Optional `after=SEQUENCE` query | Current panel snapshot; `after` filters its retained event list |
| `GET state` | Instance header recommended | Current graph and revision metadata as JSON; before the first run, the prepared starting graph |
| `GET config` | Instance header recommended | Configuration text, digest, form fields, input inventory, and readiness |
| `GET records` | Instance header recommended | Up to 30 invocation records, newest names first |
| `GET events` | `record=ABSOLUTE_PATH` query; instance header recommended | Latest 500 saved events from at most the last 2 MB of that invocation |
| `GET directories` | Optional `path=ABSOLUTE_PATH` query | Directory path, parent, child directories, and a `truncated` flag; at most 1,000 children |
| `GET graph` | Optional `home=ABSOLUTE_PATH` query | HTML graph explorer, rather than JSON |

A status snapshot contains these fields:

| Field | Meaning |
| --- | --- |
| `home`, `homes` | Selected home, or `null`, and homes opened during this server session |
| `active`, `exit_code` | Whether this panel has a running Host invocation, and its last CLI exit code |
| `revision` | Latest revision observed in this session's retained events, or `null` |
| `inputs_ready`, `configuration_revision` | Whether inputs are prepared, and an opaque revision used to detect input changes |
| `events`, `sequence` | Retained live events and latest sequence number; at most 1,000 events |
| `conversation` | Retained model messages, requests, and human inputs; at most 500 entries |
| `pending` | Current question, with `id`, `question`, and `typing`, or `null` |
| `queued`, `stopping`, `result` | Inbox size, whether a pause was requested, and last invocation result |
| `local` | Whether tools use the Host's account |
| `browse_root`, `browse_root_explicit` | Initial directory-browser root and whether it was explicitly selected |

Conversation entries contain `role`, `text`, and `time`; message entries also
carry IDs, reply references, kinds, or delivery status where applicable. A queued
message has not yet reached the model. `human_message_delivered` records when it
is prepared for the next request, not a provider acknowledgement. In graph mode,
that input is saved in the graph; native mode adds it to the conversation.

Configuration responses include `exists`, `text`, `draft_text`, `digest`, `fields`,
`inventory`, `ready`, `purpose_available`, `starting_purpose`, `revision`, and `values`. A `form_error`
is included when parsing or validation fails.
You can edit `text` directly or use the form schema in `fields` and values in
`values`. An invalid configuration remains readable so that you can repair it.
Send the digest back when saving; a changed digest requires a fresh read.
`starting_purpose` is the text saved on `q:Purpose` in `initial-graph.ttl`, or
`null` when it cannot be read unambiguously. It does not use the active graph’s
possibly revised purpose. The GUI displays it in the disabled field after initialization.

A record has `path`, `name`, `created_at`, `status`, and `resumable`. The last
field identifies a paused checkpoint candidate; starting a resume still performs
the full Host checks. Stored status alone does not establish that a process is
currently running. For complete journals and filtering, use the
[inspection commands](reference.md#inspect-invocation-records).

## Select, initialize, and configure

| POST route | JSON fields | Effect |
| --- | --- | --- |
| `select` | `home` | Select an existing directory |
| `create` | `parent`, `name` | Create and select one new child directory; it does not initialize inputs |
| `config/preview` | `text`, optional `values` | Validate TOML or apply form values in memory; return `text` and `values` without saving |
| `config` | `text`, `digest` | Validate and save configuration; return `ok` and the new `digest` |
| `init` | Optional `purpose`, `text`, `digest` | Prepare missing instance inputs; when providing text, use the digest from `GET config` |

Selection, creation, initialization, and configuration saves require an idle Host.
Initialization preserves existing inputs and active state. A starting purpose
can be supplied only while creating a new starting graph. A server started with
`--worker-user ACCOUNT` includes that default in new configuration drafts; it does
not replace an existing worker setting. Separate-user initialization creates
missing direct-child worker directories under a protected root-owned home. An existing
configuration must be saved explicitly before initialization if you have edited it.

Successful mutations return `{"ok":true}` unless a different response is listed.
After selecting or initializing, read `status` and `config` again to obtain the
current home, readiness, and digest.

## Start, pause, and resume

| POST route | JSON fields | Effect |
| --- | --- | --- |
| `start` | `{}` | Start from the saved graph with fresh cycle context |
| `start` | `resume`: absolute invocation-record path | Continue a supported paused run from its checkpoint |
| `stop` | `{}` | Request a pause after the current request and action finish |

A successful `start` response means execution was launched, not that it completed.
Follow snapshots for `active`, `result`, pending questions, and progress. `stop`
is cooperative; it does not kill a running shell command or cancel an in-flight
provider request. It releases a waiting human request with `unavailable`.

Resume requires a path from this instance's records and an eligible checkpoint.
The Host rechecks the model, endpoint, execution identity, revision, and graph.
It does not replay completed tool calls. A fresh start instead discards the old
conversation and loads the saved graph into new context.

## Exchange messages

| POST route | JSON fields | Effect |
| --- | --- | --- |
| `message` | `text`, optional `reply_to` | Queue input; return `ok` and the queued `message`, including its ID |
| `answer` | `id`, `text` | Answer the current pending question |
| `typing` | `id` | Notify the Host that an answer is being composed; suspend that question's typing timeout |

Queued input is delivered at a model request boundary, after an outstanding
action completes. In graph mode it becomes a graph resource; native mode inserts
a user-message envelope.
Queuing while idle does not start a run. For a pending question, use its `id` with
`answer`. A stale or expired ID is rejected; you can instead queue a late response
through `message` with the request ID as `reply_to`. Message and answer text is
limited to 64 KB in UTF-8; queued messages must be nonempty. The inbox holds at
most 100 messages.

The model uses `send_message` to reply without waiting, and `request_message` to
ask and wait. Both work through this interface even when no browser is open.
The inbox, pending question, and live conversation buffers belong to the running
server process. They are not a durable message queue across server restarts.
Delivered input and accepted model messages are recorded in the invocation journal.
In graph mode, delivered input and action results are also saved in the graph.
The model chooses how to connect, summarize, or remove them in later revisions.
Native mode leaves graph retention to the model before its cycle ends.

## Follow live activity

`GET stream` returns `text/event-stream`. Each `snapshot` event contains a complete
retained panel snapshot in its `data` field, with an `id` identifying the server
session and snapshot version. Idle connections receive a heartbeat every 15
seconds. Standard EventSource clients reconnect automatically.

Every connection starts with a fresh snapshot, including reconnects using
`Last-Event-ID`. This stream is a view of retained state, not a replay of every
journal entry. Replace local view state with each snapshot; use `events` or CLI
inspection for the saved journal. Reconnecting never replays commands or tools.
Closing a stream or browser does not stop execution. Slow or disconnected viewers
do not block the Host; the server accepts up to 16 simultaneous streams.

## Python example

This standard-library client selects a prepared instance, queues input, and starts
a fresh cycle. Set `BOOTSTRAP_URL` to the complete `url` from server discovery.

```python
import json
import os
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

url = os.environ["BOOTSTRAP_URL"]  # Includes the token path and trailing slash.
token = urlsplit(url).path.strip("/")
home = "/srv/bootstrap-graph/example"


def call(route, body=None, instance=True):
    headers = {"X-Bootstrap-Token": token}
    if instance:
        headers["X-Bootstrap-Instance"] = quote(home, safe="")
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    request = Request(url + "api/" + route, data=data, headers=headers)
    with urlopen(request, timeout=10) as response:
        return json.load(response)


call("select", {"home": home}, instance=False)
queued = call("message", {"text": "Review your next step and explain it."})
call("start", {})
print(queued["message"]["id"])
print(call("status"))  # Connect to stream to follow progress continuously.
```

## Errors

API errors return a non-success HTTP status and `{"error":"description"}`.
Invalid input, stale selections, configuration conflicts, and invalid current
state normally return 400. Unknown routes return 404, and an exhausted stream
capacity returns 503. `graph` instead renders errors as HTML for its iframe.
A successful HTTP response can still be followed by a failed or paused Host run;
check its result and saved events. Do not automatically retry `start` or other
mutations after an uncertain response; inspect status first.

## Graph-save cycle boundaries

In graph mode, the Host saves the submitted edits, performs at most one requested
action, and saves its actual result before starting another fresh cycle.
`exchange_commit` identifies each saved revision. `cycle_finished` records
`cause: "graph_exchange"`, the directive, and whether continuation was requested.
Stop and wait directives save the edits and end the invocation. Limits can pause
continuation before the next request. See [Graph exchange](reference.md#graph-exchange)
for the frame and recovery contract.

The native-mode behavior is described below.

A successful native `update_state` ends the current cycle. Its `tool_result`
records the committed state; `cycle_finished` has `cause: "graph_commit"` and
`continue_running: true`. A changed revision detected by a read or save-error
recovery uses `cause: "graph_changed"`. Explicit completion uses
`cause: "finish_cycle"`. Following tool calls from that ended response are
recorded as errors without executing them.

When limits permit, the next `cycle_started` loads the saved graph in fresh
context. A compact `graph_revision` JSON receipt identifies the revision and its
save/load status; earlier conversation and tool results are omitted. A failed
save keeps its context when state is unchanged. An unverifiable save pauses with
`uncertain_graph_commit` and is not an automatic-resume candidate. Checkpoints
carry an `execution_policy` marker so a pause made under older cycle semantics
cannot silently resume under the new policy.
