"""Graph-resident self-prompts and their fresh-context handoff metadata."""
from rdflib import Literal, Namespace, URIRef
from .graph_presentation import load, serialize

X = Namespace('urn:bootstrap:exchange:')
RESULT_KEYS = tuple((X[key] for key in ['prompt', 'request', 'origin', 'status', 'outcome', 'execution', 'action', 'executedCommand', 'executedPath', 'executedMessage', 'messageId', 'requestId', 'replyTo', 'answer', 'messageStatus', 'workingDirectory', 'exitCode', 'stdout', 'stderr', 'timedOut', 'stdoutTruncated', 'stderrTruncated', 'content', 'bytes', 'truncated', 'error']))


def pending_reflection(graph):
    """Pending means no subsequent model submission has yet been accepted."""
    targets = list(graph.objects(X.Round, X.pendingReflection))
    if not targets:
        return None
    if len(targets) != 1 or not isinstance(targets[0], URIRef) or targets[0] == X.Round:
        raise ValueError('Expected one reflection resource on Round')
    target = targets[0]
    prompts = list(graph.objects(target, X.prompt))
    if (len(prompts) != 1 or not isinstance(prompts[0], Literal)
            or prompts[0].language or prompts[0].datatype not in {None, URIRef('http://www.w3.org/2001/XMLSchema#string')}
            or not str(prompts[0]).strip() or '\x00' in str(prompts[0])
            or list(graph.objects(target, X.origin)) != [X.Model]
            or list(graph.objects(target, X.status)) != [Literal('pending')]):
        raise ValueError('Invalid pending self-prompt metadata')
    tickets = list(graph.objects(target, X.execution))
    if len(tickets) != 1 or not isinstance(tickets[0], Literal) or not str(tickets[0]):
        raise ValueError('Pending self-prompt requires a submission identity')
    return {'resource': str(target), 'execution': str(tickets[0]),
            'authored_by': 'model', 'status': 'pending'}


def prepare_handoff(state, text, reflection, ticket, stable):
    """Consume the prior focus and install a new one in the proposal's one commit.

    A consumed prompt was presented to an accepted response, not proven answered.
    Model pruning remains permitted; do not recreate removed history resources.
    """
    previous = load(state['graph'], state.get('base_iri'))
    pending = pending_reflection(previous)
    graph = load(text, state.get('base_iri'))
    pointers = list(graph.objects(X.Round, X.pendingReflection))
    if pointers and (pending is None or pointers != [URIRef(pending['resource'])]):
        raise ValueError('Select reflect to establish a pending self-prompt; do not invent pendingReflection')
    if pending:
        target = URIRef(pending['resource'])
        if (graph.value(target, X.prompt) == previous.value(target, X.prompt)
                and graph.value(target, X.origin) == X.Model):
            graph.set((target, X.status, Literal('presented')))
        graph.remove((X.Round, X.pendingReflection, None))
    if reflection:
        target = URIRef(reflection['destination'])
        for key in RESULT_KEYS:
            graph.remove((target, key, None))
        graph.set((target, X.prompt, Literal(reflection['prompt'])))
        graph.set((target, X.origin, X.Model))
        graph.set((target, X.status, Literal('pending')))
        graph.set((target, X.execution, Literal(ticket)))
        graph.remove((X.Round, X.result, None))
        graph.set((X.Round, X.directive, X['continue']))
        graph.set((X.Round, X.pendingReflection, target))
    if pending or reflection:
        text = serialize(graph, stable, state.get('base_iri'))
    return text, pending
