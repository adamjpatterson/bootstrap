# Bootstrap Graph

An autonomous agentic architecture that represents both **process** and **state** as a mutable graph in the LLM’s context window.

## Table of contents

- [Introduction](#introduction)
- [How it works](#how-it-works)
- [Try it](#try-it)
- [Where everything lives](#where-everything-lives)
- [Read more](#read-more)
- [Explore the graph](#explore-the-graph)
- [Security](#security)
- [Related work](#related-work)
- [Development](#development)
- [License](#license)

This document is human-curated and written for human readers. Other documents in this repository may be processed more effectively using an agent. Agent-centric development instructions are maintained separately in [MAINTENANCE.md](MAINTENANCE.md).

## Introduction

Bootstrap Graph represents both **instructions** and **data** as a connected graph structure in the context window. The graph is represented as [RDF](https://www.w3.org/RDF/) serialized in [Turtle](https://www.w3.org/TR/turtle) format. The application provides the LLM with tools that it can use to mutate this structure. The LLM may mutate both the _process_ (instructions) and the state (data) stored in the graph on each cycle.

### Application Components

- **Graph:** A mutable [RDF](https://www.w3.org/RDF/) graph in [Turtle format](https://www.w3.org/TR/turtle/) containing instructions and state.
- **LLM:** The model that interprets the graph’s instructions and calls tools.
- **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host):** Supplies context, executes tool calls, manages cycles, and enforces limits.

### Concepts

<a id="concept-operator"></a>

**[Operator](https://en.wikipedia.org/wiki/Deus_ex_machina)**: _usually_ the [human](https://en.wikipedia.org/wiki/Human) running the application.

<a id="concept-host"></a>

**[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/runtime.py)**: the executor that loads the graph into the model's context window and processes the tool calls.

<a id="concept-system-graph"></a>

**[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/system.ttl)**: operating instructions defined by the **Operator**, represented as a graph and supplied as part of the model’s **[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-instructions)**.

<a id="concept-bootstrap-instructions"></a>

**[Bootstrap instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/bootstrap.md)**: the initial prompt directing the model to enter the **System graph** at `host:Bootstrap`.

<a id="concept-system-instructions"></a>

**[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#system-and-process-instructions)**: **Operator-controlled** instructions supplied through the API’s `instructions` field, comprising the **Bootstrap instructions** and the **System graph**.

<a id="concept-process-graph"></a>

**[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/graph.ttl)**: a model-editable graph containing its procedures, knowledge, goals, and retained state.

<a id="concept-process-instructions"></a>

**[Process instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#process-instructions)**: model-editable procedures encoded in the **Process graph** that guide its workflow.

**[Instance](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#instance-files)**: one **Process graph**, its saved revisions, **System instructions**, and associated files and execution records. Each instance has its own directory.

**[Cycle](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#host-execution-cycle)**: starts when the **Host** supplies fresh context containing the **System instructions**, tool definitions and **Process graph**. It ends when the model calls `finish_cycle` and can include several API requests and tool calls.

## How it works

The graph contains nodes that define operations and nodes that store state. Guided by the **[Bootstrap instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-bootstrap-instructions)**, the model enters the **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-graph)** at `host:Bootstrap`, which leads to the **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)’s** entry point, initially `q:Orient`.

The **Process graph** is mutable. Changes to the graph allow the model to shape its next cycle. The **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** starts each new cycle with fresh context containing the saved **Process graph**, alongside fixed **[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#system-and-process-instructions)** and tool [definitions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#tools). The preceding conversation and tool results are omitted from subsequent cycles.

### Process instructions

<img src="https://raw.githubusercontent.com/adamjpatterson/bootstrap-graph/main/docs/diagrams/workflow-white-framed-760x880.svg" alt="Initial graph workflow" align="right" width="380" height="440">

The model’s **[Process instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-instructions)** are encoded in the editable **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/graph.ttl)** and guide the model’s workflow. The diagram shows the system bootstrap leading into the _initial_ editable workflow. The optional `init --purpose` argument sets the initial goal on the `q:Purpose` node in the **Process graph**. The model may revise its goal.

At the beginning of each cycle, the **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** supplies the **[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#system-and-process-instructions)**, tool definitions, and saved **Process graph**. The **[Bootstrap instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/bootstrap.md)** direct the model to enter the **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-graph)** at `host:Bootstrap`. That **System graph** connects to the model-editable **Process graph** through `q:Process q:entryPoint`. Initially the editable entry is `q:Orient`; the model can change that target along with its procedures.

`q:Orient` chooses work using the state in `q:Continuation` and `q:Purpose`.
`q:Act` calls a chosen [tool](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#tools). The model then enters `q:Reflect` and calls the `reflect` tool with a self-authored prompt to reassess the result and steer its next action.
The **Host** sends the prompt to the model under an allowed message role, keeping the
original `reflect` call and the tool’s acknowledgement in context. This lets the
model recognize the prompt as its own. The next response chooses another
`q:Act` or proceeds to `q:Preserve`. `q:Preserve` saves consequential information,
checks that the update succeeded, and chooses further action (return to `q:Act`) or finishing (proceed to `q:Finish`). Several action–reflection
passes can occur within one cycle. The graph procedures remain editable;
the **Host** does not enforce their execution path.

When ready, it proceeds to `q:Finish` and calls `finish_cycle`. The dashed arrow
shows the **Host** starting another cycle when continuation is requested and limits
permit; it is not a relationship in the graph.

**NB** The workflow is a sequence of instructions represented in the graph; these instructions are not enforced by the **Host**. The model's actions will depend on its interpretation of each operation.

### What the model can change

| Part                                                                                                                                 | Who controls it? | Purpose                                                                        |
| ------------------------------------------------------------------------------------------------------------------------------------ | ---------------- | ------------------------------------------------------------------------------ |
| **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/graph.ttl)**             | Model            | Procedures, relationships, retained knowledge, and pending work                |
| **[Bootstrap instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/bootstrap.md)** | **Operator**     | Direct the model to enter the **System graph** at `host:Bootstrap`             |
| **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/system.ttl)**             | **Operator**     | Define operating conditions and connect to the **Process graph**’s entry point |
| [Tool definitions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#tools)                              | **Operator**     | Specify available actions and their arguments                                  |
| [Configuration](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/runtime.example.toml)      | **Operator**     | Model selection, execution identity, and call limits                           |

**These controls depend on deployment security**. The **Host**’s files, configuration,
and credentials must be protected from changes made through the model’s tools.
Local mode (i.e., the `--local` argument) does not provide that isolation.

### System instructions

<img src="https://raw.githubusercontent.com/adamjpatterson/bootstrap-graph/main/docs/diagrams/system-instructions-white-framed-560x510.svg" alt="Bootstrap instructions and System graph lead to the editable Process graph’s entry point" align="right" width="280" height="255">

The **[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-instructions)** comprise the **[Bootstrap instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/bootstrap.md)** and the **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)**-controlled **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/system.ttl)**. They explain how to enter the **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)**, use tools, preserve information, and complete cycles. **They also instruct the model to develop its graph in each cycle.** It chooses
what to add, revise, connect, consolidate, or remove, including changes to its own
procedures. This means that the **System instructions** allow the model to revise its workflow autonomously; the **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** does not choose or enforce the workflow.

<br clear="right">

## Try it

Read the [Security](#security) section and understand the risks of running the application prior to proceeding.

### Requirements

- Linux
- Python 3.11+
- an API key for OpenAI or a service with a compatible Responses API

### Install Bootstrap Graph

You can install Bootstrap Graph into your preferred Python environment, such as conda or venv:

```bash
python -m pip install bootstrap-graph
```

The following examples assume you have activated that environment and opened
a terminal in your chosen working directory.

### Open the control panel

You can initialize and run instances from a local web interface:

```bash
bootstrap-graph --serve --open
```

The command starts the server, opens your browser, and prints its address.
Select a folder in the sidebar tree, then choose **Open instance** to open it
or **New instance** to create an instance beneath it. You can change the tree’s
starting folder with **Choose root**. Review Configuration, then initialize a new
instance before starting it. You can reopen recent instances from the sidebar. The panel displays the graph, model messages, human questions,
and execution events. Set your API key in the environment before launching the panel.

You can send information while the model is working. The panel queues it for the
next API request; the model chooses what to retain in its graph. The **Pause**
button lets the current request and tool calls finish before saving a paused
conversation. You can then resume it or start a fresh cycle from the saved graph.

The [control panel reference](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#control-panel)
explains instance selection, message delivery, and shutdown. If you prefer the
terminal, you can use the commands below.

### Initialize an instance

```bash
bootstrap-graph init --local --home .bootstrap \
  --purpose "Investigate how graph revisions support continued inquiry."
```

See the [Command-line arguments reference](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#command-line-arguments) for a definition of each argument.

`init` creates the following **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)** inputs in `.bootstrap/`:

- `bootstrap.md` - Concise instructions for entering the **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-graph)**.
- `system.ttl` - **System graph** containing the **Operator**-controlled instructions.
- `initial-graph.ttl` - Starting **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)** used to initialize the instance’s active state.
- `runtime.toml` - **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** configuration, including the model, worker account, and call limits.

`init` will not overwrite existing instance files and does not modify an existing **Process graph** or make API calls. No API key is needed for this step.

Before running the instance, you should review these files and adjust them for
your task. You can select the model and call limits in `runtime.toml`. The
[configuration reference](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#configuration)
explains the settings.

The optional `--purpose` argument sets the starting inquiry during `init`. The [initial purpose](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#initial-purpose)
section provides examples.

### Run the instance

For the default OpenAI endpoint, you can set `OPENAI_API_KEY` in your terminal
environment and start the instance with:

```bash
bootstrap-graph run --local --home .bootstrap
```

You can select another Responses API service with `base_url` and `api_key_env` in
`runtime.toml`. The [API endpoint reference](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#api-endpoint)
includes an OpenRouter configuration example and explains compatibility requirements.

After you have used `init` and reviewed the generated files, `run` loads the
**[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-instructions)** and settings from the instance directory and begins making
model requests. On the first run, it creates the working **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)** from
`initial-graph.ttl` in `.bootstrap/state/current/graph.ttl`. Later normal runs start a new cycle from the saved **Process graph**; hence, editing
`initial-graph.ttl` won’t change it. Changes to
**[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-instructions)**
take effect on the next fresh run (resuming a paused run uses its original
instructions).

The terminal prints the path to that run’s records directory when it starts and a
final status when it ends, so you can inspect what happened.

The `--local` argument executes tools as your current Linux user and is intended
for controlled tests;
[separate-user deployment](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/deployment.md)
keeps worker tools apart from **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** credentials and call controls.

#### Optional human interaction

If the model asks a question in the terminal, type your answer and press Enter. It may choose to
continue into another cycle or stop.

#### See what is happening

You can add the `--verbose` argument to see live cycle, API, and tool activity as it
happens. If you want to send that activity to a log viewer or another application,
you can also add `--json`:

```bash
bootstrap-graph run --local --home .bootstrap --verbose --json
```

With both arguments, each line on stdout is a JSON event, followed by a final
`result` event. Human questions and diagnostics go to stderr, keeping the JSON
stream separate. Using `--json` without `--verbose` prints only the final JSON
result, with no live events or separate model text.

You can open `.bootstrap/state/current/graph.ttl` to read the instance’s current
**Process graph**, including its instructions and retained knowledge. When the
model saves a change with `update_state`, the application saves a new revision
and switches to it only after the save succeeds.

Saved graph revisions are stored in `.bootstrap/state/revisions/`. Execution
records, including logs and checkpoints, are stored in `.bootstrap/records/`.
Their directory names include a UTC date and time plus a unique suffix, so you
can tell them apart and find them chronologically.

By default, the application keeps all graph revisions and execution records.
You can limit how many it keeps with `max_revisions` and `max_records` in
`runtime.toml`. The [retention settings](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#revision-retention)
explain how each limit works.

### Resume the instance

A run can pause before its current cycle is complete, for example when it reaches
an API-call limit or cannot recover from an API error. Temporary API failures are
retried automatically, with up to two additional attempts by default. You can adjust
this behavior in the [API retry settings](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#api-retries).
Each attempt counts toward your call limits. If the final status is `paused`,
you can use `--resume` to continue that unfinished cycle with its saved
conversation and tool results, rather than starting again from the graph alone.

The terminal prints a records directory for each run. You can supply the paused
run’s directory as the `--resume` argument:

```bash
bootstrap-graph run --local --home .bootstrap \
  --resume ".bootstrap/records/<invocation>"
```

You need to replace `.bootstrap/records/<invocation>` with the records path printed
for the paused run. Resume restores that cycle’s original
**[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-instructions)**
and does not repeat completed tool calls. The
**[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)**
checks that the pause supports resuming and that the saved graph has not changed.
Each invocation has a new call allowance; if an input-size limit (i.e., the `max_input_bytes` under `[limits]` in `runtime.toml`) caused the pause,
you may need to adjust that limit before resuming.

You do not need `--resume` after a normally completed cycle. A regular `run`
starts fresh context from the current
**[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)**.
The [pause and resume reference](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#completed-and-paused-cycles)
explains which pauses can be resumed and when inspection is needed first.

## Where everything lives

The default instance home is `.bootstrap/`. You can choose a different directory
with the `--home` argument.

`init` creates the four input files. The remaining directories are created when
the instance runs. State, workspace, and record locations can be overridden.

```text
.bootstrap/
├── bootstrap.md             Operator-editable Bootstrap instructions
├── system.ttl               Operator-editable System graph
├── initial-graph.ttl        Starting Process graph; used only to create state
├── runtime.toml             Your model and execution settings
├── state/
│   ├── current/             Link to the active revision
│   │   ├── graph.ttl        Current graph
│   │   └── metadata.json    Revision ID, parent, and reason
│   └── revisions/           Saved graph revisions
├── work/                    Default shell workspace
└── records/                 Logs and checkpoints for each invocation
```

## Read more

- [Operator reference](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md): commands, arguments, configuration, tools, and execution behavior.
- [Research questions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/research.md): what continued graph revision might enable.
- [Separate-user deployment](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/deployment.md): installation, ownership, configuration, and permission checks.

## Explore the graph

You can use [Turtle Explorer](https://github.com/adamjpatterson/ttl-explorer) to
visualize and explore an instance’s `state/current/graph.ttl` file. Its README
explains installation and usage.

## Security

Bootstrap Graph is an experimental agentic architecture that allows a model to execute
arbitrary shell commands under the configured worker account. These commands are
not sanitized or restricted to an allowlist.

It is advisable to run it in a container without privileged host access or an isolated virtual machine, exposing only the files and network access needed for the task.

The `--local` argument runs both the **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** and worker with your account's permissions. You may alternatively run the worker as a separate user. See [Separate-user deployment](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/deployment.md) for guidance.

## Related work

Bootstrap Graph was inspired in part by Google Research’s [SKILL.state: Scalable Long-Horizon Agent Skills](https://research.google/pubs/skillstate-scalable-long-horizon-agent-skills/).

## Development

This is an agent-managed project. Development instructions in
[MAINTENANCE.md](https://github.com/adamjpatterson/bootstrap-graph/blob/main/MAINTENANCE.md) are to be read by agents and are not intended for human consumption.

## License

[MIT](https://github.com/adamjpatterson/bootstrap-graph/blob/main/LICENSE).
