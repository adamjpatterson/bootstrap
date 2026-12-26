# Reflect directive implementation

> Scope: This design describes the optional per-action graph-exchange profile. The default Turtle transcript uses Review procedures and has no dedicated Reflect directive.

Reflect is an optional GEP directive, expressed as `x:Round x:directive x:reflect`
with one IRI `x:result` and a nonempty literal-body self-prompt. It uses the normal
submission interface, not native tools or a separate message-role injection.
The model chooses the prompt content, resource name, and domain relationships.

## Lifecycle

- Validation rejects empty/NUL prompts, invalid destinations, mixed action
  fields, and invented pending pointers before a commit or action.
- The Host preserves exact prompt text on the selected resource with origin
  Model, pending status and the submission ticket. It consumes Round's result,
  sets the directive to continue, and installs pendingReflection in the same
  revision-bound model submission commit. No external action runs.
- Fresh input remains two user messages: complete graph and revision receipt.
  The receipt points to the model-authored prompt without repeating its text.
- The next accepted submission clears the pending pointer and marks retained
  prompt metadata presented. Rejection, API failure, limits and Operator pause
  do not consume it. Consumption is a mechanical acknowledgement, not a claim
  that reflection or a correct answer occurred.
- Explicit repeated Reflect creates a new handoff. Resource reuse replaces old
  protocol metadata; model-pruned history is not recreated. Model traversal and
  semantic response remain unenforced. Existing conservative transaction recovery
  still applies: an unacknowledged model commit requires inspection.

`graph_reflection.py` handles focus metadata; `graph_exchange.py` validates and
commits it through the existing ledger/CAS boundary. `graph_runtime.py` recognizes
Reflect as continuation. New reflection_pending and reflection_consumed events
expose handoff identities in JSON/Activity and readable console progress.

## Verification

- 353 Python tests passed, including 16 new Reflect tests for exact text,
  authorship/focus, subsequent actions, repeated resource reuse, pruning, stale
  revisions, rejected frames, API errors, malformed metadata, call/cycle/input
  limits, Operator pause, and recovery after an acknowledged model commit.
- Candidate wheel and source distributions built. System graph and Process graph
  syntax and Host compilation are checked through the existing suite.
- Scripted separate-worker Docker diagnostic passed: initialization, worker
  boundaries, graph-only continuation, request/reply/send, Pause, server restart,
  and Resume without action replay.
- One live VPN positive control completed in five calls: Reflect, shell write,
  read_file, send_message, stop. The self-prompt requested independent file
  verification. The next graph contained its exact text, origin Model and pending
  status, and the receipt identified it as self-authored. The subsequent accepted
  response consumed the focus. A later read and direct artifact inspection
  confirmed exactly 11 expected bytes. No rejected proposal or provider/exchange
  error occurred. Every request had only the full graph and receipt, without
  native tools or prior transcript. Original graph hashes remained unchanged.

This positive control establishes handoff mechanics and observable follow-up;
it does not establish spontaneous reflection or improved reasoning. Raw model
records and deployment details remain private. The live candidate was isolated;
the running release GUI/container was not upgraded. No release version, tag or
PyPI publication is part of this implementation step.
