# Process-factor study: evidence reconciliation

Agent-maintained research workspace. This is an original synthetic diagnostic, not
an established benchmark. See the [study plan](../process-factorial-plan.md) and
[plain-language findings](findings.md).

The first block compares eight graph conditions on one fixed evidence-review request.
Each condition varies process packaging (A), connected-resource guidance (B), and
optional Reflect availability (C). No customer model is used. The production Host,
its templates and existing instances remain unchanged.

## Frozen first-block protocol

- Model: gpt-6.2-sol, medium reasoning, 4096 output tokens, default service tier.
- Every initial packet has the same task, ontology reference and workflow clauses.
  A changes how those clauses are packaged into one or five operations and their
  process edges. B adds one connected-resource sentence. C changes only the special
  self-prompt contract and whether that directive is accepted.
- All conditions may review results, revise their graph and use open vocabulary.
  No link count, pruning behavior, special self-prompt or path traversal is required.
- Actions: catalog, read_document and submit_report. The dispatcher accepts document
  IDs only, not filesystem paths. No shell, network or checker-reading tool exists.
- The eight-document dossier concerns one shipping candidate, platform-specific
  validation, opt-in configuration, an earlier rejected candidate and missing results.
  The request contains eight claims. Lack of testing is distinguished from failure.
- The protected checker scores exact classifications, coverage and required citations.
  Cited documents must have been read. Additional known citations do not automatically
  fail; citations outside expected relevance are flagged for review. Explanation prose
  must be nonempty but is not semantically graded by this checker.

Before the cohort, run eight live mechanics cases on a separate one-document,
one-claim calibration task. Preserve any defects and changes separately. Freeze
packets after mechanics; do not tune conditions against the evidence-task outcome.
Then run three fresh repetitions per condition: 24 evidence-review episodes. The
three eight-case orders rotate/reverse a predefined permutation. Main-factor levels
have equal mean serial position in each block; this is not full position balancing
for every condition or interaction. Report that limitation.

Primary behavioral measurements are model-authored named domain-link additions,
removals, distinct additions, retained links and process-to-domain changes. Seed-only
links, Round, Host result fields, ontology declarations and reflection metadata do
not count as new domain links. Record procedure edits and anonymous nodes separately.
Submission metrics precede the Host's result write. More links are not a better score.

Task outcomes, citation checks, actions, requests, input/output/reported reasoning
and cached tokens, rejection counts, Reflect selections and elapsed time accompany
the structural measurements. Keep all failed or incomplete runs. The Operator has
removed a monetary ceiling; finite call/action/input/time guards remain. Stop for
broken mechanics, unexpected usage growth or provider failure. No automatic retries
or favorable-result reruns. Restore/replay evidence offline before interpretation.

This first task is moderate in size. It tests whether organization responds to the
three factors; it need not demonstrate a memory or reasoning advantage. Analyze
factor effects within this task, not as independent evidence from 24 task scenarios.
The planned repair and planning tasks are subsequent blocks, not completed evidence.

## Files

- `task.py`: model-visible dossier/action schemas and controller-only checker.
- `packets.py`: eight packet constructors and semantic/hash audit.
- `run.py`: private-record controller, deterministic dispatcher and structural metrics.
- `test_study.py`: offline checker, factor-independence, protocol and boundary checks.
- `measurement.py`: corrected declared-role link counts and post-hoc working-state frequency.
- `assess.py`: offline replay of saved contexts, requests, observations, outcomes,
  edit counts and provider token usage; aggregate tables contain no dialogue.

Models see the request graph and tool results, not source modules or answer keys.
Raw requests, model outputs, results and graph revisions belong in private records.
Publish only reviewed aggregate evidence. Preserve source bundles and exact packets.

Run offline checks from the application checkout with the isolated research environment:

```bash
PYTHONPATH=.agents/research/tau-pilot python -m unittest discover \
  -s .agents/research/process-factorial -p 'test_*.py' -v
```

`run.py --phase mechanics|evidence --output PRIVATE_DIRECTORY` audits and saves
packets without model calls. Add `--live` only inside the isolated VPN container.

Measurement version 2 corrects reserved-name exclusions and includes literal comments.
See the correction in [findings](findings.md). Original runner counters are preserved.
