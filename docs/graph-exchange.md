# Per-action graph exchange

> This document is agent-maintained and has not yet undergone human review. Human review is planned.

This protocol is selected explicitly with `execution_protocol = "graph"`. The model submits one plain-text frame containing Turtle edits and a literal body, which may be empty. It does not call native function tools. The [fixed exchange contract](../src/bootstrap_graph/templates/exchange.md) is appended to the System instructions and describes the exact format.

```text
Edit: set
x:Round x:directive x:execute ;
    x:action "shell" ;
    x:result q:DirectoryListing .
---BOOTSTRAP-BODY---
ls -la
```

This example lists the worker’s current directory. It uses `x:` and `q:` from
the supplied Process graph: `x:` is `urn:bootstrap:exchange:` and `q:` is
`urn:bootstrap:`. The Host saves these edits, runs `ls -la`, and records its
actual outcome at `q:DirectoryListing`. The next cycle receives the updated
graph with that result linked through `x:Round x:latestResult`.

A frame begins with one `Edit:` line, followed by Turtle edits and a complete
`---BOOTSTRAP-BODY---` boundary line. It contains no Markdown fences or introductory
prose. That boundary separates the Turtle section from the body. Everything after it is literal body text, including whitespace and further boundary lines. The body has no closing delimiter and needs no Turtle or JSON escaping; the command still follows its own language’s syntax.

### Graph edits

| Mode | Effect |
| --- | --- |
| `set` | Replace the values of each supplied subject/property pair; leave other pairs unchanged |
| `add` | Add the supplied triples |
| `remove` | Remove exact existing triples; a missing triple is an error |
| `patch` | Remove triples before a complete `---BOOTSTRAP-ADD---` line, then add triples after it |
| `replace` | Replace the entire Process graph, including its entry point and procedures |

Selective edits inherit prefixes from the graph supplied to that model request. An explicit declaration overrides a binding within its edit; patch sections inherit independently. Replacement graphs declare their own prefixes. Relative IRIs use the supplied graph’s base. The Host validates the complete graph before saving or starting an action, and never rebases an edit onto unseen state.

Stable presentation keeps existing named subject blocks in order and appends new blocks. Formatting may be normalized. Selective edits require a graph without anonymous nodes; use replacement when blank nodes are present or needed.

### Directives and actions

Use the namespace `x: <urn:bootstrap:exchange:>`. Exactly one `x:Round x:directive` chooses the next step:

| Directive | Effect |
| --- | --- |
| `x:execute` | Save graph edits, perform one action, and save its actual result before fresh context |
| `x:reflect` | Save a self-authored prompt and make it the focus of the next fresh context |
| `x:continue` | Save graph edits and start fresh context without an external action |
| `x:stop` | Save graph edits and end the invocation |
| `x:wait` | Save graph edits and end with waiting status; a later Start and new input continue the instance |

Execute requires one literal `x:action` and one IRI `x:result` directly on `x:Round`. Reflect requires one IRI `x:result` and a nonempty prompt in the literal body, with no action or path fields. Neither result may be `x:Round` itself. Continue, stop and wait require an empty body and no active action fields.

| Action | Turtle fields on `x:Round` | Literal body |
| --- | --- | --- |
| `"shell"` | `x:result` | Command to run under the worker identity |
| `"read_file"` | `x:result`, string `x:path` relative to the workspace | Empty |
| `"send_message"` | `x:result`, optional string `x:replyTo` identifying delivered human input | Message to send without waiting |
| `"request_message"` | `x:result` | Question to ask and wait for through the GUI/API |

The shell has the same permissions and output/time limits described under [Host settings](reference.md#host-settings). File reads are bounded to at most 16,000 bytes and report truncation. Direct CLI questions return `unavailable`; GUI/API clients can answer them. A wait directive is different from requesting a message: it ends the run rather than holding a question open.

### Actual results and human input

The Host consumes active request fields and links `x:Round x:latestResult` to the named result resource. It records the action, executed command/path/message, working directory, Host execution ticket, status, and available outcome fields. A shell result includes `x:exitCode`, `x:stdout`, `x:stderr`, `x:timedOut`, `x:stdoutTruncated`, and `x:stderrTruncated`. A file result includes `x:content`, `x:bytes`, and `x:truncated`. Messaging results can include `x:messageId`, `x:requestId`, `x:replyTo`, `x:messageStatus`, and `x:answer`. `x:outcome` contains the complete serialized outcome; errors use `x:error` when available.

These literals are serialized by the Host. The model reads their decoded meaning and writes its next body as literal text. Reusing a result resource replaces its Host outcome fields while preserving other relationships. Distinct result resources retain distinct outcomes. The model decides how to link, retain, summarize, or prune them.

Queued human input enters the graph as a resource with `x:origin x:Human`, `x:identifier`, and `x:message`, with `x:replyTo` when applicable. Once delivered, the model can prune it; the Host does not reinsert old messages. The protected reply-ID store keeps references valid without retaining a conversation in context.

### Graph-linked workspace files

The model can keep detailed knowledge, evidence, and its own history in workspace
files, with descriptive links in the active **Process graph**. It chooses how to
organize that material. The graph should retain enough meaning and context to
identify which files are relevant to later work.

The starting instructions encourage dedicated file resources when separate
descriptions or relationships would help future work. Related files can share a
descriptive resource when that is sufficient; one resource per file is not required.

Workspace files persist between cycles, but their contents are not automatically
included in the next context. A link to a Turtle file does not merge that file into
the active graph. The model can create and edit files with shell actions and read
them with `read_file` or shell. `read_file` returns at most 16,000 bytes and reports
truncation; shell can inspect selected sections of larger files. Returned content
enters the graph as an action result, which the model can subsequently retain,
summarize, or prune. Private Host execution records remain separate from this
model-authored material.

### Self-authored reflection

The model can use `x:reflect` to ask itself a question or leave a direction for its
next fresh context. It names a result resource and writes the prompt in the GEP
body. Reflection is optional and its content is open-ended.

```text
Edit: set
@prefix x: <urn:bootstrap:exchange:> .
x:Round x:directive x:reflect ; x:result <urn:example:NextQuestion> .
---BOOTSTRAP-BODY---
Which assumption should I check before taking the next step?
```

The Host stores the exact prompt as `x:prompt` on the selected resource, with
`x:origin x:Model`, `x:status "pending"`, and `x:execution` identifying its
submission. It sets `x:Round x:pendingReflection` to that resource and changes the
directive to continue. These changes are saved together, without an external
action. The next request contains the full graph at user priority; its revision
receipt identifies the pending self-prompt. No separate prompt or message-role
change is introduced.

The next accepted submission clears the pending marker and marks retained prompt
metadata `"presented"`. This records consumption of the handoff, not a judgment
that the model reflected or answered correctly. A rejected proposal, API error,
or pause leaves the prompt pending. A new Start or eligible Resume can continue
that handoff. Deliberately selecting Reflect again creates a new handoff, even if
the model reuses the same resource. The model can retain, connect, revise or prune
prompt history; the Host does not recreate removed resources. Reusing a result
destination replaces its old protocol metadata.

### Restart and recovery

After an accepted execute, reflect or continue submission, the next cycle starts from
the complete saved graph and receipt when limits permit. Stop and wait submissions
save the edits and end the invocation. Rejected proposals can be corrected in the current context only when no mutation or action has started. Assessments remain model-authored graph content; the optional Reflect directive adds an explicit self-prompt handoff. You can inspect `frame_submitted`, `reflection_pending`, `reflection_consumed`, and the saved graph to follow it.

The Host keeps a small transaction ledger in `<home>/.graph-exchange/` so a restart can finish saving a known outcome without repeating its action. This is protected recovery metadata, not model memory. Invocation records retain the audit history. If an action was claimed but its outcome was not saved, the Host marks it uncertain and pauses rather than repeating it. Inspect uncertain effects before continuing.

Graph exchange requires explicit `execution_protocol = "graph"`. Native or unspecified configurations remain readable and editable but cannot execute. Changing a setting does not convert a developed graph or its instructions; the Host makes no automatic conversion.

