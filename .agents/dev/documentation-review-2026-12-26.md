# Documentation alignment review

Reviewed Operator documentation, current agent guidance, research navigation, and
historical scope labels against the Turtle transcript default and embedded
Bootstrap instructions. Two independent read-only reviews checked reference/API/
deployment claims and agent-note navigation. No private instance data was used.

## Corrections

- Distinguish private Host journals/checkpoints from temporary actual-result
  comments intentionally supplied in the working document.
- Describe cycle start, saved source/base checkpoints and new API invocations
  without implying ordinary Start strips unconsolidated comments.
- Remove references to the retired update_state tool from retention guidance.
- Update continuation terminology and current indexes; label native and earlier
  graph-exchange designs as historical without rewriting experimental outcomes.
- Correct stale feature-branch/publication descriptions and the runtime module
  docstring. Current protocol remains documented in docs/reference.md.

## Warning-reporting follow-up

The worker can return retention_warning after a successful revision commit.
The review found that ordinary transcript saves dropped the warning before
Activity or verbose progress could show it; read_state does not retain it.
The subsequent implementation reports each received worker warning immediately
as a durable revision_retention_warning event, correlated with revision and
transaction. Progress and Activity show its text. Save success, action execution,
retention policy and model-visible graph content remain unchanged. Independent
fault injection verified recovery after reporting fails following either save:
repeated recovery does not replay the action. A journal-write failure can still
pause execution under the existing durable-journaling policy. Initialization
and migration continue printing their returned warnings separately.

## Verification scope

The initial review changed documentation and a module docstring only. The later
warning-reporting correction is covered by focused regression checks. All 50 Markdown documents passed local target and anchor checks; public
Python, JSON and Turtle examples passed syntax checks, and SVG XML parsed. CLI
help and configuration were compared with the reference. Historical test counts and study results retain their original
scope. No paid model calls or production deployment belong to this review.


The broad regression run passed 419 tests. The final focused run also passed all
14 transcript-runtime tests (including an additional result-save/consolidation
warning case) and seven progress tests. Chromium verified visible Activity warning
text and expanded revision details using an injected event and no model calls.
Package builds and Twine validation passed.
