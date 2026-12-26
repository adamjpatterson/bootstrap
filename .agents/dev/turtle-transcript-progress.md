# Turtle transcript implementation

Work is on `feature/turtle-transcript`; `main` preserves the earlier implementation.
This is staged implementation guidance, not the current Operator contract.

## Stages

1. **Parser and consolidation — verified.** New proposals append exact source.
   Real comment spans come from RDFLib parsing, not a line regex over literals.
   One command, prune/add consolidation, stop/wait and Host-only result controls
   are distinguished. Prefix/base scope, literal hashes, boundary collisions and
   anonymous-node restrictions have focused checks.
2. **Worker transactions — verified for shell.** An opt-in source-preserving
   worker save leaves existing `update_state` behavior unchanged. Host intent,
   execution claim, actual outcome and final source are durably correlated.
   Interrupted commits recover; uncertain execution is never automatically repeated.
   State changes that preserve RDF meaning but alter source still conflict.
3. **Live mechanics — passed one trial.** Four model calls, no rejected proposals:
   create/inspect a file, consolidate retained findings, verify again, stop. The
   task explicitly requested a handoff, so this is not evidence of a preferred
   consolidation frequency, reasoning improvement or caching benefit.
4. **Host integration — next.** Preserve messaging, file reading, limits, API
   retries, pauses/resume, event observability and protocol-specific input loading.
   Do not mix pending transactions from different protocols. Keep existing instances
   inspectable and executable through their explicit existing protocol.
5. **GUI, documentation and release — outstanding.** Exercise human delivery and
   reply linkage, automatic graph refresh, pause/resume and actual deployed worker
   boundaries. Update input templates and conventional Operator docs together.
   Change defaults only after these checks; no production switch has occurred.

## Verified baseline

- Full suite: 386 tests passed after the parser/transaction changes, including
  33 transcript tests and actual local worker saves.
- Parser suite: passed with RDFLib 7.6.0/Python 3.14 and 7.1.0/Python 3.13.
  RDFLib 7.1.0 itself failed to import on Python 3.14; that combination did not
  reach protocol tests and must not be reported as a protocol compatibility pass.
- Wheel and source distribution built. The built candidate is a prototype, not a
  release artifact to upload with the unchanged version number.
- `tests/transcript_smoke.py` passed in a separate-user, read-only Docker container
  with no network or production volume: UID 10001, credential filtering, protected
  Host files, source prefix preservation, recovery, consolidation and viewer render.
  The first diagnostic mistakenly checked a worker-owned shell's environment;
  corrected it to target the root controller PID, then reran successfully.

The live trial used `gpt-6.2-sol`, medium reasoning, a maximum 8,192 output tokens,
and an isolated VPN-connected container. It used 5,010 input tokens and 633 output
tokens, with zero reported cached input. Exact source and immutable image identity
were frozen before calls in private research records. No production volume was
mounted and the existing GUI server remained running.
The worker/workspace identity guard was added after that frozen live run and
verified separately by deterministic tests and the rebuilt container diagnostic.

Offline replay checked request identity, valid Turtle context and each accepted
proposal's source prefix. Actual Host outputs showed matching file bytes before
and after consolidation; the controller also recorded a successful final file
check. No separate workspace snapshot was captured in this first mechanics trial.

## Protocol refinements during implementation

The LF prototype uses optional `final=strip` to remove a framing newline when the
payload did not end with one. This is needed for exact text recovery; a separate
line terminator alone cannot represent an absent final newline.

Normal stdout/stderr are literal comment payloads. CR/NUL-containing values remain
encoded in Host metadata rather than being silently normalized. Model proposals
currently require LF. Supporting CRLF proposals needs explicit tests and contract
changes before it can be advertised.

Only a unique public final response can execute. Public intermediate commentary is
retained as inert comment blocks; private reasoning items are not inspected or
converted into transcript content. Model attempts to supply Host result controls
are rejected. This is distinct from the existing production response parser.

The prototype advertises shell only. JavaScript payload framing is tested, but a
JavaScript interpreter is not an installed or advertised worker capability yet.
No broad timing, cost or architecture ranking follows from this mechanics trial.
