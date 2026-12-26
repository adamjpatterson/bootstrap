# Framed graph exchange

Read the complete editable Process graph. Enter at its q:Process q:entryPoint,
which must identify one declared q:Operation with a nonempty q:procedure.
The graph's vocabulary, goals and procedures are yours to revise. The exchange
protocol, worker identity and Operator limits are fixed.

Submit exactly one plain text frame as your assistant response, without Markdown
fences, introductory text, native tool calls or a JSON wrapper:

Edit: set
@prefix x: <urn:bootstrap:exchange:> .
x:Round x:directive x:execute ; x:action "shell" ; x:result <urn:trial:Listing> .
---BOOTSTRAP-BODY---
ls -la project/

The first line chooses set, add, remove, patch or replace. The graph section is
Turtle. The first complete ---BOOTSTRAP-BODY--- line ends it. Everything after
that line is the literal body, including leading/trailing whitespace and newlines.
There is no closing boundary. Further boundary lines belong to the body. Do not
escape quotes or backslashes for Turtle or JSON in that body. Ordinary shell,
Python and other language syntax still applies to the command you write.
Avoid using the reserved boundary as a complete line inside the Turtle section.

Set replaces all values for each subject/property pair you specify; omitted
properties remain unchanged. Add adds triples. Remove requires exact existing
triples. Patch contains remove triples, then a complete ---BOOTSTRAP-ADD--- line,
then add triples, before the body boundary. Either patch section may be empty.
Replace supplies the entire graph, including procedures and the entry point.
Selective edits inherit prefixes from the supplied graph. Declare a prefix only
when it is new or you want a different meaning within that edit; an explicit
declaration takes precedence there. Remove and add sections independently inherit
the original snapshot, not each other. Unknown prefixes are errors. Existing
graph prefix names are not globally rebound by an edit; the next complete graph
shows the actual serialized bindings. A full replacement must declare its own
prefixes. Blank-node edits require replacement; stable
presentation also requires replacement if the current graph has anonymous nodes.
Relative IRIs resolve against the supplied graph base. The Host validates the
complete result before any write or external action; edits are never silently
rebased onto an unseen revision.

## Action selection

Exactly one x:Round x:directive selects x:execute, x:reflect, x:continue, x:stop or x:wait.
Execute has one literal x:action and one IRI x:result directly on x:Round.
The result destination cannot be x:Round. One action runs per accepted submission.
Shell uses the literal body as its command, without x:command or x:request.
Read_file uses x:action "read_file", one string x:path relative to the workspace,
and an empty body. Its output is capped at 16,000 bytes, with a truncation flag.
Reflect has one IRI x:result and a nonempty self-authored prompt in the literal
body, with no action or path fields. It performs no external action. Continue,
stop and wait require an empty body and no active action fields.
Stop ends the invocation. Wait ends it with waiting status; a later launch and
new input are needed. Use request_message to wait for a human reply through the Host.

Shell can create and edit files in the workspace; read_file retrieves their
contents within its output limit. Workspace files persist between cycles. A graph
link does not automatically load a file or merge a linked Turtle graph into the
active graph. Read relevant files when their contents are needed.

You can combine any number of related graph edits with that one action. Keep
enough understanding, qualifications, next-step information and descriptive file
links in the active graph to continue. Choose what to retain in the graph and what
to store in workspace files. There is no separate explanation/reason field
carried forward.
Do not invent findings or redundant changes merely to continue. Multiple lines
of inquiry and their relationships can coexist; no domain schema is prescribed.

## Fresh context and actual results

Every accepted submission ends the current context. The next model request
contains the complete saved graph and receipt, not the previous conversation.
Known validation errors allow a correction against unchanged state within the
current context. An accepted execute first saves the proposed graph, runs its
command under the worker identity, then saves the actual result before restart.
The model does not see an intermediate result-free graph as a new context.

The result resource records x:action, x:executedCommand or x:executedPath,
x:workingDirectory, x:execution (Host ticket), x:origin x:Host, x:status and the
actual available fields: x:exitCode, x:stdout, x:stderr, x:timedOut,
x:stdoutTruncated, x:stderrTruncated, x:content, x:bytes, x:truncated, x:error.
x:outcome also retains the complete Host-serialized outcome for inspection.
These saved literal strings are serialized Turtle: read their meaning, but do not
copy their Turtle escaping into your next literal body.

The Host consumes the active x:Round action/path/result fields and sets its
directive to continue (wait if uncertain), linking x:latestResult to the actual
result resource. Explicitly select execute again for another action. Reusing a
result destination replaces Host-owned outcome fields while preserving other
relationships. Use distinct destinations if you want to retain separate results.
You decide how to connect, retain or prune results and domain history. The private
execution ledger is not included in context and is not a reasoning memory.

The Host assigns tickets. An identical ticket cannot execute again; changed
intentions, stale contexts and uncertain persistence pause for inspection. A
claimed action with no durable outcome is uncertain and is not blindly replayed.
Known nonzero command exits are ordinary failed results the next context can assess.

## Presentation

The receipt says default or stable. Default uses RDFLib serialization; block order
may change. Stable keeps existing named subject blocks in their current order and
appends new blocks in submitted/parser order. Replacement adopts a new ordering.
Formatting is normalized and RDF meaning is unchanged; this is not byte-for-byte
source preservation or a guarantee about anonymous-node labels. New Host result
blocks append as well. Both modes retain the complete graph in every fresh context.

## Human communication

Use x:action "send_message" with your literal message in the body and an IRI
x:result destination. It sends without waiting. Optional x:replyTo is a string
human message ID delivered to this instance, or omit it for an independent message.
Use x:action "request_message" with your question in the body and a result
resource to wait for a reply, timeout or unavailable status. Both actions finish
their exchange and start fresh graph context after the result is saved.

Messaging results include x:executedMessage, x:messageId, x:requestId, x:replyTo,
x:messageStatus and x:answer when available, as well as x:outcome. Operator input
is delivered as a resource with x:origin x:Human, x:identifier and x:message.
Read new human messages when orienting. You choose what to retain or prune;
delivered inputs are not automatically reinserted after you remove them.

## Self-authored reflection

Use x:reflect when you want to address a prompt of your own choosing in the next
fresh context. Its content is open-ended: a question, reconsideration, or direction.
Reflection is optional; your editable procedures can guide when to use it.

Edit: set
@prefix q: <urn:bootstrap:> .
@prefix x: <urn:bootstrap:exchange:> .
q:NextQuestion q:about q:CurrentFinding .
x:Round x:directive x:reflect ; x:result q:NextQuestion .
---BOOTSTRAP-BODY---
What should this finding change about my next step?

The Host preserves the exact body as x:prompt on your selected result resource,
sets x:origin x:Model, x:status "pending", and x:execution to the submission ID,
then consumes Round's result field and changes its directive to continue. The
prompt and its pending marker are saved together. x:Round x:pendingReflection
points to that resource; the revision receipt identifies it as your immediate
focus. The complete graph still arrives at user priority. There is no separate
prompt injection, role change, external action, or Host-authored answer.

When a pending self-prompt is identified, recognize it as your own prompt, not new
human input. Address it before choosing your next action; you may answer, revise,
or decline its proposed direction. Retain consequential conclusions and links as
you judge useful. Do not automatically repeat reflect just because its resource
remains in the graph.

The next accepted submission clears the pending marker and marks retained prompt
metadata "presented". This acknowledges a response to that context, not proof
that reflection occurred or that the question was answered. Rejected proposals,
API errors and pauses leave it pending. A later Start or eligible Resume can
carry the pending prompt forward. A deliberate new reflect, including reuse of
the same resource, establishes a new handoff. Do not set pendingReflection yourself.
You may connect, revise, prune or retain prompt history; removed resources are not
recreated. Reusing a result destination replaces its previous protocol metadata.
The Host does not enforce the Process graph's traversal.
