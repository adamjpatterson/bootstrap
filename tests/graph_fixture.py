"""Small valid process graphs for state and CLI tests."""


def process_graph(entry='urn:test:Start', extra=''):
    return f'''@prefix q: <urn:bootstrap:> .
q:Process q:entryPoint <{entry}> .
<{entry}> a q:Operation ; q:procedure "Carry out the fixture task." .
{extra}
'''


def initialize_instance(home, workspace=None, state_dir=None):
    """Create active state explicitly for tests whose subject is already running."""
    from pathlib import Path
    from bootstrap_graph.cli import initialize_state
    from bootstrap_graph.executor import Executor

    home = Path(home)
    executor = Executor(workspace or home/'work', state_dir or home/'state', local=True)
    executor.call('prepare_workspace')
    return initialize_state(home, executor)


def configure_graph_exchange(home):
    """Select the compatibility protocol explicitly for its existing test fixtures."""
    from pathlib import Path
    from bootstrap_graph.defaults import runtime_text
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    (home/'runtime.toml').write_text(runtime_text().replace('execution_protocol = "turtle_transcript"', 'execution_protocol = "graph"'))
    (home/'runtime.toml').chmod(0o600)
