"""Ordered subject blocks over RDFLib semantics; no separate ordering sidecar."""
from rdflib import Graph, BNode, URIRef
from .graph_frame import EDIT_FIELDS

class OrderedGraph(Graph):

    def __init__(self):
        super().__init__(bind_namespaces='none')
        self.order = []
        self.seen = set()

    def add(self, triple):
        if triple not in self.seen:
            self.order.append(triple)
            self.seen.add(triple)
        return super().add(triple)

    def addN(self, quads):
        for s, p, o, context in quads:
            if context is self or getattr(context, 'identifier', None) == self.identifier:
                self.add((s, p, o))
        return self

def load(text, base=None):
    graph = OrderedGraph().parse(data=text, format='turtle', publicID=base or 'https://bootstrap.invalid/')
    if not graph:
        raise ValueError('The graph must contain at least one triple')
    return graph

def render(graph, *, escape_controls=False):
    triples = [t for t in graph.order if t in graph]
    grouped = {}
    for subject, predicate, value in triples:
        grouped.setdefault(subject, []).append((predicate, value))
    subjects = [s for s in dict.fromkeys(s for s,p,o in graph.order) if s in grouped]
    blanks = {}

    def term(value):
        if isinstance(value, BNode):
            if value not in blanks:
                blanks[value] = f'b{len(blanks) + 1}'
            return '_:' + blanks[value]
        text = value.n3(namespace_manager=graph.namespace_manager)
        return text.replace('\x00', r'\u0000').replace('\r', r'\r') if escape_controls else text
    blocks = []
    for subject in subjects:
        pairs = grouped[subject]
        head = term(subject)
        fields = ['    ' + term(p) + ' ' + term(o) for p, o in pairs]
        blocks.append(head + '\n' + ' ;\n'.join(fields) + ' .\n')
    prefixes = ''.join((f'@prefix {prefix}: <{uri}> .\n' for prefix, uri in graph.namespaces()))
    return prefixes + '\n' + '\n'.join(blocks)

def serialize(graph, stable, base=None):
    return render(graph) if stable else graph.serialize(format='turtle', base=base)

def load_edit(text, graph, base=None):
    """Parse a selective edit with snapshot-local prefixes, never ambient defaults.

    Turtle's later declarations take precedence within this edit. Independent
    remove/add sections each inherit the original snapshot, not each other.
    """
    declarations = ''.join((f'@prefix {prefix}: {URIRef(uri).n3()} .\n' for prefix, uri in graph.namespaces()))
    try:
        return load(declarations + text, base)
    except (ValueError, SyntaxError) as error:
        raise ValueError('Invalid Turtle edit. Use prefixes declared in the supplied graph or declare them in this edit. ' + str(error)) from error

def apply_edits(state, edits, stable=False):
    if set(edits) != set(EDIT_FIELDS) or any((v is not None and (not isinstance(v, str)) for v in edits.values())):
        raise ValueError('Expected four nullable Turtle edit fields')
    replacement, values, add, remove = (edits[k] for k in EDIT_FIELDS)
    if sum((replacement is not None, values is not None, add is not None or remove is not None)) != 1:
        raise ValueError('Choose replacement, set or add/remove')
    base = state.get('base_iri')
    if replacement is not None:
        graph = load(replacement, base)
        return serialize(graph, stable, base)
    graph = load(state['graph'], base)
    snippets = [values] if values is not None else [remove, add]
    patches = [load_edit(s, graph, base) if s and s.strip() else OrderedGraph() for s in snippets]
    for patch in patches:
        for prefix, uri in patch.namespaces():
            existing = dict(graph.namespaces()).get(prefix)
            if existing is None or existing == uri:
                graph.bind(prefix, uri, replace=False)
    if any((isinstance(v, BNode) for patch in patches for triple in patch for v in triple)):
        raise ValueError('Blank-node edits require complete replacement')
    if stable and any((isinstance(v, BNode) for triple in graph for v in triple)):
        raise ValueError('Stable mode requires complete replacement when anonymous nodes are present')
    if values is not None:
        patch = patches[0]
        if not patch:
            raise ValueError('Empty set')
        for subject, predicate in {(s, p) for s, p, o in patch}:
            graph.remove((subject, predicate, None))
        for triple in patch.order:
            if triple in patch:
                graph.add(triple)
    else:
        removed, added = patches
        if not removed and (not added):
            raise ValueError('Empty patch')
        if any((t not in graph for t in removed)):
            raise ValueError('A removal triple is absent; no changes saved')
        for triple in removed:
            graph.remove(triple)
        for triple in added.order:
            if triple in added:
                graph.add(triple)
    return serialize(graph, stable, base)
