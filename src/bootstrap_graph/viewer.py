"""Embedded Turtle Explorer renderer (MIT; see web_assets/TTL-EXPLORER-LICENSE.txt)."""
import hashlib
import json
import math
from collections import Counter
from importlib.resources import files
from rdflib import Graph, Literal, RDF, RDFS

PALETTE = ('#2563eb', '#b56916', '#7c3aed', '#b91c1c', '#0f766e', '#475569')

def graph_data(graph, title):
    terms = sorted({term for s, _, o in graph for term in (s, o)}, key=lambda t: t.n3())
    ids = {term: index for index, term in enumerate(terms)}
    nodes = []
    for term in terms:
        types = sorted(graph.objects(term, RDF.type), key=str)
        literal = isinstance(term, Literal)
        kind = 'Literal' if literal else graph.namespace_manager.normalizeUri(types[0]) if types else 'Resource'
        group = str(types[0]) if types and not literal else kind
        color = '#a3a3a3' if literal else PALETTE[int.from_bytes(hashlib.sha256(group.encode()).digest()[:4], 'big') % len(PALETTE)]
        categories = [dict(id=str(value), label=graph.namespace_manager.normalizeUri(value),
                           color=PALETTE[int.from_bytes(hashlib.sha256(str(value).encode()).digest()[:4], 'big') % len(PALETTE)])
                      for value in types] if types and not literal else [dict(
                          id='@literal' if literal else '@resource', label=kind, color=color)]
        labels = sorted(str(label) for label in graph.objects(term, RDFS.label))
        label = term.n3() if literal else labels[0] if labels else term.n3(graph.namespace_manager)
        name = 'Literal' if literal else term.n3(graph.namespace_manager)
        nodes.append(dict(id=ids[term], name=name, label=label, term=term.n3(),
                          kind=kind, group=group, color=color, types=categories))
    groups = sorted({node['group'] for node in nodes})
    populations = Counter(node['group'] for node in nodes)
    # These deterministic type clusters seed the overview; they do not encode RDF distance.
    radius = max(1000, len(groups) * 55, 64 * math.sqrt(max(populations.values(), default=1)))
    counts = Counter()
    for node in nodes:
        group = node['group']
        angle = groups.index(group) * 2 * math.pi / max(len(groups), 1)
        index = counts[group]
        counts[group] += 1
        spread = 32 * math.sqrt(index)
        phase = index * 2.399963229728653
        node['x'] = round(radius * math.cos(angle) + spread * math.cos(phase), 2)
        node['y'] = round(radius * math.sin(angle) + spread * math.sin(phase), 2)
    triples = sorted(graph, key=lambda triple: tuple(term.n3() for term in triple))
    edges = []
    for subject, predicate, obj in triples:
        name = str(predicate).rsplit('#', 1)[-1].rsplit('/', 1)[-1].rsplit(':', 1)[-1]
        edges.append([ids[subject], ids[obj], predicate.n3(graph.namespace_manager), name, str(predicate)])
    return {'title': title, 'nodes': nodes, 'edges': edges}


def render(text, title, base_iri=None, revision=None):
    graph = Graph().parse(data=text, format="turtle", publicID=base_iri)
    data = graph_data(graph, title)
    data['revision'] = revision
    payload = json.dumps(data, ensure_ascii=True, separators=(',', ':'))
    payload = payload.replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    template = files('bootstrap_graph').joinpath('web_assets/viewer.html').read_text(encoding='utf-8')
    return template.replace('__GRAPH_DATA__', payload)
