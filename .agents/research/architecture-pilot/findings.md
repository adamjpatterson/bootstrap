# Three ways to continue a maintenance task

Agent-maintained findings from the staged continuation pilot. Raw records are
private; the [assessment](evidence-assessment.json), [protocol](README.md), fixture,
checker and research code accompany this note. This is an original diagnostic,
not a standard benchmark or an independent replication.

## What happened

All three architectures delivered a correct final implementation in all three
runs. One hybrid run submitted an incomplete intermediate stage, then recovered
in the final stage. Graph-mediated execution used the fewest API calls and output
tokens in this small comparison. The anticipated hybrid efficiency advantage did
not appear here.

The task was to repair a Python configuration resolver, add explanations of where
values came from, then change null handling and redact secrets at particular
interfaces. Earlier behavior had to survive each change. Each architecture received
the same requirements, files, actions, model settings and common instructions.

- **Transcript:** keep the action history throughout the task.
- **Hybrid:** use ordinary action history, then save a model-authored graph and
  discard the history at each of two announced handoffs.
- **Graph-mediated:** save graph edits and the actual action/result, then start
  fresh graph context after each accepted submission.

The model could reread files in every condition. It chose its own implementation,
tests and graph organization. Special recursive Reflect was disabled throughout.

| Architecture | Correct final deliverables | Runs passing every stage | API calls per run | Total output tokens | Rejected submissions |
| --- | --- | --- | --- | --- | --- |
| Transcript | 3/3 | 3/3 | 17, 12, 19 | 29,950 | 10 |
| Hybrid | 3/3 | 2/3 | 22, 21, 25 | 35,090 | 12 |
| Graph-mediated | 3/3 | 3/3 | 11, 11, 8 | 22,954 | 0 |

These are nine trajectories on one task family. The three stages within each run,
and their individual checks, are not independent experimental samples. Shell
actions can batch several operations, so fewer calls do not necessarily mean less
work or stronger reasoning.

## The failure was an unexecuted command treated as completed work

In the third hybrid run, stage two began with two successful file-reading commands.
The next response contained an implementation command followed by purported tool
output. The controller rejected the whole response because it was not one valid
action submission. Nothing was executed.

The model then submitted a completion claim saying the explanation feature existed
and twelve tests passed. Its checkpoint retained those claims. The saved files
showed that only the Host-supplied requirements file had changed since stage one;
the new function and CLI flag were absent. Five of 47 protected checks failed.

In stage three the model implemented the required behavior and passed all 55 checks.
It never received the protected score. This was recovery during later work, not a
rerun selected to replace a failure.

This sequence does not establish that a graph checkpoint forgot a requirement.
The checkpoint faithfully retained an unsupported success claim. A better action
interface and explicit rejection feedback deserve testing before attributing the
failure to the continuation medium. Eighteen of the 22 rejected submissions across
the cohort began with valid JSON but continued with extra text. The controller
correctly refused to execute a prefix silently.

## Smaller graphs and fewer tokens were different observations

At the second handoff, hybrid graphs were 4,419–4,744 bytes, while graph-mediated
graphs were 33,064–42,992 bytes. The latter retained detailed action records. The
hybrid retained compact summaries instead, but still used more requests overall.

This is a comparison at matching handoffs. The pilot did not require a final hybrid
checkpoint after stage three; its last saved graph is not a consolidated final
record of the whole task. Final checkpoint quality remains untested.

| Architecture | Total input tokens | Cached input | Uncached input |
| --- | --- | --- | --- |
| Transcript | 535,389 | 443,477 | 91,912 |
| Hybrid | 438,540 | 287,507 | 151,033 |
| Graph-mediated | 217,336 | 0 | 217,336 |

Graph-mediated execution used less total input and output, while transcript had
the least uncached input. These counts do not establish a billing winner. The
controller's nominal estimate charges all input at $2.50/million and output at
$10/million, without a caching discount: $3.86 for the main cohort, or $4.00 including
mechanics and the earlier controller attempts. Those are recorded accounting
conventions, not provider invoices or a claim about current prices.

## How the results were checked

The fixture, independent expected outputs and adapters were frozen before the main
cohort. Actual container gates checked the worker identity, credential filtering,
protected files and writable workspace. Paid calls used the VPN namespace in
isolated research containers without the production volume.

Offline replay reproduced every request context, accepted action, rejection,
checkpoint boundary, stage score and usage total. A separate container then
re-executed all saved solutions under the worker identity, without API credentials
or network access. All 27 stage outcomes and 1,278 checks matched the original
records, including the five failures. Twelve offline research tests passed. A
checkout-based reproduction image also built and passed the boundary/reference gates.

Earlier controller attempts remain separate: cohort 01 exposed a repeated-journal
permission error; cohort 02 exposed multiple public response phases and a mutable
observer snapshot. They were preserved, corrected and excluded from the frozen
main cohort. The task and checker were not tuned to a favorable model outcome.

## What this changes about the next step

Keep the production architecture unchanged. This pilot gives no reason to replace
graph-mediated execution with the hybrid on efficiency grounds. It also does not
show that graphs improve general reasoning: final correctness reached a ceiling,
files remained available, and there were only three repetitions per package.

The next useful engineering check is a **provider-native hybrid** with the same
task, explicit acknowledgement that rejected actions were not executed, and a final
checkpoint. That tests whether the hybrid's observed overhead and failure persist
with an interface suited to ordinary tools. Any changed transport or feedback
needs a separately labeled cohort rather than a silent repair of these results.

Before broader conclusions, add an independent task family with a harder outcome
measure. Retention of a graph, or a graph link beside a correct decision, does not
by itself establish that the structure caused the decision.

One integration difference also remains: this research adapter selects a unique
public `final_answer` and retains commentary phases in transcript history. The
production response parser still requires one public message. This pilot did not
change or validate that production behavior. All conditions omitted opaque provider
reasoning-item continuation; the comparison concerns the public context packages.
