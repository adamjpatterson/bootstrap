# Agent workspace

Project-owned agent instructions, plans, and development notes live here.
These materials are agent-authored unless a document identifies another author or
reviewer. Recorded checks describe their stated scope; authorship does not imply
independent human review.

- [Maintenance instructions](MAINTENANCE.md): standing development guidance.
- [Development notes](dev/README.md): plans, interface terminology, and dated checks.
- [Research notes](research/README.md): selected observations, methods, and limits.
- [Agent-first skill](https://github.com/adamjpatterson/agent-first/blob/main/SKILL.md):
  the maintained workflow for application architecture and programmatic interfaces.

The root [AGENTS.md](../AGENTS.md) remains the entry point for coding agents.
Application documentation remains in [docs/](../docs/). Research notes are selected and reviewed before inclusion; private instance
records, transcripts, and credentials remain outside this tracked workspace.

## Local skill source

On the maintainer's machine, `skills/agent-first` links to the sibling agent-first
checkout. It follows edits in that checkout without duplicating the skill; it does
not fetch remote changes. Other clones can use the upstream link or install the
skill in their agent's supported location. Installed skills and the local skill
installer's lock file are not committed with these notes.
