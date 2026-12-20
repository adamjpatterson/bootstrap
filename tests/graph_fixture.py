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
