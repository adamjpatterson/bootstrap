"""Isolated fixed-request graph experiment. Raw records must remain private."""
import argparse
from collections import Counter
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sys
import time
from rdflib import URIRef,RDF,RDFS,BNode
from jsonschema import Draft7Validator
from packets import StudyContext,Variant,variants,audit,seed,CLAUSES,Q,X
from task import Documents,action_schemas
from bridge import UsageLedger,InvalidAction,View
from calibrate import API,Budget,save
from bootstrap_graph.graph_presentation import load
from bootstrap_graph.graph_frame import parse_frame

CONTROL={Q[name] for name,_ in CLAUSES}|{Q.Process,Q.Purpose,X.Round}

def graph_changes(before_text,proposal_text):
    before,after=load(before_text),load(proposal_text)
    ontology=set()
    for g in (before,after):
        for kind in (RDFS.Class,RDF.Property):ontology.update(g.subjects(RDF.type,kind))
    def edges(g):
        result=set()
        for s,p,o in g:
            if not isinstance(s,URIRef) or not isinstance(o,URIRef):continue
            if s in ontology or str(p).startswith((str(RDF),str(RDFS),str(X))) or str(s).startswith(str(X)):continue
            result.add((s,p,o))
        return result
    old,new=edges(before),edges(after)
    def kind(edge):return 'process' if edge[0] in CONTROL else 'domain'
    counts={}
    for group in ('domain','process'):
        counts[group+'_added']=sum(kind(t)==group for t in new-old)
        counts[group+'_removed']=sum(kind(t)==group for t in old-new)
        counts[group+'_retained']=sum(kind(t)==group for t in new&old)
    counts['procedure_pairs_changed']=len({(s,p) for s,p,o in set(before)^set(after) if p==Q.procedure})
    counts['anonymous_nodes_after']=len({v for triple in after for v in triple if isinstance(v,BNode)})
    # Return added/deleted named domain statements privately for distinct-edge accounting.
    encode=lambda triples:[tuple(str(v) for v in t) for t in sorted(triples,key=lambda t:tuple(str(v) for v in t))]
    return counts,encode({t for t in new-old if kind(t)=='domain'}),encode({t for t in old-new if kind(t)=='domain'})


def order(trial):
    # Equal mean position for each main-factor level in every eight-case block.
    base=['A1B1C1','A0B0C0','A0B1C0','A1B0C1','A0B0C1','A1B1C0','A1B0C0','A0B1C1']
    names=base if trial==0 else list(reversed(base)) if trial==1 else base[4:]+base[:4]
    lookup={v.name:v for v in variants()}
    return [lookup[n] for n in names]


def episode(variant,trial,directory,budget,client,mechanics=False):
    directory.mkdir(mode=0o700)
    context=StudyContext(variant,mechanics);backend=Documents(mechanics)
    ledger=UsageLedger();api=API(client,directory,budget,ledger)
    validators={a['name']:Draft7Validator(a['parameters']) for a in action_schemas()}
    save(directory/'instructions.json',context.instructions)
    save(directory/'initial-context.json',context.snapshot())
    actions=[];invalid=0;reflection=0;status='call_limit';outcome=None;totals=Counter();unique_edges=set();metrics=[]
    start=time.monotonic()
    try:
        for attempt in range(60):
            text,response=api.request('agent',context.messages(),context.instructions)
            try:
                submission=context.propose(text)
                if submission.action:
                    validator=validators.get(submission.action.name)
                    if validator is None or list(validator.iter_errors(submission.action.arguments)):
                        raise InvalidAction('Invalid document action')
            except (ValueError,SyntaxError):
                invalid+=1;context.reject(text,'Invalid submission. Follow the supplied frame, directive, schema and argument requirements.')
                continue
            changes,added,removed=graph_changes(context.graph,submission.memory)
            unique_edges.update(added);totals.update({k:v for k,v in changes.items() if not k.endswith('_retained') and k!='anonymous_nodes_after'})
            event={'changes':changes,'added_domain_edges':added,'removed_domain_edges':removed,
                   'directive':submission.directive,'action':None,'observation':None}
            frame=parse_frame(text)
            event['header_characters']=len(text.partition('---BOOTSTRAP-BODY---')[0]);event['body_characters']=len(frame.body)
            if submission.action:
                observation,done,outcome=backend.execute(submission.action)
                actions.append(submission.action.name)
                view=View(json.dumps(observation,ensure_ascii=False),submission.action.name,done)
                context.accept(submission,view)
                event['action']=asdict(submission.action);event['observation']=asdict(view)
            else:
                context.accept(submission,None);reflection+=submission.directive=='reflect'
            event['context']=context.snapshot();save(directory/f'accepted-{attempt+1:03d}.json',event)
            metrics.append({k:event[k] for k in ('changes','directive','header_characters','body_characters')})
            if backend.done:status='submitted';break
            if submission.directive=='stop':status='early_stop';break
            if len(actions)>=40:status='action_limit';break
    except Exception as error:
        status='provider_or_controller_error';save(directory/'error.json',{'type':type(error).__name__})
    # Last graph contains the Host result; primary edit differences above precede that write.
    final_graph=load(context.graph)
    result={'variant':variant.name,'factors':asdict(variant),'trial':trial,'mechanics':mechanics,
            'status':status,'outcome':outcome,'actions':actions,'invalid_submissions':invalid,
            'reflect_submissions':reflection,'edit_changes':dict(totals),'distinct_added_domain_edges':len(unique_edges),
            'final_graph_triples':len(final_graph),'seconds':round(time.monotonic()-start,3),
            'agent_usage':ledger.totals('agent'),'cumulative_estimate_usd':str(budget.estimate),
            'common_sha256':hashlib.sha256(context.common.encode()).hexdigest()}
    save(directory/'result.json',result);save(directory/'submission-metrics.json',metrics)
    save(directory/'final-context.json',context.snapshot());(directory/'final-graph.ttl').write_text(context.graph)
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    p.add_argument('--phase',choices=['mechanics','evidence'],required=True);p.add_argument('--live',action='store_true');args=p.parse_args()
    args.output.mkdir(mode=0o700,parents=True,exist_ok=False)
    mechanics=args.phase=='mechanics';report=audit(mechanics)
    packets=args.output/'packets';packets.mkdir()
    for variant in variants():
        c=StudyContext(variant,mechanics);(packets/(variant.name+'.ttl')).write_text(c.graph)
        (packets/(variant.name+'.instructions.md')).write_text(c.instructions)
    save(args.output/'manifest.json',{'phase':args.phase,'audit':report,'live':args.live,
      'planned_cases':8 if mechanics else 24,'model':'gpt-6.2-sol','reasoning_effort':'medium','max_output_tokens':4096,
      'monetary_ceiling':None,'limits':{'agent_calls':60,'actions':40,'input_bytes':100000,'episode_seconds':1200},
      'schedule':[{'variant':v.name,'trial':t} for t in range(1 if mechanics else 3) for v in order(t)]})
    if not args.live:return
    from openai import OpenAI
    client=OpenAI(max_retries=0);budget=Budget('Infinity');results=[]
    for trial in range(1 if mechanics else 3):
        for variant in order(trial):
            result=episode(variant,trial,args.output/f'{trial:02d}-{variant.name}',budget,client,mechanics)
            results.append(result);save(args.output/'results.json',results)
            print(json.dumps({'event':'case_finished','variant':variant.name,'trial':trial,'status':result['status'],
                             'success':(result['outcome'] or {}).get('success'),'estimate_usd':str(budget.estimate)}),flush=True)
            if result['status']=='provider_or_controller_error':return

if __name__=='__main__':main()
