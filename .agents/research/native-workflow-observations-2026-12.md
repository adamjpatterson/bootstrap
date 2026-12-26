# Earlier native-workflow experiments

Agent-authored curated summary, 2026-12-25. These studies used the earlier native
function-tool workflow. They do not directly test the later per-action graph-exchange protocol.
Complete replication artifacts are not included; see [evidence availability](README.md#evidence-availability).

## Reflect calls were selective

The earlier graph asked the model to act, call a separate reflect tool, and then
choose its next step. Some runs followed that alternation; others skipped the
explicit reflect call. Recorded tool order shows whether a call occurred, not
whether an unobserved internal assessment occurred.

One ambiguity was procedural: Act required Reflect after an action, while Preserve
could save, check its result, and finish directly. A checking tool could therefore
fit a route other than Act. Later clarification and a developed graph produced
9 immediate Reflect calls after 9 eligible actions on a small repair, compared
with 4 of 9 in the other developed graph. Both passed all eight independent checks.
The developed graphs differed in several ways; this did not isolate one sentence.

A replay study examined a more specific conflict. Some self-authored prompts said
to verify a save and finish, omitting the graph's intervening Reflect step. Across
two selected recorded contexts and two repetitions per wording/role combination,
process-preserving wording led to a requested Reflect in 7 of 8 branches, versus
2 of 8 with the original shortcut wording. No proposed action was executed.

User-role branches requested Reflect in 5 of 8 cases; assistant-role branches did
so in 4 of 8. This small conditional comparison showed no clear role advantage.
Changing wording affected both its authored argument and delivered repetition;
changing role kept the originating call, acknowledgement, and delivered message
consistent. Earlier prompts remained present. These were local counterfactual
replays, not reliable adherence rates or a test of reflection's usefulness.

A later live repair pair did not establish an improvement. Both first cycles
followed Reflect after every eligible result. The modified instance later omitted
some calls and completed; the original paused at its 32-call cycle allowance.
An unfinished control cannot be scored as an inability to repair. Observer setup
also required corrections during the first run, limiting the comparison further.

## Representation comparisons did not establish a reasoning advantage

The graph-versus-prose pilots varied how starting domain facts were represented.
Both conditions still had the same Bootstrap process graph. They were not a
comparison with an entirely graph-free agent.

| Study | Observation | Important limit |
| --- | --- | --- |
| Representation 01 | Both implementations passed 19 feature checks and eight baseline tests | Neither completed the full requested workflow within its allowance |
| Representation 02 | Graph completed the revision; prose stopped on an incomplete output before its edit ran | Interrupted comparison; the unchanged baseline was not a completed wrong solution |
| Representation 03 | Four implementations passed the original 27 checks | Later audit found one prose attempt lacked a final save and failed three additional scope checks |

In Representation 03, graph-assigned attempts used fewer input/output tokens in
both pairs. In the first pair, where both saved and passed all recorded checks,
uncached input differed by only 138 tokens (0.28%). In the second, persistence and
later correctness differed. Combining those totals would compare unequal outcomes.
The three extra scope checks were post-hoc and were applied to every candidate;
the original scores were preserved. They exposed an incomplete evaluator.

## A practical interface lesson

Exact copying of long revision IDs caused rejected saves in both representation
conditions. One attempt repeated a one-character omission after rereading the ID
and stopped without saving its revised findings. The stale-write protection was
working; asking the model to transcribe the precondition created avoidable work.

The Host now binds edits to the snapshot already supplied to the model, retaining
strict worker-side revision checks. Explicit property-value replacement also avoids
copying an old literal just to replace it. A deterministic replay verified those
mechanics; it did not repair or rescore the original behavioral trial.

These observations support inspecting interfaces and completion criteria alongside
model behavior. Passing code checks, a report, a normal stop, and a successful
continuation save are distinct outcomes.

Archive sources: Reflect 01–06, Representation 01–03, Package 01, and the Host
bookkeeping follow-up. These studies changed tasks and sometimes models; their
counts should not be pooled into a single success rate.
