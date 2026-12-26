# What changes the graph’s organization?

Agent-maintained research notes. This is the first fixed-request task in the
[three-factor study](README.md), using an original synthetic dossier.

## The question

Earlier comparisons changed three things together. Here we separated them:

- **Process packaging:** the same five workflow instructions placed in one operation
  or in five connected operations.
- **Connection guidance:** whether the instructions suggest meaningful links between
  named findings, evidence, decisions and pending work.
- **Reflect availability:** whether the model may submit a separate self-prompt.

All eight combinations received the same evidence-review task, document actions,
model settings and outcome checker. Each combination ran three times with fresh
state. The task asks for eight classifications about a software release, including
claims whose evidence applies only to a particular platform or configuration.

## The result in plain language

**The connection-guidance sentence was the clearest contributor to additional
model-authored links on this task.** With it, 11 of 12 runs added named domain
links. Without it, none of the 12 did.

All 24 main-task reports passed: 192 of 192 classifications were correct, and all
required citation/read checks passed. This task therefore distinguishes how the
model organized information, but does not show that the extra links improved its
answers.

The five-operation process alone did not produce additional domain links. Among
runs with connection guidance, the five-operation condition averaged more links
than the one-operation condition (24.33 versus 13.83). That is a possible secondary
pattern to investigate, with only three repetitions per combination. It does not
isolate the effect of edges from the other packaging changes.

**No run selected Reflect**, including the 12 main runs where it was available.
Those runs could still assess results within an ordinary response. We measured
availability and instruction effects; we did not measure the effect of actually
executing a self-prompt. Availability was associated with fewer added links in
these samples, but three repetitions per cell cannot establish a stable pattern.

For example, one linked graph attached separate Linux, Windows and configuration
findings to the source documents. One flat graph retained those qualifications in
literal findings and Host results instead. Both final reports handled the same
scope distinctions correctly.

| Guidance | Runs adding links | Mean distinct links added | Mean input tokens | Mean output tokens |
| --- | ---: | ---: | ---: | ---: |
| Without connection guidance | 0/12 | 0.00 | 24,878.9 | 2,143.2 |
| With connection guidance | 11/12 | 19.08 | 26,966.8 | 2,337.2 |

Output includes provider-reported reasoning tokens. Input includes cached tokens.
The extra output here is modest compared with the earlier retail pilot; this is a
different task and common instruction set, so it is not a direct cost replication.

## All eight combinations

A1 means five connected operations; A0 means one operation. B1 adds connection
guidance. C1 permits Reflect. Link counts below are distinct additions in repetitions
0, 1 and 2, not the number of links remaining at the end.

| Combination | Added links in each repetition | Reports passing | Total output tokens |
| --- | --- | ---: | ---: |
| A0B0C0 | 0, 0, 0 | 3/3 | 6337 |
| A0B0C1 | 0, 0, 0 | 3/3 | 6463 |
| A0B1C0 | 18, 15, 17 | 3/3 | 7292 |
| A0B1C1 | 0, 16, 17 | 3/3 | 6627 |
| A1B0C0 | 0, 0, 0 | 3/3 | 6801 |
| A1B0C1 | 0, 0, 0 | 3/3 | 6118 |
| A1B1C0 | 20, 24, 41 | 3/3 | 7171 |
| A1B1C1 | 25, 16, 20 | 3/3 | 6957 |

The full [aggregate audit](evidence-assessment.json) also records retained links,
removals, literal edits, actions and token counts. In one run, pruning removed nine
of its added domain links before completion; added and retained counts therefore
differ. Process/procedure edits are recorded separately.

There were four rejected main-task submissions. Each used a patch that added an
execute directive without removing the existing directive, violating the one-directive
contract. The next responses corrected these submissions within their original
episodes. All first outputs and rejections remain in the private records; no episode
was rerun. There were 240 document actions and 244 API responses in the main cohort.

The conservative controller estimate was **$2.09 for the main cohort**, plus **$0.40
for mechanics**, about **$2.49 total**. These are token-based estimates, not an invoice.

## How the records were checked

The offline assessor reconstructs every submitted context and deterministic document
result. It checks the exact API instructions and model settings, replays edits and
actions, recomputes task outcomes and structural counts, and sums provider token
usage. The executed task, packet, runner and test sources match the bundle saved
before paid calls. The reporting assessor was written separately after execution
started; it does not change model inputs.

The task checker verifies all eight classifications, required citation coverage,
and that cited documents were actually read. It requires nonempty explanations
but does not grade their meaning. Two complete reports were inspected
separately, one from a linked graph and one from a flat graph; both preserved the
relevant candidate, platform and configuration qualifications. That inspection
is a spot check, not an independent semantic grade of every answer.

Domain-link counts exclude seed process links, ontology declarations and Host
request/result metadata. They count named-resource connections authored by the
model. Repeating an existing link does not add another distinct link. More links
are an organizational observation, not a higher task score. A count of zero
still permits literal findings, the initial process and Host-recorded results in
the graph; it does not mean the model worked without graph state.

## The separate mechanics failure

Before the main task, eight live cases checked the protocol on one document and
one claim. Seven submitted correct reports. One case, A0B1C0, reached the
40-action guard without submitting. It repeatedly requested the same document
while trying to establish a fresh, independently verified observation.

Replay confirmed that the Host delivered the requested document correctly. The
model kept adding a new verification step rather than completing the report.
This is a real behavioral failure, preserved separately from the main task. It
was not retried, and instructions were not adjusted before the main cohort. The
records do not establish why it entered that loop.

## Limits and the next question

This is one task repeated within each condition, not 24 independent task scenarios.
The orders balance the mean position of each main-factor level, not every
condition or interaction. Process packaging changes node count, placement and
edges together; it does not isolate topology alone. Reflect availability also
changes the instruction text, so it cannot by itself establish an effect of
executing a self-prompt.

The controller uses Bootstrap Graph’s framing, editing and fresh-context
components with a restricted document dispatcher. It is a research controller,
not a test of every production Host feature. Production templates and existing
instances were unchanged. Runs used an isolated container sharing the healthy
VPN’s network namespace, without the production instance volume.

The repair and planning blocks remain pending. Before making the task larger,
use these findings to distinguish a change in representation from an improvement
in work. A follow-up requiring previously retained evidence would be more
informative about usefulness than another immediate classification task.
