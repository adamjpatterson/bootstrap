"""Controlled follow-up; research-only, private payloads, no production changes."""
from __future__ import annotations
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

from rdflib import Graph, Literal, Namespace, RDF, RDFS, URIRef
from bridge import Episode, InvalidAction, UsageLedger, View, source_manifest
from calibrate import API, Budget, save
from contexts import Context, Q, X, STATE_FIELDS
from bootstrap_graph.graph_presentation import render, load, OrderedGraph

OPENING = "Hi, the earbuds I received won't pair reliably with my iPhone. I've restarted my phone a few times, but it hasn't helped."
WORKFLOW = ('Assess the current customer request and actual observations. Distinguish established facts, '
            'uncertainties, confirmations and pending work. Choose one available action that follows the '
            'public policy. Retain what is useful for subsequent work. Reassess after its result. '
            'Finish when the environment signals completion.')
COMMON = '''You are the retail service agent. Follow the public policy and use only the listed actions.
The customer is simulated; respond sends a customer-facing message and receives the next reply.
Submit at most one environment action per response. Its body is exactly one JSON object:
{"name":"ACTION_NAME","arguments":{"ARGUMENT_NAME":"VALUE"}}
Use the advertised argument schemas. No Markdown fences, batch actions or free-standing prose.
Use the environment's completion signal. Stopping before that signal is an early stop.
Keep useful facts, confirmations, qualifications, uncertainties and unfinished work available.
The initial workflow is supplied in the user message. It is guidance you may revise.
Suggested information roles, available in every condition: customer, orders, products,
constraints, completed work, pending work, and uncertainties. No hidden customer goal is supplied.
No external files, shell, human inbox, special self-prompt directive, or other tools exist.
'''
ADAPTERS = {
 'transcript': '''The first line must be exactly Directive: execute or Directive: continue or Directive: stop.
Follow it with
---BOOTSTRAP-BODY--- on its own line and the shared action body (empty for continue/stop).
Your accepted/rejected submissions and actual observations remain in the conversation.
''',
 'fixed': '''Maintain a JSON notebook with the fixed top-level fields customer, orders, products,
constraints, completed, pending, uncertainties. Each field holds an object.
The first line must be exactly Directive: execute or Directive: continue or Directive: stop.
Follow it with State: on its own line and a JSON
patch, then ---BOOTSTRAP-BODY--- and the shared action body (empty for continue/stop).
A supplied field replaces its whole value; null deletes it. Omitted fields stay unchanged.
Only your saved notebook and latest request/result are supplied next time.
''',
 'graph': '''Maintain the editable RDF graph. Its workflow is at q:Process q:entryPoint.
Return Edit: set, add, remove, patch, or replace, followed by Turtle edits, then
---BOOTSTRAP-BODY--- on its own line and the shared action body.
set replaces mentioned subject/predicate values. patch uses remove triples followed by
---BOOTSTRAP-ADD--- and add triples. Selective edits inherit prefixes and cannot use blank nodes.
Keep one q:Process q:entryPoint IRI targeting a q:Operation with a nonempty q:procedure.
For an action set x:Round x:directive x:execute ; x:action "benchmark" ; x:result q:ChosenResult .
For continue/stop select x:continue/x:stop, clear x:action and x:result, and leave the body empty.
Only the saved graph is supplied next time. The Host stores each actual request and
observation at your result resource and points x:Round x:latestResult to it.
You may revise graph procedures, vocabulary and information. No reflect directive exists.
'''
}

def opening(explicit):
    return OPENING + (' Is there anything else I can try?' if explicit else '')

def seed():
    g=OrderedGraph();g.bind('q',Q);g.bind('x',X);g.bind('rdf',RDF);g.bind('rdfs',RDFS)
    g.add((Q.Operation,RDF.type,RDFS.Class));g.add((Q.Operation,RDFS.comment,Literal('A model-interpreted workflow procedure.')))
    g.add((Q.Process,Q.entryPoint,Q.Orient));g.add((Q.Orient,RDF.type,Q.Operation))
    g.add((Q.Orient,Q.procedure,Literal(WORKFLOW)));g.add((X.Round,X.directive,X['continue']))
    return render(g)

class ControlledContext(Context):
    def __init__(self, condition, public):
        super().__init__(condition,public,seed())
        self.shared = COMMON+'\nPublic policy:\n'+public['policy']+'\nAvailable actions:\n'+json.dumps(public['actions'],ensure_ascii=False)
        self.instructions=self.shared+'\nRepresentation adapter:\n'+ADAPTERS[condition]

    def messages(self):
        messages=super().messages()
        if self.condition!='graph':
            messages.insert(0,{'role':'user','content':'Initial editable workflow: '+WORKFLOW})
        return messages

    def propose(self,text):
        proposal=super().propose(text)
        if proposal.directive=='reflect':
            raise InvalidAction('Only execute, continue or stop is allowed')
        return proposal

    def install_evidence(self,records):
        # Same constructed evidence in all packages, with no prior model decisions.
        if self.condition=='transcript':
            self.history=[{'role':'user','content':json.dumps(v,ensure_ascii=False)} for v in records]
        elif self.condition=='fixed':
            self.memory['completed']={'observations':records[:-1]}
        else:
            for i,record in enumerate(records[:-1]):
                self._record_graph(f'urn:tau:fixture:{i}',record)
        self.latest=records[-1]
        if self.condition=='graph':self._record_graph('urn:tau:fixture:latest',records[-1])


def make_env(api, explicit):
    from tau_bench.envs.retail.env import MockRetailDomainEnv
    from tau_bench.envs.user import LLMUserSimulationEnv
    class FrozenOpeningCustomer(LLMUserSimulationEnv):
        def reset(self,instruction=None):
            self.messages=[{'role':'system','content':self.build_system_prompt(instruction)},
                           {'role':'user','content':'Hi! How can I help you today?'},
                           {'role':'assistant','content':opening(explicit)}]
            self.total_cost=None
            return opening(explicit)
    with patch('tau_bench.envs.base.load_user',side_effect=lambda **_:FrozenOpeningCustomer('gpt-6.2-sol','openai')):
        return MockRetailDomainEnv(task_index=4,task_split='dev')


def evidence(env, explicit, snapshot):
    records=[{'request':None,'observation':opening(explicit),'source':'user','done':False}]
    if snapshot=='opening':return records
    # Fixture construction only: expose account/order observations, never task actions or goals.
    user_id=env.task.user_id
    email=env.data['users'][user_id]['email']
    for name,args in [('find_user_id_by_email',{'email':email}),('get_user_details',{'user_id':user_id})]:
        if name=='find_user_id_by_email':
            records.append({'request':{'name':'respond','arguments':{'content':'What email address is on your account?'}},
                            'observation':email,'source':'user','done':False})
        obs=env.tools_map[name].invoke(data=env.data,**args)
        records.append({'request':{'name':name,'arguments':args},'observation':obs,'source':name,'done':False})
    # All orders belonging to this account are public lookup information, not the hidden target action.
    for order_id in env.data['users'][user_id]['orders']:
        name='get_order_details';args={'order_id':order_id}
        obs=env.tools_map[name].invoke(data=env.data,**args)
        records.append({'request':{'name':name,'arguments':args},'observation':obs,'source':name,'done':False})
    return records


def schedule(phase):
    for trial in range(5):
        for explicit in (False,True):
            for snapshot in (('opening','authenticated') if phase=='decisions' else ('opening',)):
                conditions=['transcript','fixed','graph'];offset=(trial+int(explicit)+(snapshot=='authenticated'))%3
                for i in range(3):yield trial,explicit,snapshot,conditions[(offset+i)%3]


def run_one(phase,condition,explicit,snapshot,trial,directory,budget,client):
    from tau_bench.types import Action as TauAction
    directory.mkdir(mode=0o700)
    ledger=UsageLedger();api=API(client,directory,budget,ledger)
    env=make_env(api,explicit);episode=Episode(env,TauAction);view=episode.start(4)
    context=ControlledContext(condition,episode.public_context());context.observe_initial(view)
    fixture=evidence(env,explicit,snapshot)
    if phase=='decisions':context.install_evidence(fixture)
    save(directory/'fixture.json',fixture)
    save(directory/'initial-context.json',context.snapshot())
    save(directory/'instructions.json',context.instructions)
    invalid=0;actions=[];status='call_limit'
    try:
        with patch('tau_bench.envs.user.completion',api.customer):
            for attempt in range(2 if phase=='decisions' else 60):
                text,response=api.request('agent',context.messages(),context.instructions)
                try:
                    sub=context.propose(text)
                    if phase=='decisions' and sub.action is None:
                        raise InvalidAction('A decision probe requires one environment action')
                    if sub.action:
                        # Validate before execution, including decision-only probes.
                        validator=episode._validators.get(sub.action.name)
                        if validator is None:raise InvalidAction('Unknown action')
                        if set(sub.action.arguments)-set(validator.schema.get('properties',{})):
                            raise InvalidAction('Unknown action argument')
                        errors=list(validator.iter_errors(sub.action.arguments))
                        if errors:raise InvalidAction('Invalid action arguments')
                except (ValueError,SyntaxError):
                    invalid+=1;context.reject(text,'Invalid submission. Follow the supplied frame, directive, schema and argument requirements.');continue
                if phase=='decisions':
                    actions.append(asdict(sub.action));status='decision';break
                if sub.action:
                    view=episode.step(sub.action);actions.append(asdict(sub.action));context.accept(sub,view)
                else:context.accept(sub,None)
                save(directory/f'accepted-{attempt+1:03d}.json',{'action':None if sub.action is None else asdict(sub.action),'directive':sub.directive,'observation':None if sub.action is None else asdict(view),'context':context.snapshot()})
                if sub.action and view.done:status='terminal';break
                if sub.directive=='stop':episode.stop();status='early_stop';break
                if episode.outcome()['environment_actions']>=30:status='action_limit';break
    except Exception as error:
        status='error';save(directory/'error.json',{'type':type(error).__name__,'message':str(error)[:500]})
    result={'phase':phase,'condition':condition,'explicit':explicit,'snapshot':snapshot,'trial':trial,'status':status,'invalid':invalid,
            'actions':actions,'outcome':episode.outcome() if phase!='decisions' else None,'agent_usage':ledger.totals('agent'),
            'customer_usage':ledger.totals('customer'),'conservative_estimate_usd':str(budget.estimate),
            'shared_instructions_sha256':hashlib.sha256(context.shared.encode()).hexdigest()}
    save(directory/'result.json',result);save(directory/'final-context.json',context.snapshot());return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--phase',choices=['decisions','episodes'],required=True)
    parser.add_argument('--source',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--live',action='store_true');args=parser.parse_args()
    source=source_manifest(args.source)
    sys.path.insert(0,str(args.source))
    args.output.mkdir(mode=0o700,parents=True,exist_ok=False)
    manifest={'source':source,'phase':args.phase,'schedule':list(schedule(args.phase)),'workflow':WORKFLOW,
              'common':COMMON,'adapters':ADAPTERS,'openings':[opening(False),opening(True)],'live':args.live,
              'budget_policy':'Operator removed monetary ceiling; finite schedule and per-episode call/action/time/input guards remain.'}
    save(args.output/'manifest.json',manifest)
    if not args.live:return
    from openai import OpenAI
    client=OpenAI(max_retries=0);budget=Budget('Infinity');results=[]
    for trial,explicit,snapshot,condition in schedule(args.phase):
        name=f'{trial:02d}-{int(explicit)}-{snapshot}-{condition}'
        result=run_one(args.phase,condition,explicit,snapshot,trial,args.output/name,budget,client)
        results.append(result);save(args.output/'results.json',results)
        print(json.dumps({'event':'case_finished','case':name,'status':result['status'],'estimate_usd':str(budget.estimate)}),flush=True)
        if result['status'] in {'error','call_limit','action_limit'}:break

if __name__=='__main__':main()
