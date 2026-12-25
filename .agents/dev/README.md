# Development workspace

Agent-maintained notes for development. Operator documentation lives in
[docs/](../../docs); standing instructions are in [MAINTENANCE.md](../MAINTENANCE.md).

Read selectively:

- [Plan: Graph-Only Execution Transition](graph-only-transition-plan.md): staged implementation, compatibility rules and verification gates; not implemented.

- [Native-mode removal review](native-mode-removal-review.md): shared dependencies, compatibility decisions, and staged regression gates; removal not implemented.

- [Documentation/resource review](documentation-review-2026-12-25.md): protocol alignment, example corrections, and verification scope.

- [Graph exchange integration](graph-exchange.md): current integration design and verification scope.

- [Fresh-context commits](fresh-context-commits.md): graph-save cycle boundaries and verification scope.

- [Host bookkeeping](host-bookkeeping.md): mechanics delegated to the Host and boundaries for future changes.
- [Current GUI work](gui-plans.md): priorities, implemented foundation, and deferred features.
- [GUI terminology](gui-terminology.md): shared names for interface areas.
- [GUI wrap-up review](review-2026-12-22.md): recent asynchronous fixes and browser checks.
- [Earlier integration review](review-2026-12-20.md): dated findings and corrections.
- [Verification history](verification-history.md): prior checks and their limits;
  optional reading when relevant to an investigation.

Keep current plans distinct from historical observations. Do not turn old test
counts, completed plans, or release preparation into standing instructions.
