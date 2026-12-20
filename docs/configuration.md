# Configuration reference

Each entity uses `<home>/runtime.toml`. Review
[runtime.example.toml](../src/bootstrap_graph/templates/runtime.example.toml) before starting a new entity: a
first `run` copies a local template when present, otherwise the bundled default,
when the entity has no configuration and then starts immediately. `init` exposes
the Operator inputs without creating state or making API calls. `run` initializes
missing state and starts model execution. Existing configuration is preserved.

`--config /path/to/settings.toml` selects another configuration file directly;
it is not copied. A missing explicit configuration is an error.

Defaults below apply when a setting is omitted. **The example is a selected
configuration, not a list of built-in defaults.** In particular, it selects two
cycles instead of one, ten calls per cycle instead of twelve, and a two-second
call interval instead of one second. It also selects a model and reasoning effort.

Installation uses the Python environment selected by the user. The Host and
worker use that interpreter, and shell commands search its directory first.
The worker receives a filtered environment without the Host’s API credential.

## Host settings

These settings appear before the `[limits]` table.

| Setting | Type | Built-in default | Purpose and accepted values |
| --- | --- | --- | --- |
| `model` | string | Required for `run` | OpenAI model identifier; must match the original model when resuming |
| `api_key_env` | string | `"OPENAI_API_KEY"` | Name of the environment variable containing the credential; put the key in the environment, not this file |
| `reasoning_effort` | string | Omitted from the API request | Reasoning effort sent to OpenAI; supported values depend on the selected model |
| `reflection_roles` | array of strings | `["user"]` | Nonempty, duplicate-free list of roles allowed for `reflect`: `user`, `assistant`, `developer`, or `system`; the tool schema exposes this list |
| `worker_user` | string | Unset | Existing non-root Linux account for separate-user execution; required without `--local` and must be unset with `--local` |
| `workspace` | string | `<home>/work/` | Shell starting directory; relative configured paths resolve from the configuration file’s directory |
| `log_dir` | string | `<home>/records/` | Parent directory for invocation records; relative configured paths resolve from the configuration file’s directory |
| `tool_timeout` | number | `60` | Positive, finite seconds allowed for a shell command before timeout handling |
| `output_limit` | integer | `32000` | Positive byte limit read from each captured shell output stream for its returned result |

`init`, `inspect`, `migrate`, and `adopt-system-graph` do not make model calls and do not require a model
or API key. Separate-user execution requires starting the Host as root; see
[deployment](deployment.md) for ownership and permissions.

The shell output limit applies separately to stdout and stderr. It limits the
returned output, not how much a command can write to temporary capture files.

Reflection prompts use ordinary model requests and the same call, rate, input,
and output limits. No API request occurs inside the tool handler. Allowing
`system` or `developer` lets model-authored text enter those roles; it can change
how instructions are interpreted. The immutable Host graph and native spending
controls remain separate from that text. Provider/model support still applies.
See [`reflect`](tools.md#reflect) for message ordering and provenance.

## `[limits]`

Place these settings under `[limits]`, as in the example configuration.

| Setting | Type | Built-in default | Purpose and accepted values |
| --- | --- | --- | --- |
| `max_cycles` | integer | `1` | Positive maximum number of cycles started per invocation, including a resumed cycle; the model may stop sooner |
| `max_calls` | integer | `20` | Positive maximum number of model requests across the invocation |
| `max_calls_per_cycle` | integer | `12` | Positive maximum number of model requests within one cycle before pausing |
| `min_call_interval` | number | `1.0` | Nonnegative, finite seconds between the starts of model requests within an invocation |
| `max_output_tokens` | integer | `4096` | Positive output-token limit supplied to the API for each model request |
| `max_input_bytes` | integer | `1000000` | Positive limit on the Host’s UTF-8 JSON size calculation for instructions, conversation, and tool definitions before a model request |
| `human_timeout` | number | `0.0` | Nonnegative, finite seconds to wait for typing to begin; `0` waits without a timer; once typing begins, the timer stops |

A call is one model request, not one tool invocation. A cycle can include multiple
model requests and tool calls. `finish_cycle` ends the current cycle and chooses
whether to request another.

The input-size limit is measured in bytes, not tokens. Output tokens and provider
billing also affect cost; these controls do not specify a dollar budget. The SDK
does not automatically retry failed requests.

Unknown settings are rejected, including unknown names inside `[limits]`. The
Host checks the numeric ranges above and rejects booleans in numeric settings.
Model-specific API options are subject to provider validation.

## Paths and command-line overrides

Command-line paths resolve from the directory where you invoke the command.
Configured `workspace` and `log_dir` paths resolve from the configuration file’s
directory. For example, `workspace = "work"` in `/tmp/settings.toml` selects
`/tmp/work`, even if the entity home is elsewhere.

| Option | Effect |
| --- | --- |
| `--home PATH` | Selects the entity home; default `.bootstrap/` |
| `--config PATH` | Selects configuration instead of `<home>/runtime.toml` |
| `--workspace PATH` | Overrides configured `workspace` |
| `--log-dir PATH` | Overrides configured `log_dir` |
| `--state-dir PATH` | Overrides the default `<home>/state/`; there is no TOML setting for this |

`--verbose` controls terminal progress for that invocation; it is not a TOML
setting. See [watching a run](usage.md#watch-a-run).

## When changes take effect

The Host reads configuration when a command starts. Editing the file during a run
does not alter that run. Edit the entity’s configuration for later invocations;
editing `runtime.example.toml` affects future local copies, not existing entity files.
Updating the installed application updates bundled defaults for future entities.

Each invocation receives fresh call and cycle allowances. This includes an
explicit `--resume`: its resumed cycle counts toward the new invocation’s
`max_cycles`, and new calls count toward its new call limits. Previously executed
tools are not repeated. The call interval also starts anew with the invocation.

Resume requires the same model and execution identity, and matching saved graph
and revision. Current configuration controls subsequent calls and tools, while the
paused cycle retains its original fixed instructions and conversation. See
[completed and paused cycles](usage.md#completed-and-paused-cycles).
