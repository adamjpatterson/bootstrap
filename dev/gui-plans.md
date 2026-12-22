# Current GUI work

Use [GUI terminology](gui-terminology.md) for interface names and
[MAINTENANCE.md](../MAINTENANCE.md) for implementation invariants. Completed plans
remain in Git history; this file tracks current direction rather than repeating
implementation instructions.

## Current priorities

1. Finish the Operator’s documentation refinements and minor GUI polish. Preserve
   their wording choices and agree on any consequential wording changes.
2. Refresh the README screenshot after the intended visual refinements.
3. Design a container deployment with networking through the Operator’s VPN.
   The Operator reports VPN authentication and a VPN router are ready. Container
   VPN integration remains outstanding. Basic container implementation and checks
   are recorded in verification history; keep machine-specific routing outside
   the repository.
4. Use the application on sustained tasks and record what actually happens.
   Existing graph mutation and handoff checks establish mechanics; they do not
   establish improved reasoning or long-term self-direction.

These priorities can change through discussion. Avoid adding infrastructure or
features merely because a completed implementation plan once mentioned them.

## Implemented foundation

- Three resizable columns, persistent Conversation, and contained scrolling.
- Instance directory tree with explicit Open/New actions and browser-owned roots.
- Configuration review and explicit initialization; form and TOML share a draft.
- Start/Pause/Resume together in the Instance footer.
- Activity run selection, resizable columns, and SSE updates without polling.
- `request_message` and `send_message`, with reply IDs and continuation support.
- Embedded type filters and a toolbar independent of legend population.
- GUI-first README and separate CLI/reference documentation.
- Non-interactive direct runs, read-only invocation inspection, and a documented
  HTTP/SSE API shared by GUI and headless clients.

For prior checks and their limits, use [verification history](verification-history.md)
and the dated [integration review](review-2026-12-20.md).

## Deferred: directed relationships and process exploration

Make evolving processes easier to understand when viewing Operation nodes.
Every RDF triple is directed from subject to object. `q:next` is an
application-defined property for process transitions, not a universal RDF
convention. A mutated graph may introduce other properties.

- Show readable arrowheads, including reciprocal edges and self-loops, across
  useful zoom levels.
- Offer predicate labels and relationship filters using full predicate identifiers.
- Explore paths through selected predicates without hard-coding `q:next` or
  treating every relationship as control flow. Use vocabulary definitions to
  explain meanings; leave ambiguous semantics for the Operator to interpret.
- Keep filtering, navigation, counts, and SVG exports consistent. View controls
  must not change graph contents or model execution.

Start generic direction and predicate controls in Turtle Explorer, then integrate
here. Consider a process-oriented layout separately. Check branches, cycles,
reciprocal edges, self-loops, and newly introduced predicates.
