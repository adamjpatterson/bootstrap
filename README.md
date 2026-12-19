# Bootstrap Graph

Represent process and state as a mutable graph in an LLM’s context window.

## Table of contents

- [Introduction](#introduction)
- [How it works](#how-it-works)
- [Try it](#try-it)
- [Where everything lives](#where-everything-lives)
- [Read more](#read-more)
- [Explore the graph](#explore-the-graph)
- [Security](#security)
- [Related work](#related-work)
- [License](#license)

## Introduction

Bootstrap Graph represents both **instructions** and **data** as a connected graph structure in the context window. The graph is represented as [RDF](https://www.w3.org/RDF/) serialized in [Turtle](https://www.w3.org/TR/turtle) format. The application provides the LLM with tools that it can use to mutate this structure. The LLM may mutate both the _process_ (instructions) and the state (data) stored in the graph on each cycle.

### Application Components

- **Graph:** A mutable [RDF](https://www.w3.org/RDF/) graph in [Turtle format](https://www.w3.org/TR/turtle/) containing instructions and state.
- **LLM:** Interprets the graph’s instructions and calls tools.
- **Host:** Supplies context, executes tool calls, manages cycles, and enforces limits.

### Concepts

**[Operator](https://en.wikipedia.org/wiki/Human)**: _usually_ the human running the application.

**[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/runtime.py)**: the executor that loads the graph into the model's context window and processes the tool calls.

**[Host graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/system.ttl)**: operating instructions defined by the **Operator**.

**[Bootstrap instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/bootstrap.md)**: the initial prompt directing the model to enter the **Host graph** at `host:Bootstrap`.

**[Host instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/host-graph.md)**: **Operator-controlled** instructions supplied through the API’s `instructions` field, comprising the **Bootstrap instructions** and the **Host graph**.

**[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/graph.ttl)**: an LLM-editable graph containing its procedures, knowledge, goals, and retained state.

**[Entity](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/usage.md#create-another-entity)**: one **Process graph**, its saved revisions, **Host instructions**, and associated files and execution records. Each entity has its own directory.

**[Cycle](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/usage.md#host-execution-cycle)**: starts when the **Host** supplies fresh context containing the **Host instructions**, tool definitions and **Process graph**. It ends when the model calls `finish_cycle` and can include several API requests and tool calls.

## How it works

The Graph contains nodes that define operations and nodes that store state. The initial set-up instructs the LLM to enter the graph at `q:Bootstrap`, where it follows the graph’s procedures and relationships. The initial graph sends each action result through `q:Reflect`, where the LLM chooses another action or preservation of findings and process revisions.

Changes to the graph allow the LLM to shape its next cycle. The Host starts each new cycle with fresh context containing the saved [graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/graph.ttl), alongside fixed system [instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/system.ttl) and tool [definitions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/tools.md). The preceding conversation and tool results are omitted.

### The initial graph workflow (Process instructions)

<img src="https://raw.githubusercontent.com/adamjpatterson/bootstrap-graph/main/docs/diagrams/workflow-reflect-split-720x840.svg" alt="Initial graph workflow" align="right" width="360" height="420">

The diagram shows the initial editable workflow before the LLM modifies it.

At the beginning of each cycle, the Host supplies the [system instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/system.ttl), tool definitions, and saved [graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/graph.ttl). A short [bootstrap instruction](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/bootstrap.md) instructs the LLM to enter the Host-owned graph at `host:Bootstrap`. That graph connects to the LLM-editable graph through `q:Process q:entryPoint`. Initially the editable entry is `q:Bootstrap`; the model can change that target along with its procedures.

`q:Orient` chooses work using the state in `q:Continuation` and `q:Purpose`.
`q:Act` calls a tool, then `q:Reflect` calls `reflect` with a self-authored prompt.
The Host inserts that prompt under an allowed message role, retaining the
originating call and its acknowledgement. The next response chooses another
`q:Act` or proceeds to `q:Preserve`. Preservation saves consequential information,
checks that the update succeeded, and chooses further action or finishing. Several action–reflection
passes can occur within one cycle. The graph procedures remain editable;
the Host does not enforce their execution path.

When ready, it proceeds to `q:Finish` and calls `finish_cycle`. The dashed arrow
shows the Host starting another cycle when continuation is requested and limits
permit; it is not a relationship in the graph.

**NB** The workflow is a sequence of instructions represented in the graph; these instructions are not enforced by the Host. The model's actions will depend on its interpretation of each operation.

### What the model can change

| Part                                                                                                                                                      | Who controls it? | Purpose                                                         |
| --------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------- | --------------------------------------------------------------- |
| [Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/graph.ttl)                                      | Model            | Procedures, relationships, retained knowledge, and pending work |
| [Host instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/host-graph.md) and [tools](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/tools.md) | Operator         | Explain the execution framework and available actions           |
| [Configuration](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/runtime.example.toml)                           | Operator         | Model selection, execution identity, and call limits            |

### Host instructions

The fixed instructions ask the model to develop its graph each cycle. It chooses
what to add, revise, connect, consolidate, or remove, including changes to its own
procedures. The Host does not require a particular edit or execution path.

Only the saved graph is automatically carried into the next cycle,
alongside the fixed system instructions and tools. Work files and logs remain on disk,
but their contents are not automatically included in the next context.

## Try it

Requires Linux, Bash, Python 3.11+, and an OpenAI API key. Install into your
chosen Python environment, such as conda or venv:

```bash
python -m pip install bootstrap-graph
```

Run commands with that environment active.

Review the [default configuration](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/runtime.example.toml); the
[configuration reference](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/configuration.md) explains every setting. Set
`OPENAI_API_KEY` in your terminal environment, then start from your chosen working
directory:

```bash
bootstrap-graph run --local
```

The Host creates `.bootstrap/` with configuration, instructions, and graph state,
then starts the model. Defaults are bundled in `bootstrap_graph/templates/`; local
`runtime.example.toml`, `system.ttl`, and `graph.ttl` files take precedence.
Later runs use the entity’s existing configuration and state.

To review and edit the Operator inputs before creating active state or making
API calls:

```bash
bootstrap-graph prepare --local
```

Edit `.bootstrap/bootstrap.md`, `.bootstrap/system.ttl`,
`.bootstrap/initial-graph.ttl`, and `.bootstrap/runtime.toml`, then run
`bootstrap-graph run --local`. The packaged templates are defaults; these copies
are the Operator's working inputs. `init` additionally creates active state without
calling the API. The module form `python -m bootstrap_graph` is also available.

If the model asks a question, type your answer and press Enter. It may choose to
continue into another cycle or stop. The terminal prints a records directory and
final status so you can inspect what happened. Add `--verbose` to watch cycle, API,
and tool activity in the terminal.

`--local` executes tools as your current Linux user. Use it for controlled tests;
[separate-user deployment](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/deployment.md) keeps worker tools apart from
Host credentials and call controls.

## Where everything lives

The default entity home is `.bootstrap/`. Choose another with `--home`.

```text
.bootstrap/
├── bootstrap.md             Operator-editable bootstrap instructions
├── system.ttl               Operator-editable Host graph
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

The application bundles **starting templates**, then preserves the Operator's
entity-local copies. Editing a bundled template does not overwrite an existing
input. Editing `initial-graph.ttl` does not replace active state; the
current Process graph is `state/current/graph.ttl`. Host instruction edits apply
when starting a new invocation; paused runs retain their original instructions.

For an older entity that stores a separate editable bootstrap command, follow
the explicit [migration procedure](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/usage.md#migrate-an-existing-entity) before running it.

For an existing entity, read `state/current/graph.ttl` to see its current process
and knowledge. The model normally saves changes through `update_state`, which
preserves prior revisions and activates each saved graph atomically.

## Read more

- [Using Bootstrap Graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/usage.md): configuration, multiple entities, tools,
  inspecting runs, and resuming a paused cycle.
- [Host instruction graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/host-graph.md): connected graphs, instruction priority, and explicit adoption.
- [Configuration reference](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/configuration.md): settings, defaults, and limits.
- [Two-cycle example](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/handoff-example.md): what the model created and how a
  fresh cycle used it.
- [Research questions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/research.md): what continued graph revision might enable.
- [Separate-user deployment](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/deployment.md): Host and worker ownership.
- [Development](https://github.com/adamjpatterson/bootstrap-graph/blob/main/MAINTENANCE.md): environment, tests, builds, and implementation guidance.

## Explore the graph

Use [Turtle Explorer](https://github.com/adamjpatterson/ttl-explorer) to visualize
and explore an entity’s `state/current/graph.ttl` file. See its README for
installation and usage.

## Security

Bootstrap Graph is an experimental application that allows a model to execute
arbitrary shell commands under the configured worker account. These commands are
not sanitized or restricted to an allowlist.

It is advisable to run it in a container without privileged host access or an isolated virtual machine, exposing only the files and network access needed for the experiment.

The `--local` argument runs both the Host and worker with your account's permissions. You may alternatively run the worker as a separate user. See [Separate-user deployment](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/deployment.md) for guidance.

## Related work

Bootstrap Graph was inspired in part by Google Research’s [SKILL.state: Scalable Long-Horizon Agent Skills](https://research.google/pubs/skillstate-scalable-long-horizon-agent-skills/).

## License

[MIT](https://github.com/adamjpatterson/bootstrap-graph/blob/main/LICENSE).
