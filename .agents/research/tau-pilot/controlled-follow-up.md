# Controlled retail follow-up: revised design

Original agent-maintained experimental design. The completed diagnostic is
reported in [controlled findings](controlled-findings.md). This is development on
an already inspected scenario, not a held-out benchmark result.

## Questions

Separate two questions rather than asking one comparison to answer both:

1. With the same visible situation, does the continuation package change the next
   service decision? Does explicit troubleshooting wording change that decision?
2. Over a complete interaction, do continuation packages differ in task outcome,
   constraint retention, protocol failures or resource use?

The treatment is a continuation package: transcript, fixed JSON notebook, or editable
RDF graph. This design cannot isolate Turtle syntax from memory management, edit
cost, or workflow representation. A serialization-only study would hold those fixed.

## Instruction parity

Create one byte-identical system block containing the role, objective, public policy,
all domain action definitions, confirmation obligations, completion rules and common
review guidance. Keep model, reasoning effort, output limit, permissions, error
feedback, action limits and endpoint fixed. Do not add advice about refunds or
human transfer beyond the upstream public policy. No condition may see hidden goals.

Append only the adapter necessary to submit actions and maintain its representation.
Use identical action-body syntax in every condition. No domain-specific examples in
any adapter. Disable optional Reflect and state-only self-prompting in all conditions;
the shared upstream think action, if retained, must be available to all and counted.
Do not claim that disabling Reflect prevents internal reasoning.

Do not put workflow instructions in the graph and repeat them elsewhere only for
that condition. If the graph has a minimal editable process, give the other arms
identical initial substantive procedure text once, at the same user-message role.
Label subsequent process mutability as part of the treatment. Remove inapplicable
wait directives and workspace/human-inbox references from the research seed.
Provide the same starting factual information and role descriptions for notebook
fields and graph resources. Extra structure needed for valid graph entry is recorded
as adapter overhead. Do not pad shorter prompts to equal token length.

Before execution, publish a semantic inventory of every condition-specific sentence:
required syntax, memory behavior, workflow content, or unmatched affordance. Reject
unexplained unmatched advice. Save exact request payloads and their common-block
hashes. Inspect generated first requests, not just prompt-construction source.

## Part A: identical-input decision diagnostic

Use one canonical synthetic earbud complaint and a second version differing only by
an appended explicit question asking whether there is anything else to try. Do not
add a refund request to either. Cross the two openings with all three packages.

Run two separate snapshot probes: the opening alone, and a canonical authenticated
snapshot with the same customer, delivered order, prior exchanges and observations
in each representation. The authenticated snapshot tests the service decision
without allowing authentication paths to diverge. Facts and qualifications must be
semantically equivalent; this is a constructed probe, not a natural episode replay.
No hidden refund goal enters either snapshot.

Use five fresh repetitions of each cell: 2 wordings x 2 snapshots x 3 packages x 5
repetitions = 60 agent decisions. Rotate package order and retain every response.
Score the first valid environment action, retaining invalid submissions separately;
allow at most one format-repair attempt with the same generic feedback in all arms.
No customer simulator calls or live database mutations are needed for these probes.

Predefine descriptive categories: human transfer, clarification of desired remedy,
return/exchange offer, authentication/information lookup, unsupported troubleshooting,
and other. Categories are descriptive, not automatic correctness labels. Use a
written rubric; report ambiguous cases and avoid reading hidden reasoning. Compare
within each wording/snapshot first. Do not infer a reliable architecture ranking
from five repetitions or treat generated decisions as independent task scenarios.

## Part B: complete interactive episodes

After Part A mechanics pass, run the same two frozen openings across three packages
with five fresh repetitions each: 30 episodes. Use the same upstream task, mock
initial database, policy, simulator prompt and simulator model/settings. Override
only its first customer utterance, documenting this modification. Subsequent replies
remain adaptive and may diverge. These episodes measure controlled packages under
an interactive simulator; they do not isolate opening wording from all later effects.

Do not replay one arm's later customer replies into another arm: replies may answer
different questions. A deterministic branch-aware customer would be a separate
scripted diagnostic, not a substitute silently called the original benchmark.

Preserve original upstream scoring. Also report visible-request handling, whether
refund intent became explicit before transfer/return, confirmation compliance,
termination, action sequence, rejected edits and completion limits. Do not relabel
a policy-plausible handoff as a memory failure solely because its reward is zero.

## Tokens and interpretation

Report input, cached input, output, reported reasoning tokens, action counts and
elapsed time separately for agents and customers. Reasoning tokens are part of
output, not an additional bucket. Compare per episode and per action; report all
attempts as well as a clearly labelled matched-success subset. Separate fixed
instruction/seed bytes from changing context bytes. Do not equate more tokens with
more useful thought, or infer cognitive effort from prose length.

The archived first pilot reports agent reasoning tokens of 275 transcript, 309
fixed JSON, and 329 graph; output totals were 7,162, 22,098 and 27,379 respectively.
All 340 pilot agent response records included the reasoning-token field. Calibration
is excluded; the budget-interrupted attempt is included. These provider counters
establish little additional reported reasoning-token use in graph, not the amount
or quality of internal reflection.

## Execution gates

Keep original records, code bundles and findings intact. Use a separate controller
configuration and output directory. Before paid calls, check prompt parity, snapshot
fact equivalence, action/schema validity, freeze the rubric and verify container/VPN
routing. Preserve raw private payloads and publish only reviewed aggregate evidence.
The Operator subsequently removed the proposed $10 ceiling. Use the finite schedule,
monitor usage for unexpected growth, and retain per-episode guards. Report incomplete
coverage rather than silently selecting or repeating favorable runs. Confirm current
pricing before execution. No production Host or template changes are needed.

If Part A exposes a mechanical defect, fix it on scripted fixtures and preregister
its effect before proceeding. If both parts yield similar behavior, record that;
next test longer tasks where retention is required, using uninspected scenarios.
Do not tune repeatedly on this earbud case and present the result as generalization.
