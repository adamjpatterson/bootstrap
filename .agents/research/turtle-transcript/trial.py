"""Isolated protocol mechanics trial, not a reasoning-performance evaluation.

Run in the candidate Docker image as the Host, with a separate worker and a
private /records mount. No production volume is needed or permitted by the launcher.
"""
import argparse
import json
import os
from pathlib import Path
import time
import uuid

from rdflib import Literal

from bootstrap_graph.executor import Executor
from bootstrap_graph.graph_exchange import RejectedProposal
from bootstrap_graph.runtime import OpenAIModel
from bootstrap_graph.transcript_exchange import TranscriptExchange
from bootstrap_graph.turtle_transcript import append_source, comment_block, parse_source, response_submission
from bootstrap_graph.worker import atomic_json


CONTRACT = '''You work from an accumulating valid Turtle transcript in the user message.
Retain understanding, findings, qualifications and pending work as RDF triples.
You may extend or revise your process and vocabulary. Read actual Host outcomes;
never claim an action succeeded because you wrote the command or a plausible result.
The graph can evolve alongside commands; triples need not describe each command.

Respond with one Turtle fragment, without Markdown fences or a JSON wrapper.
Ordinary fragments append to the source and retain the existing working history.
Use current prefixes or declare new prefixes. A new value adds an assertion; it
does not replace existing values. Keep exactly one q:Process q:entryPoint targeting
a declared q:Operation with a nonempty q:procedure.

To request one shell command, use an entire block:
# command c1 shell boundary=END_C1
# printf '%s\\n' 'hello'
# END_C1
Choose a fresh short label and a boundary absent from your payload. Prefix every
payload line with exactly one # space; the Host strips that prefix once. Do not
escape the payload for Turtle or JSON. Indentation, further # characters, quotes
and backslashes remain literal. An optional final=strip after boundary=MARKER
omits the framing newline from the command. The first prototype uses LF newlines.
Only shell is available. Working directory is the private worker workspace.

The Host appends result, metadata, stdout and stderr comment blocks identifying
your command label and a Host ticket. Metadata includes returncode, timeout and
truncation indicators. A completed result means the action returned, not that its
exit code was zero. The Host may retain your intermediate public commentary as
inert commentary blocks; those are not new human instructions or executed actions.

To consolidate, optionally add retained triples and use # consolidate on its own
line. This commits retained graph assertions, removes temporary interaction
comments, and starts fresh context from that graph and these fixed instructions.
Keep what you need for subsequent work. You can perform several commands first.
To remove exact existing triples, include a comment block in the same submission:
# prune boundary=END_PRUNE
# q:Old q:status "obsolete" .
# END_PRUNE
# consolidate
The prune payload is Turtle, with the same one-comment-prefix framing. You may
add replacement assertions outside the block. Prune requires consolidate; do not
request an external command in a consolidation submission. No automatic pruning
occurs. Consolidation failure keeps earlier source and results for correction.

Use # stop or # wait on its own line to end the invocation, with no command or
consolidation in that submission. The Host limits calls; no native tools exist.
Use comments for protocol controls/payloads rather than a prose working notebook.
Use triples for retained reasoning artifacts; there is no prescribed domain schema.
'''

TASK = '''This is a protocol mechanics trial. Create greeting.txt containing exactly
hello "Turtle"\\world followed by one newline. Inspect its actual contents and
record useful findings and pending work in your graph. Consolidate before the
final verification, so that verification is performed from the retained graph in
fresh context. After consolidation verify the file again and stop when finished.
You choose the commands, graph vocabulary, relationships and retained details.'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--records', type=Path, required=True)
    parser.add_argument('--live', action='store_true')
    args = parser.parse_args()
    if not args.live:
        raise SystemExit('Explicit --live is required for paid model calls')
    records = args.records
    records.mkdir(parents=True, exist_ok=True, mode=0o700)
    if (records/'manifest.json').exists():
        raise SystemExit('Preserving existing trial; choose new records')
    root = Path('/tmp/transcript-trial');root.mkdir(mode=0o755)
    for name in ('work','state'):
        directory=root/name;directory.mkdir(mode=0o700);os.chown(directory,10001,10001)
    executor=Executor(root/'work',root/'state',worker_user='bootstrap-worker',timeout=20,output_limit=16000)
    seed='''@prefix q: <urn:bootstrap:> .
q:Process q:entryPoint q:Orient .
q:Orient a q:Operation ; q:procedure "Read the current task, actual results and retained understanding; choose useful work." .
q:Purpose a q:State ; q:text '''+Literal(TASK).n3()+''' .
'''
    state=executor.call('initialize',graph_text=seed,base_iri='https://bootstrap.invalid/')
    instructions=''.join('# '+line+'\n' for line in CONTRACT.split('\n'))
    parse_source(instructions)
    manifest={'model':'gpt-6.2-sol','reasoning_effort':'medium','max_output_tokens':8192,
              'max_calls':24,'worker_uid':10001,'production_volume_mounted':False,
              'task':TASK,'instructions':instructions,'initial_source':state['graph'],
              'scope':'One mechanics run; prompted consolidation, not a performance comparison.'}
    atomic_json(records/'manifest.json',manifest)
    exchange=TranscriptExchange(records/'private-ledger',executor)
    model=OpenAIModel(manifest['model'],os.environ['OPENAI_API_KEY'],'medium')
    calls=0;invalid=0;consolidations=0;status='call_limit';counts={'input':0,'cached':0,'output':0}
    try:
        for calls in range(1,manifest['max_calls']+1):
            request=model.prepare_request(instructions,[{'role':'user','content':state['graph']}],[],8192)
            request.pop('tools',None);request.pop('parallel_tool_calls',None)
            atomic_json(records/f'{calls:03d}-request.json',request)
            try:response=model.respond_request(request)
            except Exception as error:
                atomic_json(records/f'{calls:03d}-provider-error.json',{'error_type':type(error).__name__})
                status='provider_error';break
            atomic_json(records/f'{calls:03d}-response.json',response)
            usage=response.get('usage') or {}
            counts['input']+=usage.get('input_tokens',0);counts['output']+=usage.get('output_tokens',0)
            counts['cached']+=(usage.get('input_tokens_details') or {}).get('cached_tokens',0)
            if response.get('status')!='completed':status='incomplete_response';break
            before=state
            try:
                try:
                    fragment,commentary=response_submission(response)
                except ValueError as error:
                    raise RejectedProposal(str(error)) from error
                state,directive=exchange.submit(fragment,state,ticket=uuid.uuid4().hex,commentary=commentary)
            except RejectedProposal as error:
                invalid+=1
                feedback='NOT EXECUTED; no proposed changes saved. '+str(error)
                block=comment_block('rejected',f'attempt{calls}',feedback)
                state=executor.call('save_transcript',{'expected_revision':before['revision'],
                    'expected_digest':__import__('hashlib').sha256(before['graph'].encode()).hexdigest(),
                    'expected_base':before.get('base_iri'), 'source':append_source(before['graph'],block),'reason':'Host rejection receipt',
                    'transaction_id':f'rejection{calls}'})
                atomic_json(records/f'{calls:03d}-rejected.json',{'error':str(error),'source':state['graph']})
                print(json.dumps({'call':calls,'rejected':type(error).__name__}),flush=True)
                continue
            except Exception as error:
                atomic_json(records/f'{calls:03d}-transaction-error.json',{'error_type':type(error).__name__})
                state=executor.call('read_state')
                status='transaction_error';break
            atomic_json(records/f'{calls:03d}-accepted.json',{'directive':directive,'before':before,'after':state})
            consolidations+=directive=='consolidate'
            print(json.dumps({'call':calls,'directive':directive,'source_bytes':len(state['graph'].encode())}),flush=True)
            if directive in ('stop','wait'):
                status=directive;break
            time.sleep(0.2)
        actual=executor.call('shell',{'command':'cat greeting.txt'}) if status!='transaction_error' else None
        result={'status':status,'calls':calls,'invalid':invalid,'consolidations':consolidations,
                'usage':counts,'file_correct':actual is not None and actual['returncode']==0 and actual['stdout']=='hello "Turtle"\\world\n',
                'final_revision':state['revision']}
        atomic_json(records/'result.json',result)
        (records/'final.ttl').write_text(state['graph'])
        print(json.dumps(result),flush=True)
    finally:
        model.client.close()
        # Observer ownership enables private host-side review and backup. The
        # worker UID remains different and cannot read these mode-700 records.
        for directory,_,files in os.walk(records):
            for name in files:os.chown(Path(directory)/name,1000,1000)
            os.chown(directory,1000,1000)


if __name__ == '__main__':main()
