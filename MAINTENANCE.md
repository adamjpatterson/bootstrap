# Maintenance

## Environment and checks

Python 3.11+ on Linux. Use the operator's selected conda environment or a local
.venv. Install with `python -m pip install -e ".[dev]"`. Hatchling is the build backend;
Hatch is optional for development.

```bash
python -m unittest discover -s tests -v
python -m hatchling build
python -m bootstrap_graph --help
```

Tests use real RDFLib parsing and temporary files. Scripted model responses verify
runtime mechanics, not whether a live model spontaneously revises its process.
No CI is required. Inspect the wheel contents after changing package layout.

## Execution boundary

Executor launches a fixed trusted worker.py through the selected interpreter with
-I and an allowlisted environment. Normal deployment uses root plus runuser to a
fixed unprivileged account. Local mode is an explicit non-root development option
and provides no user isolation.

The runtime owns the entity home, bootstrap.md, system.ttl (or legacy instructions.md),
initial-graph.ttl, runtime.toml, records/, and
.runtime.lock. The worker owns state/ and its configured workspace. Keep the home
traversable but not writable by the worker. Install the runtime and interpreter
environment outside worker-writable directories. The runtime's import paths and working directory
must also be trusted. Launch production with `python -I -m bootstrap_graph` to exclude
the current directory and PYTHONPATH from module discovery. No Docker socket, sudo access, runtime credentials, or powerful
capabilities belong to the worker. Initial graph reads happen as the worker,
so a symlink cannot turn the runtime into a privileged file-reading tool.

State files are untrusted worker data. Validate after every read. Keep atomic graph revision updates and revision conflict checks. Enforce the
small graph-entry contract: one IRI target from urn:bootstrap:Process via
urn:bootstrap:entryPoint, declared an Operation with one nonempty procedure.
The target name and remaining process are editable. The initial graph is an example.

The rate gate runs before every API call; SDK automatic retries are disabled.
Limits apply per invocation and reset when the operator runs the command again.
An API failure may still be billable; do not automatically retry it. Keep completed,
paused, incomplete, and failed observations distinct. Pauses retain the transcript
in runtime-owned logs. Explicit --resume restores a paused cycle without rerunning
completed tools and grants the current invocation's call allowance. Check model,
execution identity, revision, and saved graph text before resuming. A relocated
home may resume matching state without rewriting historical records.
Use the checkpoint's original instructions. Start fresh after cycle completion;
do not carry the resumed transcript across that boundary. Without --resume, launching
again starts from saved graph state. Uncertain tool completion requires inspection.

## Scope

The initial implementation targets the OpenAI Responses API. Browser use can be
provided by scripts under the worker; a persistent browser tool is a future addition.
The human terminal prompt uses normal Enter-to-submit input by default. A positive
human_timeout enables the optional inactivity timer; zero disables it.
Do not describe structural or scripted tests as behavioral results.

## Initial verification

The suite exercises the same-user executor and checks privileged launch arguments
without requiring root. The OpenAI SDK request test uses an in-memory HTTP
transport. Live API runs and graph revisions were reviewed separately; the public
handoff account is in docs/handoff-example.md. A real root-to-worker deployment
still requires checking actual permissions. Do not present scripted tests as live
behavioral results.

## Entity homes and instruction experiments

--home selects one entity; its default state and record paths are state/ and
records/. Configuration and fixed instructions are entity-local. The default shell
workspace is work/; an operator may select an existing project instead. Initial
input CLI paths resolve from the invocation directory. Runtime config workspace
and log_dir paths resolve from that config's directory. Never silently initialize
new state over an older flat layout.

The host:Development instruction in src/bootstrap_graph/templates/system.ttl requests
graph development each cycle.
This is an experimental instruction, not a finish_cycle validation rule. Keep it
separate from the cycle protocol so its effects can be compared independently.
Tests of entity isolation or file movement do not establish graph-development
benefits. Copying or relocating a home must preserve symlinks and saved graph
text; do not rewrite raw logs to conceal original locations.

## Public documentation

README.md introduces the mechanism, basic commands, and entity layout. docs/usage.md
covers operation; docs/configuration.md defines settings and built-in defaults;
docs/deployment.md covers account boundaries. Keep research questions
in docs/research.md and the reviewed two-cycle example in docs/handoff-example.md.
Publish selected, reviewed accounts rather than raw private entity directories or
runtime transcripts. Keep examples consistent with the actual CLI and preserve
observations separately from interpretations. Include docs/ in source distributions.

Documentation diagrams use fixed-layout SVG so GitHub and editor previews show the
same node order. Edit docs/diagrams/render.py and run it to regenerate both SVGs;
commit source and images together. The dashed restart arrow belongs to the runtime,
not the graph's q:next relationships.

## Graph-only state and publishing

State format 2 stores graph.ttl and metadata.json. It does not read legacy bootstrap
files or old transcripts as current inputs. The migrate command requires explicit
entry and instruction choices; preserve historical revisions and raw records.
Migration writes an operator-owned pending intent before changing instructions.
Correlate the worker commit using migration_id; never infer rollback from a lost
response. Init and run must refuse unresolved migrations.
Test migrations on fixtures or copies, not the operator’s active entities.

Use a minor pre-1.0 version bump for interface changes such as graph-only state.
Run formal tests and build before implementation commits, then push reviewed work
and create an annotated milestone tag. Do not create GitHub Releases or archives.

## First-run configuration

Init and a normal run with no entity configuration copy a local
runtime.example.toml when present, otherwise the bundled default, under the
entity lock. Init stops after preparing inputs, without active state; run initializes missing
state and continues into model execution. Preserve
existing configuration; explicit --config and --resume never create a default.
Templates remain operator-controlled inputs. Test first-run setup with a scripted
model so verification does not make paid API calls.

## Terminal progress

--verbose attaches a terminal observer to Journal. Persist each event before
notifying observers; do not build a separate execution path for logging. Keep
progress bounded, avoid graph and raw response dumps, and send it to stderr.
A closed progress stream must not interrupt tool execution or change resume
semantics. Tool durations use the monotonic clock and are included in saved events.

## State location metadata

The worker supplies graph_path from the same resolved revision used to read or
save the graph. Executor supplies the workspace; Runtime adds the operator-selected
entity home and current journal directory. Keep these as result metadata, not
persistent graph content. Recompute paths after relocation and on each invocation.
Do not resolve worker-owned snapshot paths with Host privileges.

## Packaging and PyPI

Distribution and executable: bootstrap-graph. Python import: bootstrap_graph.
Version 0.1.0 was the first PyPI release. Earlier Git tags remain as
pre-publication development history; do not derive the release version from the
highest historical tag. The explicit version in pyproject.toml is authoritative.
Use `bootstrap-graph-v<VERSION>` for new release tags: `v0.2.0` already names
a pre-publication milestone and must not be moved.

src/bootstrap_graph/templates/ contains the authoritative graph.ttl,
system.ttl, runtime.example.toml, and the fixed bootstrap.md. Hatchling includes
them directly as package data; do not add root copies, force-include mappings,
or source-root fallbacks. Working-directory overrides apply to the three starting
templates, not bootstrap.md.

Keep wheel and source installs usable from an empty working directory. Verify
both in a clean environment, including CLI init and mocked run without paid calls.
The user chooses their Python environment; Hatch remains optional development
tooling and must not become a runtime dependency. Keep worker interpreter and
credential-filtering tests intact.

Build with Hatchling and check the selected wheel and source archive with Twine.
Use explicit artifact filenames for publishing. Move superseded local builds out
of dist/ before the first upload. The operator performs the PyPI upload.

## Connected Host graph

New entities store operator-owned system.ttl. host_graph.py validates its entry,
instruction set, text literals, and bridge to urn:bootstrap:Process. It prepends a
fixed bootstrap sentence and passes the graph text through the existing API
instructions parameter; editable state remains a user message. Never merge the
graphs or derive authoritative instructions from worker statements, even when they
use Host IRIs. Automated role tests check transport and file separation, not model
resistance to conflicting text.

Existing instructions.md files retain their original behavior. The explicit
adopt-system-graph command validates and atomically installs system.ttl while
preserving Markdown, editable state, and historical records. Adoption holds the
entity lock and refuses pending legacy migrations. Resume uses its checkpoint's
complete original instruction string, including the bootstrap when applicable.
The original Markdown template is retained only as tests/fixtures/instructions.md
for compatibility tests and comparison of instruction text.

## Self-prompt reflection

reflect queues a model-authored prompt, not a hidden API request. Keep its native
function call and matched output in the transcript. Complete all tool outputs
before appending role messages, preserve prompt/call order, and reject reflection
combined with finish_cycle. Reflection prompts use the normal request loop,
input measurement, rate gate, and call allowances. Pauses retain queued prompts;
fresh cycles discard them along with other transient messages.

reflection_roles is an Operator-owned nonempty allowlist, defaulting to user.
Expose the same roles in the tool schema and validate them again in the handler.
A model-authored system/developer message requires explicit opt-in and can affect
instruction interpretation; it does not grant access to runtime credentials or
change the spending controls. Log reflection_queued with prompt, role, and source
call ID. This records an observable message exchange, not internal reasoning.

The reviewed local reflection smoke test completed two fresh cycles in ten API
calls, with one model-authored user-role self-prompt per cycle followed by a graph
update. Logs and the final checkpoint retained the originating calls, matched
acknowledgements, and exact prompts. This verifies the exchange, not a causal
benefit from message-role changes. Keep raw trial records private under runs/.

The default bootstrap lives in templates/bootstrap.md. Setup creates an
Operator-owned bootstrap.md in the entity home and compiles that copy before
system.ttl. Append two newlines between them. There is no current-directory or
model-tool override for bootstrap selection. Resume uses the original complete
saved instruction string rather than rereading either input.

init exposes bootstrap.md, system.ttl, initial-graph.ttl, and runtime.toml without
active state or API calls. run initializes missing state before model execution.
There is no separate prepare command.
Keep Operator inputs private and outside worker-writable directories. External
Process graph reads must stay in the worker. Copy validated worker-returned graph
text into the Operator seed; do not read --graph paths with Host privileges.
When state is absent, the Host can read its own initial-graph.ttl and pass its
text to the worker. read_state_optional checks state under the worker identity;
never treat damaged or legacy state as missing. A missing starting copy can be
recovered from an initial revision, but do not fabricate one from developed state.
Preserve base declarations when exposing an initial graph so source-relative IRIs
retain their meaning. Seed edits must never replace existing active state.
