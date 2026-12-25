# Documentation and resource review — 2026-12-25

## Scope

Reviewed README, all four Operator documents, root AGENTS, agent maintenance and
workspace guidance, bundled System/Process/bootstrap/exchange inputs, configuration
schema/defaults, and the diagrams used by current documentation. Compared relevant
API routes, request construction, event filtering, ownership, and cycle boundaries
with their implementation. Historical development records remain dated observations;
they were not rewritten to resemble current instructions. Human-review notices
remain: this agent review does not constitute the planned human review.

## Corrections

- The separate-user installation no longer pins an obsolete release. Its example
  explicitly selects graph mode; omission otherwise selects native compatibility.
- The ownership table includes protected graph-exchange recovery metadata.
- Activity and API-payload descriptions distinguish graph frames and fresh cycles
  from native tools and within-cycle transcripts.
- Inspection arguments cover graph actions and custom record directories.
- Research guidance describes development as inquiry progresses, without claiming
  that a mutation is required every cycle.
- The shared bootstrap prompt describes ownership without referring to a native
  update_state tool that is absent in graph mode.

The bootstrap wording change applies to future prepared copies. Existing instance
inputs and the running container were not changed. The live linked-file comparison
used its frozen earlier image and instructions; it did not test this later wording
cleanup. Raw experiment records and findings remain in the private deployment repo.

## Verification

413 Python tests passed. Wheel and source distribution builds passed, and both
artifacts passed Twine validation. Checked 179 local links across 17 Markdown
files, including repository-hosted image/source links. All 26 CLI flags shown in
help are covered by the reference. Bundled Turtle and documentation SVG files
parsed; bundled and separate-user example TOML passed application validation, with
the latter explicitly selecting graph mode. Current graph/System diagrams match
the seed branches and protocol ownership; older native diagrams remain historical
assets and are not used for the default graph-mode explanation.

No UI code or packaging configuration changed, so prior browser and independent
installation checks were not repeated. This was a documentation/resource review,
not a fresh deployment-hardening audit or a provider-compatibility survey. Build
artifacts retain the development checkout's 0.8.0 version and must not be uploaded
over the already published release. No version, tag, release, or container rollout
was made in this pass.
