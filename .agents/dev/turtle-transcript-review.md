# Turtle transcript integration review

The opt-in implementation was reviewed independently with Astra (Ultra reasoning)
and corrected before the integrated live trial. The review used fault-injected
transactions, scripted provider responses, actual local worker operations, and
API/Panel checks. It did not use private model reasoning as evidence.

## Corrected failure cases

- **Source binding:** a revision name alone did not detect an in-place source or
  base change. Submissions now require the inspected snapshot; worker saves compare
  revision, source digest and base under the state lock. Source reads preserve CRLF
  bytes rather than normalizing them. Proposal, result, replay and rejection paths
  use those checks.
- **Stale Resume:** an older checkpoint could recover another invocation's pending
  command before discovering a mismatch. Explicit Resume now refuses pending
  transactions before recovery or importing restored message IDs. Fresh Start can
  recover known work under its recorded identity.
- **Response validation:** incomplete final message items and malformed reserved
  comments containing tabs could reach command dispatch. Both reject before effects;
  malformed RDF parser failures become correctable proposal rejections.
- **Lexical scope:** consolidation lost the active base for later relative IRIs,
  and prune operands could use a prefix rebound after their block. Consolidation
  now emits the active base; pruning uses the scope at the prune block.
- **Human delivery:** NUL/CR literals could poison a durable queue, and a full old
  backlog plus new input could lose the new batch. Literals are escaped through
  consolidation. The interface offers messages through peek/ack, persisting before
  acknowledgement and clearing durable backlog first.
- **Profile mismatch:** selecting old graph execution with transcript instructions
  was not rejected. CLI and Panel now validate matching profiles in both directions.
- **Journal loading:** Unicode line separators inside JSON strings broke Resume.
  The loader splits only physical LF and checks the saved base as well as source.

A quiescent ledger can rebind to a relocated workspace on a fresh Start. Pending
transactions or queued delivery keep the original execution identity. Uncertain
execution remains conservative: there is no automatic replay or resolution command.
The reference explains inspection and reviewed replacement-instance recovery.

## Verification

- Full Python suite: 412 tests passed.
- Candidate wheel and source distribution built successfully.
- Separate-user Docker diagnostic passed with UID 10001, no network, protected
  Host files and credentials, source preservation and recovery without replay.
- Scripted API/container/browser diagnostic passed initialization, messaging,
  consolidation, server restart, Resume and tab switching without page errors.
- Independent focused re-review replayed the reported failures and found no
  remaining blocker in those scenarios.
- Python 3.11 syntax was checked with Python 3.14's grammar option. This was not a
  run on a Python 3.11 interpreter.

Production and the default graph protocol were unchanged during review. Live
behavior and public-default promotion are separate stages. Raw test and model
records are not published here.
