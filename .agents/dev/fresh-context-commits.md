# Fresh context on graph commit

> Scope: Historical native-workflow design and verification for the 0.7.0 save boundary. Current Turtle transcript cycles restart on explicit consolidation.

Authorized design: every successful native update_state saves one atomic batch,
ends the current cycle, and requests a fresh cycle from the committed graph.
Failed saves keep the current context only after unchanged active state is confirmed.
If acknowledgement is lost, read back state: reload a changed revision fresh, or
pause without automatic resume when the outcome cannot be determined. Subsequent tool calls from the old response
are resolved as skipped errors without execution. User-role self-prompting remains
available within a cycle; this work does not promote the Process graph to system.

Carry a compact graph_revision receipt into the immediate next fresh context:
revision, reason, and any retention warning. It contains no prior task transcript.
If a run allowance prevents that next call, preserve a fresh-context pause where
applicable; never resume the pre-commit transcript. Between-cycle checkpoints
must not contain that transcript. Old pauses with different execution semantics
must be rejected with guidance to start fresh from their saved graph.

Keep finish_cycle for stopping or restarting without a mutation. Update the
system graph, Process graph's save procedures, tool descriptions, README,
reference/API event contracts, diagrams, and tests. Host call/identity controls
and atomic worker/CAS semantics remain unchanged. Verify successful/failed saves,
retention warnings, trailing tools, queued reflections, budgets, operator stop,
resume, and actual native worker state. No paid run or deployment is implicit in
this implementation task; first use deterministic integration checks.

## Verification

Implementation prepared as 0.7.0; not published or deployed. The complete suite
passes 356 tests, including 13 save-boundary regressions and actual worker/CAS
integration. Coverage includes unchanged failures, lost acknowledgement, uncertain
commit outcome, skipped trailing tools, reflections, receipts, budgets and resume.
Chrome checks passed initialization, graph loading, retained purpose, text display
preferences, tab viewport stability, and unsaved-resume protection with API calls
disabled. Wheel and source builds passed Twine and isolated installation/init.
The updated workflow SVG was inspected in Chrome.

Existing Operator instruction copies are not overwritten. Use freshly initialized
instances for the first live comparison, or explicitly review/adopt the updated
instructions. Preserve old experiment inputs and do not resume their old-policy
transcripts. A private live pilot now verifies one successful commit and completed-work
handoff: gpt-6.2-sol made ten API attempts across two cycles, followed four shell
actions with reflect, saved one revision, and stopped from fresh context. The
next API input was exactly the saved graph plus matching receipt. All eight
independent code checks passed; 23 earlier active graphs were unchanged. No
procedure edits occurred. This does not test ongoing work across the boundary or
establish a reasoning benefit. Complete protocol/results and the exact wheel were retained separately.
They are not distributed with this development summary. The existing GUI container
was not replaced.

The subsequent private commit-02 pilot continued unfinished work: diagnosis save,
repair and verification in fresh context, completion save, and a third-cycle stop.
Both handoffs had exact graph/receipt-only API inputs. Thirteen attempts, five of
five ordinary actions followed by reflect, nine visible tests passed twice, and
eleven independent checks passed (three passed on the defective baseline). All
24 earlier active graph hashes were unchanged; no procedure edits were made.
The staged diagnosis handoff was explicitly requested, not spontaneous. This
checks functional continuation, not comparative reasoning quality. Complete records and the inactive instance were retained separately and backed up;
they are not distributed with this development summary. No Host fix
or GUI deployment change was required by either successful pilot.
