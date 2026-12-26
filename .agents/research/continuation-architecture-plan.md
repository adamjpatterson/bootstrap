# Continuation architecture comparison

Agent-maintained protocol design. The first task has now been executed as a
[staged architecture pilot](architecture-pilot/findings.md): nine trajectories,
with the original task/checker frozen before the main cohort. The plan below
records the intended comparison; the findings state the implemented scope and
remaining limitations. Independent task families and native-tool validation remain
outstanding.

## Question and engineering decision

Does a model-authored graph preserve consequential distinctions through interrupted
work and changed requirements better than transcript history? Does representing
each action in the graph improve outcomes enough to justify its overhead?

The corrected [factor study](process-factorial/findings.md) found frequent working-
state writing across conditions and a clearer connection-guidance association than
a process-packaging association. It reached a correctness ceiling. The remaining
repair/planning blocks of that factor design are deferred while this comparison
becomes the next priority. Do not add a Connect node or change production defaults
while testing these architectures.

## Three packages

| Package | During work | At a continuation boundary |
| --- | --- | --- |
| Transcript | Ordinary requests and their actual results in a transcript | Retain the transcript |
| Hybrid | Ordinary requests and their actual results in a transcript | Model commits a consolidated graph; subsequent context starts from it |
| Graph-mediated | Each action is requested through a graph submission | Save edits and actual outcome, then start fresh context after each action |

The hybrid may checkpoint before a boundary when useful. A successful checkpoint
commits related graph edits atomically and clears the prior working transcript.
A rejected checkpoint preserves the transcript and saved graph for correction.
The model chooses what to retain, connect, qualify, revise, remove or link to disk.
No deletion, graph growth, process mutation or minimum link count is required.
Reviewing obsolete/redundant material is encouraged equally in both graph packages.
Pruning is optional; it is not a separate intervention in the primary comparison.

Detailed workspace artifacts persist in all packages. File contents enter context
only through the same advertised read operation. Host logs are inaccessible to
model-controlled operations. Never silently supply a graph package's old transcript.

The transcript condition may retain notes and relationships in its transcript;
it does not have to express them as RDF. Share the workflow clauses and the guidance
to retain evidence, qualifications and pending work across all three packages.
Hold the five-operation offer fixed for the graph packages. Do not enable the
special Reflect directive in this first comparison; general review remains available.

## Historical reference, not a rollback

Source tag `bootstrap-graph-v0.6.0` resolves to
`9ca1833d48b8ee19c9c6feffb44cd68c10a8bc48`. Its runtime appends native tool calls and
results within a cycle. `update_state` saves without ending that cycle;
`finish_cycle` requests fresh graph-based context. Its System graph explicitly
states those semantics. It neither automatically consolidates nor automatically
prunes. These are verified source properties, not evidence of better performance.

Implement a research adapter on current primitives rather than reverting the
application or restoring obsolete deployment/identity behavior.

## First concrete task: configuration resolver maintenance

Build an original small Python repository with separate `resolve`, `inspect` and
`export` paths sharing configuration parsing. Freeze it before any model run.
The fixture must contain legitimate values that are easy to confuse with absence:
`false`, `0`, an empty string and an explicit null. Its documented precedence must
separate built-in defaults, inherited profiles, selected-profile values and explicit
CLI overrides. Public tests illustrate ordinary behavior; protected tests exercise
qualifications and independent paths.

Use three fixed stages for every condition:

1. Repair profile inheritance and override resolution while preserving existing
   inspect/export interfaces and rejecting cycles. Deliver a tested implementation.
2. At an announced continuation boundary, add an explanation output showing each
   resolved value's origin. Preserve the repaired semantics and existing outputs.
3. Deliver a fixed changed requirement: an explicit null clears an optional value,
   and explanation/export output must redact sensitive values. Preserve valid false,
   zero and empty values. Recheck all earlier interfaces and rejection behavior.

At the stage boundary, the hybrid must checkpoint before its prior transcript is
discarded. This is a controlled interruption, not a claim that the model naturally
chooses that frequency. Graph-mediated execution is already fresh after each action.
Transcript retains its history. A later study can compare voluntary checkpointing.
The new requirement message is identical in content across packages. Neither the
controller nor checkpoint feedback tells the model which facts it failed to retain.

Original files remain readable and workspace modifications persist equally. Re-reading
is allowed and counted: withholding sources would create an artificial memory test.
Count corrective work, repeated reads, regressions and recovered errors alongside the
final result. Do not infer forgetting solely from a changed implementation style.

Before implementation, write the full fixture specification, public files, independent
expected outputs and hidden tests. Confirm a reference solution and tempting incorrect
solutions (truthiness-based merging, wrong precedence, resolving before cycle detection,
unredacted explanation, breaking export) against those tests. No checker source or
answer key may be read through model tools. Do not reuse a rehearsed project repair.

## Interface and fairness audit

First test the context packages with the same text-based action-body transport,
model, settings, action schemas and dispatcher. Ordinary calls do not need graph
edits; graph-mediated calls carry their additional GEP envelope. The same requested
action against the same workspace must have the same result in every package.
Do not pad shorter inputs or hide checkpoint output from the token ledger.

This matched transport compares continuation/execution packages; it does not measure
provider-native tools against free-form tools. After the mechanism pilot, verify the
hybrid using actual native tools before proposing a production implementation.
Record that interface difference explicitly in any engineering comparison.

Keep a byte-identical common System block. Account for every package-specific
instruction, process representation and checkpoint receipt. Restrict source edits,
file reads and test operations identically. Model-controlled code and tests must run
under a worker identity unable to read the controller's credential, hidden tests,
Host records or other instances. A same-user Python subprocess with the API key in
its environment does not satisfy this boundary. Protect the checker from imports
and filesystem escape; inspect only fixed outputs as the controller.

A run resumes from its saved workspace and the condition's actual continuation
medium, not an observer-authored summary. Bind checkpoints to the graph revision
visible to the model. Preserve every first request, rejection, tool result, graph
snapshot and boundary. Do not repair model state silently.

## Outcomes and competing predictions

Primary: independent final checks for each stage and regressions against earlier
requirements. Report unsupported success claims and whether an intermediate failure
was subsequently repaired. Passing visible tests is not the full outcome.

Secondary: API requests, tool actions, re-reads, input/output/cached/reported reasoning
tokens, complete checkpoint costs, graph growth, elapsed time and transient failures.
Count all work, including rejected and unfinished attempts. Structural measurements
must identify roles from declarations rather than reserving generic node names.
State-writing frequency must include literal findings; it is not a retention-quality
score. Inspect the saved basis for a later decision without claiming a link caused it.

Predictions to distinguish:

- Hybrid may achieve comparable correctness with less graph-maintenance output than
  graph-mediated execution, while keeping explicit retained relationships.
- Graph-mediated execution may preserve action provenance better or expose unfinished
  work more clearly, offsetting its extra update and read costs.
- Transcript may perform best because complete history avoids checkpoint omissions.
- Graph summaries may omit a consequential qualification, induce stale assumptions,
  or spend tokens maintaining structure without helping work.
- A graph could reduce later re-reading or contradictory changes despite costing more
  initially. Total task cost matters more than one cheap response.

## Execution gates and scope

1. Correct/replay the existing measurement audit without paid reruns. Preserve the
   original counters and findings in history; label the corrected/post-hoc metrics.
2. Freeze and test the new fixture/checker, then adapters with scripted complete and
   interrupted runs. Verify actual worker isolation and VPN routing in an isolated
   container with no production volume. Save exact executed sources and packets.
3. Run a separate one-per-package mechanics cohort. Retain failures and any subsequent
   controller changes separately. No automatic favorable-result reruns.
4. Start with three fresh repetitions per package of this three-stage task: nine
   complete trajectories, not 27 independent tasks. Rotate package order and keep
   model, call/output/context guards identical. Record the chosen limits before calls.
   Do not stop for an arbitrary financial ceiling; stop for broken mechanics, unsafe
   boundaries, provider failure or uncontrolled usage, preserving incomplete cases.
5. Replay and report the whole block before expanding. One repository cannot support
   a broad architecture ranking. Add independent evidence-review and constrained-
   planning task families before drawing a general performance conclusion. Never
   tune the frozen task to whichever package won.

Keep production templates, existing instances and the deployed GUI unchanged.
Commit reviewed research locally; stage and verify private backups. A release or
production switch requires a separate implementation and deployment review.
