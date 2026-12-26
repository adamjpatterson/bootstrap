# Turtle transcript: command structure draft

Proposed design, not implemented behavior. The published application remains
unchanged. This draft separates incremental work from explicit consolidation.
The [progress note](turtle-transcript-progress.md) records the separately tested
parser and worker prototype; the examples below describe the design rather than
a supported public CLI protocol.

## The document

The authoritative working transcript is Turtle source. Retained findings,
questions, procedures and relationships are triples. Model-authored comments
carry protocol controls and executable payloads; they are not encouraged as a
parallel prose notebook. The Host appends actual results and receipts as comments.

Ordinary work appends source without rewriting its earlier bytes. RDFLib validates
the complete candidate and supplies RDF for visualization; it does not regenerate
the document after each action. An unchanged prefix may help caching, but cache
reuse is an observation to measure, not a protocol guarantee.

System instructions can themselves be Turtle comments. API message authority and
source provenance remain separate from RDF assertions. The Host supplies fixed
instructions again after consolidation. A model-authored triple cannot change
their authority. This format describes message content, not the API's transport
envelope or the model's private computation.

The accepted context must be valid Turtle. Model output is a proposal and can
violate that contract. Reject an invalid proposal without saving edits or running
an action. Keep its original public text in private execution records; if it is
needed for correction in context, the Host can quote it as inert comment payload
with an explicit NOT EXECUTED receipt. Do not carry invalid raw Turtle forward as
though the accepted-document invariant still held.

## Proposed minimum commands

| Control | Meaning |
| --- | --- |
| `# command LABEL shell boundary=MARKER` | Run the following comment payload under the worker's shell. |
| `# command LABEL javascript boundary=MARKER` | Run the payload with a configured JavaScript worker; advertise only when available. |
| `# prune boundary=MARKER` | Supply exact triples to remove as part of this submission's consolidation. |
| `# consolidate` | Commit the retained graph and start fresh context without temporary interaction comments. |

An ordinary submission may add any number of triples and request at most one
external action. It need not add a graph resource describing that action. Added
triples can concern other inquiries, assumptions, plans or metadata.

A consolidation submission may add triples and include one prune block, but no
external command. In this first design, prune requires consolidate in the same
submission. There is no hidden pending-removal list across turns. This deliberately
avoids an accumulated context that still asserts values already claimed to be
removed. More elaborate staging can be evaluated later.

## Payload framing

Every payload line starts with exactly one outer `# ` prefix. Remove that prefix
once; retain the remainder, including indentation, further hashes, quotes,
backslashes, and whether the final payload line has a newline. Use optional
`final=strip` after the boundary field when the framing LF is not payload. Without
that option, the newline before the terminator belongs to the payload. Empty payload lines
are written as `# ` followed by the line ending. Do not trim or normalize payload
text. A first prototype can use UTF-8 and LF explicitly; CRLF handling needs its
own test before claiming byte preservation for both.

The model chooses a simple boundary token, absent as an exact payload line. Its
terminator is the complete outer line `# MARKER`, with no trailing material.
Inside a block only that terminator is recognized; other apparent controls are
payload. The Host chooses and collision-checks boundaries for its own results.
Check the whole submission for missing boundaries, unknown controls and multiple
actions before any effect. This is line-prefix framing, not Turtle string escaping.

For example, private fields remain intact:

```turtle
# command c2 javascript boundary=END_JS_7f2a
# class Example {
#   #value = 1;
#   read() { return this.#value; }
# }
# console.log(new Example().read());
# END_JS_7f2a
```

Control recognition must use Turtle lexical context. A line that looks like
`# consolidate` inside a multiline Turtle literal is data, not a control. A global
line regex is insufficient. Ordinary Host comments are not executable controls.

## A complete small interaction

The snippets below concatenate into valid Turtle. Prefixes remain in scope in
that document. Each received fragment is checked in the active prefix/base scope;
an isolated fragment need not repeat the document's declarations.

Starting instructions and human input:

```turtle
# bootstrap
# Express retained understanding in triples.
# Assess actual Host results before claiming an action succeeded.
# Consolidate when ready to continue from the retained graph.
@prefix q: <urn:bootstrap:> .

q:Message1 a q:HumanMessage ;
    q:text "Inspect the project files and identify the next investigation." .
```

First model submission:

```turtle
q:Investigation a q:Inquiry ;
    q:question "Where should investigation begin?" ;
    q:status "Investigating" .

# command c1 shell boundary=END_SHELL_c1_7f2a
# ls -la project/
# END_SHELL_c1_7f2a
```

Illustrative Host result, not evidence of an executed command:

```turtle
# result c1 status=completed exit-code=0 boundary=END_RESULT_c1_92bc
# README.md
# resolver.py
# tests
# END_RESULT_c1_92bc
```

The model can record meaning and request another action in the same submission:

```turtle
q:Layout a q:Observation ;
    q:description "The project contains a resolver and tests." ;
    q:relevantTo q:Investigation .

q:Resolution a q:Hypothesis ;
    q:description "The resolver is a useful next inspection target." ;
    q:motivatedBy q:Layout .

# command c2 shell boundary=END_SHELL_c2_43ad
# cat project/resolver.py
# END_SHELL_c2_43ad
```

After the actual result, the model may continue working or consolidate. The
following consolidation replaces the old status and retains a next step:

```turtle
# prune boundary=END_PRUNE_81ab
# q:Investigation q:status "Investigating" .
# END_PRUNE_81ab

q:Investigation q:status "Ready for follow-up" ;
    q:nextStep "Inspect resolver behavior against the documented requirements." .

# consolidate
```

This refines the earlier bare-triples prune sketch: the deletion list is itself
comment payload. An ordinary RDF reader therefore sees assertions as assertions,
not removal operands disguised as assertions. The Host separately parses the
prune payload as Turtle in the current prefix/base scope.

The next fresh context contains fixed bootstrap instructions and the retained
triples. It asserts only the replacement status; the command/result comments are
absent. Earlier public request/result bytes remain in private execution records.
The model's domain vocabulary and relationships remain open.

## Transaction behavior

For additions plus a command, validate the entire submission, check the revision
and entry requirements, and durably record accepted intent before executing under
the worker. Append the actual outcome, including failure or truncation indicators,
before requesting the next model response. Preserve the original requested payload
and actual result together in the temporary transcript. Do not invent an outcome
to complete the document, or treat model-supplied result text as Host evidence.

For consolidation, parse the retained assertions and prune operands separately.
Require every removal triple to exist in the pre-submission graph. Reject a triple
listed for both addition and removal rather than choosing an undocumented order.
Apply exact removals and additions, validate the resulting graph, and atomically
activate the revised source. Only after success discard temporary context and
start fresh. A failed consolidation retains the old graph and interaction history.

RDF has no last-value-wins rule. Adding a new status alone keeps both values.
The explicit prune-and-add operation is what replaces the assertion. Do not infer
single-valued properties or automatically remove a resource's other connections.

Source rewriting is allowed at explicit consolidation. Removing a triple from a
semicolon-separated statement is not a safe line-deletion operation. An ordered
serializer or source-aware editor can produce the retained document at this fresh
boundary. The no-regeneration rule applies to ordinary appends; it does not make
source-preserving deletion trivial. Named resources keep selective edits stable;
anonymous-node handling needs a defined policy before supporting their pruning.

## Provenance, messages and recovery

Only controls from the current accepted model submission can request execution.
Never scan the whole accumulated transcript and execute historical commands.
The short command label connects the visible request and result; the Host assigns
its own durable execution identity and binds it to the inspected revision. Reused
or conflicting labels require a defined rejection/recovery path, not blind replay.

Host result blocks are Host-authored. Reject assistant attempts to impersonate
them as control blocks. A rejected action receives an explicit NOT EXECUTED result;
an accepted intent with uncertain execution receives an uncertain status and is
not automatically replayed. Consolidation does not erase this private ledger.

Human messages are Host-serialized RDF literals with origin and message identity.
Deliver them between requests by appending new source, without starting a run just
because input was queued. Literal text that resembles a command remains data.
Serialize only the new message fragment; keep the earlier document unchanged.

Stop, waiting, human requests, outgoing messages and file reading still need
explicit controls before this can replace the application. The shell/JavaScript
sketch is not permission to remove existing capabilities, alter worker identity,
or expose API credentials. Operator call limits remain outside the editable graph.

## Next implementation gate

First build a separate no-model parser/transaction prototype. Test exact payload
recovery, private-field hashes, boundary-looking payload text, controls inside
Turtle strings, malformed submissions and forged results. Exercise two commands
with intermediate graph additions, then a prune/add consolidation. Check that
earlier source bytes stay unchanged during appends, the replacement graph has the
expected RDF meaning, and failed commits preserve the temporary history.

Then exercise worker execution, interrupted-action recovery, human delivery and
the viewer against an isolated scripted workflow. Only after those gates should
a paid model test compare this protocol with current graph-mediated execution.
Do not change published templates or production during the prototype.

Draft verification: all six Turtle example blocks parse in the declared prefix
scope. Their combined RDF contains both old and new status until the exact old
triple is removed, after which only the replacement remains. This checked example
syntax and RDF semantics before implementation. The progress note supersedes
that initial verification scope with subsequent parser/worker checks and a live
mechanics trial; it does not make this draft a production contract.
