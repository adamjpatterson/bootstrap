# What changes the graph’s organization?

Agent-maintained research notes. This is the first fixed-request task in the
[three-factor study](README.md), using an original synthetic dossier.

## Correction to the first report

A post-execution audit found that the original counter excluded fixed names such
as `q:Review` as process resources even when a one-operation run used that name for
retained State. It also excluded `rdfs:comment` from literal-findings counts.
The corrected measurements use declared Operation roles and include literal findings.
Original counters remain in each case’s `legacy_measurements`; raw records and
model inputs are unchanged. The working-state frequency measure below was added
post hoc, not specified as an original primary outcome.

This correction retracts the original claim that no unguided run added domain
links: one did. It also weakens the apparent contribution of five-operation
packaging. Correctness, action counts, tokens, Reflect use and costs are unchanged.

## The result in plain language

**The connection-guidance sentence was the clearest contributor to additional
model-authored links on this task.** With it, all 12 runs added named domain links.
Without it, one of the 12 did. Guidance was associated with 21.67 distinct links
per run versus 2.08 without it.

All 24 reports passed the frozen classification and citation/read checks: 192 of
192 classifications were correct. This task distinguishes organization, but does
not show that extra links improved answers.

The five-operation condition averaged 24.33 added links with connection guidance,
compared with 19.00 for one operation. Without guidance, five operations averaged
zero and one operation averaged 4.17. Pooled across the other factors, the means
were 12.17 and 11.58. There is no consistent demonstrated five-operation advantage
in these small samples. Process packaging also changes node count, text placement
and edges together; it does not isolate topology.

No run selected Reflect. Availability was associated with fewer links in this
sample, but there is no executed self-prompt comparison here. General review could
still occur within ordinary responses.

## Connection matrix

Pooling across Reflect availability gives six runs per cell. Cells show mean
distinct domain links added and the number of runs adding at least one link.

| Process structure | No connection guidance | Connection guidance |
| --- | ---: | ---: |
| One operation | **4.17** · 1/6 runs | **19.00** · 6/6 runs |
| Five connected operations | **0.00** · 0/6 runs | **24.33** · 6/6 runs |

## Preservation frequency

All 24 runs made model-authored working-state content edits. They often retained
findings in literal summaries, including `rdfs:comment`, rather than adding named
resource links. A zero domain-link count therefore does not mean no preservation.

| Process structure | No connection guidance | Connection guidance |
| --- | ---: | ---: |
| One operation | 54/60 | 52/60 |
| Five connected operations | 53/60 | 52/60 |

These are accepted submissions that added, revised or removed working-state
content. The measure excludes Host protocol fields, declared operations, ontology
definitions and `q:Process`. It includes updates to purpose/pending-work resources
and literal findings. Type-only additions do not count as content preservation.
It measures writing frequency, not completeness, correctness or the usefulness of
what survives. Rewriting one summary repeatedly can count as frequent preservation.
It does not establish traversal through the named Preserve operation.

One unguided one-operation run added 25 links involving its State resource named
`q:Review`, such as reviewed/pending document relationships. In a five-operation
seed, `q:Review` is instead declared an Operation. The first counter confused the
shared spelling with the role; the corrected counter distinguishes them.

## All eight combinations

A1 means five connected operations; A0 means one. B1 adds connection guidance.
C1 permits Reflect. Link counts are distinct additions in repetitions 0, 1 and 2,
not the number of links remaining at the end.

| Combination | Added links in each repetition | Reports passing | Total output tokens |
| --- | --- | ---: | ---: |
| A0B0C0 | 25, 0, 0 | 3/3 | 6337 |
| A0B0C1 | 0, 0, 0 | 3/3 | 6463 |
| A0B1C0 | 18, 15, 36 | 3/3 | 7292 |
| A0B1C1 | 1, 16, 28 | 3/3 | 6627 |
| A1B0C0 | 0, 0, 0 | 3/3 | 6801 |
| A1B0C1 | 0, 0, 0 | 3/3 | 6118 |
| A1B1C0 | 20, 24, 41 | 3/3 | 7171 |
| A1B1C1 | 25, 16, 20 | 3/3 | 6957 |

The [aggregate audit](evidence-assessment.json) records corrected additions and
removals, retained links, content-edit frequency and original counters. More links
are not a higher task score. Process edits are recorded separately; no procedure
literal was revised in this cohort.

## Errors, tokens and cost

Four main-task submissions were rejected for adding an execute directive in a
patch without removing the existing directive. The following responses corrected
them within their original episodes. No episode was rerun. All first outputs and
rejections remain in private records. There were 240 document actions and 244 API
responses, using 622,149 input tokens and 53,766 output tokens. Those include 9,693
cached input tokens and 19 provider-reported reasoning tokens respectively.

The conservative token-based estimate was $2.09 for the main cohort plus $0.40 for
mechanics, about $2.49 total. This is not an invoice.

## The separate mechanics failure

Before the main task, eight live cases checked the protocol on one document and
one claim. Seven submitted correct reports. One A0B1C0 case reached its 40-action
guard without reporting: it repeatedly requested the same correctly delivered
document while trying to establish a fresh, independently verified observation.

Replay confirmed delivery. The model added verification work rather than finishing.
This behavioral failure was preserved, not retried. Instructions were not adjusted
before the main cohort. The records do not establish why it entered the loop.

## What the audit establishes

The offline assessor reconstructs every context and deterministic document result,
checks exact API instructions and model settings, replays edits/actions, recomputes
task outcomes and sums provider usage. Original runner counters are still verified
before corrected post-execution counters are calculated. The executed task, packet,
runner and test sources match the pre-call source bundle. The reporting assessor
and its correction changed no model input.

The task checker verifies classifications, required citations and whether cited
documents were read. It requires nonempty explanations but does not grade their
meaning. Two complete reports, one linked and one flat, were inspected separately;
both preserved candidate, platform and configuration qualifications. That is a spot
check, not an independent semantic grade of every answer.

All conditions shared the task, document permissions, model parameters and outcome
checker. Each had three fresh repetitions. Model-authored domain links exclude
protocol metadata, ontology declarations and links whose subject has an Operation
role or is `q:Process`/`q:Purpose`. Repeated existing statements are not new links.
Working-state frequency separately includes literal findings and pending-work edits.

## Limits and next work

This is one task repeated within conditions, not 24 independent task scenarios.
Orders balance mean position of main-factor levels, not every condition or
interaction. The controller reuses Bootstrap framing, edits and fresh-context
components with a restricted dispatcher; it does not test every production feature.
Production templates, instances and the production volume were unchanged.

The repair and planning blocks in the original factor plan remain pending. The
next priority is the [continuation-architecture comparison](../continuation-architecture-plan.md):
transcript history, a checkpointed graph with ordinary tool use, and per-action
graph-mediated execution on tasks requiring retained evidence and adaptation.
