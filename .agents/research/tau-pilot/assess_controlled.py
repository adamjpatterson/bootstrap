"""Aggregate controlled records and independently replay full episodes offline."""
import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch
from bridge import Action, Episode, source_manifest


def assess(root, replay=False):
    rows=[];groups=defaultdict(list);shared=set();parameters=set();verified=0
    for path in sorted(root.glob('*/result.json')):
        result=json.loads(path.read_text());usage={}
        for actor in ('agent','customer'):
            u=Counter()
            files=list(path.parent.glob(actor+'-*-response.json'))
            for f in files:
                response=json.loads(f.read_text());v=response['usage']
                u['responses']+=1;u['input']+=v['input_tokens'];u['output']+=v['output_tokens']
                u['cached']+=v['input_tokens_details']['cached_tokens']
                u['reasoning']+=v['output_tokens_details']['reasoning_tokens']
            expected=result[actor+'_usage']
            assert len(files)==expected['attempts']
            for name,key in [('input','measured_input_tokens'),('output','measured_output_tokens'),('cached','measured_cached_input_tokens')]:
                assert u[name]==expected[key]
            usage[actor]=dict(u)
        for f in path.parent.glob('agent-*-request.json'):
            request=json.loads(f.read_text());prefix=request['instructions'].split('\nRepresentation adapter:\n')[0]
            shared.add(hashlib.sha256(prefix.encode()).hexdigest())
            parameters.add(json.dumps({k:v for k,v in request.items() if k not in ('input','instructions')},sort_keys=True))
        if replay and result['phase']=='episodes':
            from tau_bench.envs.retail.env import MockRetailDomainEnv
            from tau_bench.types import Action as TauAction
            events=[json.loads(p.read_text()) for p in sorted(path.parent.glob('accepted-*.json'))]
            events=[e for e in events if e['action'] is not None]
            replies=iter(e['observation']['observation'] for e in events if e['action']['name']=='respond')
            class Customer:
                def reset(self,instruction):return 'Recorded opening'
                def step(self,message):return next(replies)
                def get_total_cost(self):return None
            with patch('tau_bench.envs.base.load_user',return_value=Customer()):
                env=MockRetailDomainEnv(task_index=4,task_split='dev')
            episode=Episode(env,TauAction);episode.start(4)
            for e in events:assert asdict(episode.step(Action(**e['action'])))==e['observation']
            if result['status']=='early_stop':episode.stop()
            assert episode.outcome()==result['outcome'];verified+=1
        actions=result['actions'];first=actions[0] if actions else {}
        content=first.get('arguments',{}).get('content','').lower()
        # Literal textual flags, not correctness or inferred intent categories.
        row={k:result[k] for k in ('phase','condition','explicit','snapshot','trial','status','invalid')}
        row.update({'first_action':first.get('name'),'first_response_mentions_return': 'return' in content,
                    'first_response_mentions_refund':'refund' in content,
                    'first_response_mentions_email':'email' in content,
                    'human_transfer':any(a['name']=='transfer_to_human_agents' for a in actions),
                    'return_action':any(a['name']=='return_delivered_order_items' for a in actions),
                    'success':(result.get('outcome') or {}).get('success'),'action_count':len(actions),'usage':usage})
        rows.append(row);groups[(row['snapshot'],row['explicit'],row['condition'])].append(row)
    aggregate=[]
    for key,values in sorted(groups.items()):
        aggregate.append({'snapshot':key[0],'explicit':key[1],'condition':key[2],'cases':len(values),
          'statuses':dict(Counter(v['status'] for v in values)),'first_actions':dict(Counter(v['first_action'] for v in values)),
          **{k:sum(bool(v[k]) for v in values) for k in ('human_transfer','return_action','first_response_mentions_return','first_response_mentions_refund','first_response_mentions_email')},
          'success':None if all(v['success'] is None for v in values) else sum(bool(v['success']) for v in values),
          'invalid':sum(v['invalid'] for v in values),
          'agent_tokens':{k:sum(v['usage']['agent'].get(k,0) for v in values) for k in ('input','output','cached','reasoning')},
          'actions':sum(v['action_count'] for v in values)})
    assert len(shared)<=1 and len(parameters)<=1
    return {'cases':len(rows),'shared_system_blocks':len(shared),'agent_parameter_sets':len(parameters),
            'episodes_replayed':verified,'groups':aggregate,'cases_aggregate_only':rows}


def main():
    p=argparse.ArgumentParser();p.add_argument('--records',type=Path,required=True)
    p.add_argument('--source',type=Path);args=p.parse_args()
    if args.source:
        source_manifest(args.source);sys.path.insert(0,str(args.source));os.environ['LITELLM_LOCAL_MODEL_COST_MAP']='True'
    print(json.dumps(assess(args.records,replay=bool(args.source)),indent=2))

if __name__=='__main__':main()
