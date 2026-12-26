"""Post-execution measurements based on declared roles, not reserved node names.

These measurements do not change execution, model inputs or raw runner counters.
Working-state edits are an observable proxy for preservation, not a semantic grade.
"""
from rdflib import URIRef, Literal, RDF, RDFS
from packets import Q, X


def measure(before, after):
    triples_before, triples_after = set(before), set(after)
    operations = set()
    ontology = set()
    for graph in (before, after):
        operations.update(graph.subjects(RDF.type, Q.Operation))
        for kind in (RDFS.Class, RDF.Property):
            ontology.update(graph.subjects(RDF.type, kind))
    process = operations | {Q.Process, Q.Purpose, X.Round}

    def protocol(subject, predicate):
        return str(subject).startswith(str(X)) or str(predicate).startswith(str(X))

    def domain(triple):
        subject, predicate, obj = triple
        return (
            isinstance(subject, URIRef) and isinstance(obj, URIRef)
            and subject not in process | ontology
            and not protocol(subject, predicate)
            and not str(predicate).startswith((str(RDF), str(RDFS)))
        )

    def working_state(triple):
        subject, predicate, _ = triple
        return (
            subject not in operations | ontology | {Q.Process}
            and not protocol(subject, predicate)
        )

    def process_link(triple):
        subject, predicate, obj = triple
        return (
            isinstance(subject, URIRef) and isinstance(obj, URIRef)
            and subject in process and subject not in ontology
            and not protocol(subject, predicate)
            and not str(predicate).startswith((str(RDF), str(RDFS)))
        )

    added, removed = triples_after - triples_before, triples_before - triples_after
    domain_added = {t for t in added if domain(t)}
    domain_removed = {t for t in removed if domain(t)}
    state_added = {t for t in added if working_state(t)}
    state_removed = {t for t in removed if working_state(t)}
    state_changed = state_added | state_removed
    # rdfs:comment is a common carrier of model-authored retained findings.
    literal_pairs = {
        (s, p) for s, p, o in added | removed
        if isinstance(o, Literal) and s not in process | ontology
        and not protocol(s, p) and p != RDF.type
    }
    counts = {
        'domain_added': len(domain_added),
        'domain_removed': len(domain_removed),
        'domain_retained': sum(domain(t) for t in triples_after & triples_before),
        'process_added': sum(process_link(t) for t in added),
        'process_removed': sum(process_link(t) for t in removed),
        'domain_literal_pairs_changed': len(literal_pairs),
        'working_state_edit_submission': bool(state_changed),
        'working_state_content_submission': any(p != RDF.type for s, p, o in state_changed),
        'working_state_added_triples': len(state_added),
        'working_state_removed_triples': len(state_removed),
    }
    return counts, domain_added, domain_removed
