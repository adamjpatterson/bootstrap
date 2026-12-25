# Graph-only transition implementation

## Baseline

Starting commit: `b795005`; published baseline: 0.8.0. Development branch:
`refactor/graph-only-execution`. The preceding review passed 413 tests.
The running GUI container and all existing instances remain outside this refactor.

Compatibility inputs are recorded in `tests/fixtures/graph_only/compatibility.json`.
Graph pauses are generated through the real pre-refactor runtime in regression
tests; these exercise actual saved state and identity rather than invented receipts.

## Coverage ledger

Native execution remains enabled until graph replacements protect the shared
contracts. Native-only dispatch and role-reflection tests will be retired only
when their execution capability is removed. Worker CAS, migration, adoption,
archives, read-only history and state validation remain supported.
