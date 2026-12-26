"""Offline replay and aggregate structural/outcome audit; no model calls."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
from rdflib import Graph,URIRef,Literal,RDF,RDFS
from packets import StudyContext,Variant,Q,X
from task import Documents
from bridge import Action,View
from run import CONTROL,graph_changes
from bootstrap_graph.graph_presentation import load
from bootstrap_graph.graph_frame import parse_frame
from measurement import measure


def text(response):
    return ''.join(c.get('text','') for item in response['output'] for c in item.get('content',[]) if c.get('type')=='output_text')


def verify_case(directory):
    result=json.loads((directory/'result.json').read_text());variant=Variant(**result['factors'])
    context=StudyContext(variant,result['mechanics']);backend=Documents(result['mechanics'])
    expected_graph=json.loads((directory/'initial-context.json').read_text())['graph'];assert context.graph==expected_graph
    assert context.instructions==json.loads((directory/'instructions.json').read_text())
    outcomes=None;domain_mentions=0;literal_changes=0;shared=set();parameters=set();usage=Counter();response_count=0
    unique_edges=set();edit_totals=Counter();actions=[];invalid=0;reflections=0
    corrected_edges=set();corrected_totals=Counter();accepted_count=0
    for request_path in sorted(directory.glob('agent-*-request.json')):
        request=json.loads(request_path.read_text())
        assert request['instructions']==context.instructions
        assert request['input']==context.messages()
        shared.add(hashlib.sha256(request['instructions'].split('\nOrganization guidance:\n')[0].encode()).hexdigest())
        parameters.add(json.dumps({k:v for k,v in request.items() if k not in ('input','instructions')},sort_keys=True))
        response_path=request_path.with_name(request_path.name.replace('request','response'))
        if not response_path.exists():raise AssertionError('Unmeasured request; incomplete verification')
        response=json.loads(response_path.read_text());assert response['status']=='completed';response_count+=1
        u=response['usage'];usage.update({'input':u['input_tokens'],'output':u['output_tokens'],
          'cached':u['input_tokens_details']['cached_tokens'],'reasoning':u['output_tokens_details']['reasoning_tokens']})
        accepted_path=request_path.with_name(request_path.name.replace('agent-','accepted-').replace('-request',''))
        submission_text=text(response)
        if not accepted_path.exists():
            invalid+=1
            context.reject(submission_text,'Invalid submission. Follow the supplied frame, directive, schema and argument requirements.')
            continue
        accepted=json.loads(accepted_path.read_text());proposal=context.propose(submission_text)
        before,after=load(context.graph),load(proposal.memory)
        measured,domain_added,_=measure(before,after)
        corrected_edges.update(domain_added)
        corrected_totals.update(measured)
        accepted_count+=1
        changes,added,removed=graph_changes(context.graph,proposal.memory)
        assert changes==accepted['changes'] and added==[tuple(t) for t in accepted['added_domain_edges']] and removed==[tuple(t) for t in accepted['removed_domain_edges']]
        unique_edges.update(added)
        edit_totals.update({k:v for k,v in changes.items() if not k.endswith('_retained') and k!='anonymous_nodes_after'})
        ontology=set()
        for g in (before,after):
            for kind in (RDFS.Class,RDF.Property):ontology.update(g.subjects(RDF.type,kind))
        def eligible(s,p):return s not in CONTROL|ontology and not str(s).startswith(str(X)) and not str(p).startswith((str(RDF),str(RDFS),str(X)))
        literal_changes+=len({(s,p) for s,p,o in set(before)^set(after) if isinstance(o,Literal) and eligible(s,p)})
        frame=parse_frame(submission_text);prefix=''.join(f'@prefix {k}: <{v}> .\n' for k,v in before.namespaces())
        for section in frame.edits.values():
            if section:
                mentions=Graph().parse(data=prefix+section,format='turtle')
                domain_mentions+=sum(isinstance(s,URIRef) and isinstance(o,URIRef) and eligible(s,p) for s,p,o in mentions)
        if proposal.action:
            actions.append(proposal.action.name)
            observed,done,outcomes=backend.execute(proposal.action)
            view=View(json.dumps(observed,ensure_ascii=False),proposal.action.name,done)
            assert {'observation':view.observation,'source':view.source,'done':view.done}==accepted['observation']
            context.accept(proposal,view)
        else:
            reflections+=proposal.directive=='reflect'
            context.accept(proposal,None)
        assert context.snapshot()==accepted['context']
    assert context.snapshot()==json.loads((directory/'final-context.json').read_text())
    assert outcomes==result['outcome']
    assert len(unique_edges)==result['distinct_added_domain_edges']
    assert dict(edit_totals)==result['edit_changes']
    assert actions==result['actions']
    assert invalid==result['invalid_submissions'] and reflections==result['reflect_submissions']
    expected=result['agent_usage'];assert response_count==expected['attempts']
    for metric,key in [('input','measured_input_tokens'),('output','measured_output_tokens'),('cached','measured_cached_input_tokens')]:assert usage[metric]==expected[key]
    final_changes,_,_=graph_changes(expected_graph,context.graph)
    _,final_domain_added,_=measure(load(expected_graph),load(context.graph))
    return {'variant':variant.name,'factors':result['factors'],'trial':result['trial'],'status':result['status'],
            'success':bool(outcomes and outcomes['success']),
            'correct_statuses':None if outcomes is None else outcomes['correct_statuses'],
            'citation_coverage_passed':None if outcomes is None else outcomes['citation_coverage_passed'],
            'unread_citations':None if outcomes is None else len(outcomes['unread_citations']),
            'invalid_submissions':result['invalid_submissions'],'reflect_submissions':result['reflect_submissions'],
            'actions':len(result['actions']),'api_calls':response_count,'usage':dict(usage),
            'distinct_added_domain_edges':len(corrected_edges),
            'final_named_domain_edges':len(final_domain_added),
            'domain_literal_pairs_changed':corrected_totals['domain_literal_pairs_changed'],
            'accepted_submissions':accepted_count,
            'working_state_edit_submissions':corrected_totals['working_state_edit_submission'],
            'working_state_content_submissions':corrected_totals['working_state_content_submission'],
            'working_state_added_triples':corrected_totals['working_state_added_triples'],
            'working_state_removed_triples':corrected_totals['working_state_removed_triples'],
            'corrected_domain_added':corrected_totals['domain_added'],
            'corrected_domain_removed':corrected_totals['domain_removed'],
            'legacy_measurements':{'distinct_added_domain_edges':result['distinct_added_domain_edges'],
              'domain_statement_mentions':domain_mentions,'final_named_domain_edges':final_changes['domain_added'],
              'domain_literal_pairs_changed':literal_changes,'edit_changes':result['edit_changes']},
            'edit_changes':{**result['edit_changes'],**{k:corrected_totals[k] for k in
              ('domain_added','domain_removed','process_added','process_removed')}},
            'final_graph_triples':result['final_graph_triples'],
            'seconds':result['seconds'],'shared_hashes':list(shared),'parameter_sets':list(parameters)}


def assess(root):
    manifest=json.loads((root/'manifest.json').read_text());rows=[verify_case(p.parent) for p in sorted(root.glob('*/result.json'))]
    identities=[(r['trial'],r['variant']) for r in rows]
    planned=[(r['trial'],r['variant']) for r in manifest['schedule']]
    assert len(identities)==len(set(identities)) and set(identities)<=set(planned)
    common=set(h for row in rows for h in row['shared_hashes']);params=set(h for row in rows for h in row['parameter_sets'])
    assert len(common)<=1 and len(params)<=1
    groups=[]
    for variant in sorted({r['variant'] for r in rows}):
        group=[r for r in rows if r['variant']==variant]
        groups.append({'variant':variant,'cases':len(group),'successes':sum(r['success'] for r in group),
          'statuses_correct':sum(r['correct_statuses'] or 0 for r in group),
          'distinct_added_domain_edges':sum(r['distinct_added_domain_edges'] for r in group),
          'final_named_domain_edges':sum(r['final_named_domain_edges'] for r in group),
          'legacy_domain_statement_mentions':sum(r['legacy_measurements']['domain_statement_mentions'] for r in group),
          'literal_pairs_changed':sum(r['domain_literal_pairs_changed'] for r in group),
          'accepted_submissions':sum(r['accepted_submissions'] for r in group),
          'working_state_content_submissions':sum(r['working_state_content_submissions'] for r in group),
          'runs_with_working_state_content_edits':sum(r['working_state_content_submissions']>0 for r in group),
          'reflect_submissions':sum(r['reflect_submissions'] for r in group),
          'invalid_submissions':sum(r['invalid_submissions'] for r in group),
          'actions':sum(r['actions'] for r in group),'api_calls':sum(r['api_calls'] for r in group),
          'usage':{k:sum(r['usage'].get(k,0) for r in group) for k in ('input','output','cached','reasoning')}})
    # Raw means within this task only; no independence/significance claim.
    factors={}
    for factor in ('structured','connected','reflect'):
        factors[factor]={}
        for level in (False,True):
            group=[r for r in rows if r['factors'][factor]==level]
            factors[factor][str(level)]={'cases':len(group),
             'mean_distinct_added_domain_edges':None if not group else sum(r['distinct_added_domain_edges'] for r in group)/len(group),
             'mean_final_named_domain_edges':None if not group else sum(r['final_named_domain_edges'] for r in group)/len(group),
             'successes':sum(r['success'] for r in group),'claims_correct':sum(r['correct_statuses'] or 0 for r in group)}
    public_rows=[{k:v for k,v in r.items() if k not in ('shared_hashes','parameter_sets')} for r in rows]
    return {'measurement_version':2,
            'measurement_note':'Declared operation roles replace reserved-name exclusions. Literal findings include rdfs:comment. Working-state edit frequency is post-hoc and excludes Host protocol writes.',
            'phase':manifest['phase'],'planned_cases':manifest['planned_cases'],'verified_cases':len(rows),
            'complete':len(rows)==manifest['planned_cases'],'common_blocks':len(common),'parameter_sets':len(params),
            'groups':groups,'factor_means_descriptive_only':factors,'cases':public_rows}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--records',type=Path,required=True);args=parser.parse_args()
    print(json.dumps(assess(args.records),indent=2))

if __name__=='__main__':main()
