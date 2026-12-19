"""Small valid process graphs for state and CLI tests."""


def process_graph(entry='urn:test:Start', extra=''):
    return f'''@prefix q: <urn:bootstrap:> .
q:Process q:entryPoint <{entry}> .
<{entry}> a q:Operation ; q:procedure "Carry out the fixture task." .
{extra}
'''
