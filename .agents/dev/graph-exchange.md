# Graph exchange integration

> Scope: Historical 0.8.0 integration and release record. Per-action graph exchange is now an explicit compatibility profile; native execution is retired.

The 0.7.0 baseline remains available through Git and the local rollback container image. The integration was developed on feature/graph-exchange and merged into main after Operator review.

New instances use framed Turtle edits plus a literal body, one optional external action per accepted submission, and a fresh result-bearing graph. Existing configurations without execution_protocol remain native. The Process vocabulary is open; Host request fields and transaction recovery are fixed.

Verification covers exact framing, stable named-subject presentation, prefix inheritance, graph entry, revision binding, self-contained outcomes, input delivery and pruning, messaging references, API retries, conservative action recovery, and protocol-specific checkpoints. The Docker diagnostic uses a scripted provider with a real separate worker account, then checks human answers, messages, call-limit Resume, Pause during a question, server restart, and no action replay. These checks establish mechanics, not improved reasoning or autonomous development.

The release review covered the Python/JavaScript suites, package builds and installation, native and graph Docker diagnostics, browser inspection, protected volume backup, and a bounded live check through the VPN. The Operator reviewed the container GUI and documentation before approving release preparation.

## Review verification

- 413 Python tests and 41 JavaScript tests passed.
- Wheel and source distributions built, passed Twine checks, and initialized from an independent installed environment outside the checkout.
- Scripted Docker checks passed for both native and graph execution, separate-worker permissions, human request/reply/send, call-limit Resume, Pause during a question, and server restart without repeated actions.
- Chrome displayed the updated graph and correlated human messages without page errors.
- Live VPN-container instance `graph-exchange-live-check` completed in four calls and four cycles: request_message, shell, send_message, then stop. Every request contained only the current graph and receipt, with no native tool schemas. No proposal rejection, exchange error, or API error occurred. The saved graph contains the actual successful shell result and retained marker.
- The pre-upgrade instance snapshot was restore-verified; temporary research tooling was archived separately. The local rollback image is bootstrap-graph:rollback-0.7.0. The GUI review image is bootstrap-graph:graph-exchange-review (0.8.0rc1).

The live check verifies this workflow only. Existing instances retain their own inputs and native mode when execution_protocol is absent. Review uses a new graph-mode instance; no existing research graph was converted. No PyPI upload or release tag was made during the initial review.

## Documentation review

The first Operator-facing pass explains the default graph-mode cycle, editable
process, graph-retained assessments, and user-role graph placement. It corrects
previous native-only statements about human input, action results, event sequences,
and recovery. Native function tools and recursive self-prompting remain explicitly
scoped to native mode in the reference. The process diagram reflects the initial
graph’s branches and the Host boundary. The Operator reviewed the README and approved merging into main. No runtime
behavior changed during this documentation pass.

## Release preparation: 0.8.0

The final version is set through Hatch. Behavior is unchanged from the integration
that passed 413 Python and 41 JavaScript tests, the scripted Docker diagnostics,
and the four-cycle live check. Release checks validate package metadata, the wheel
and source distribution, and installed initialization and a mocked graph-mode run
outside the checkout. The Operator performs PyPI publication from the explicit
0.8.0 artifacts. No automatic upload is part of release preparation.
