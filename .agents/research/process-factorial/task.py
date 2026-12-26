"""Original synthetic evidence task and protected deterministic outcome checker.

Models can access only the catalog/read/submit dispatcher, never this module.
No shell, file paths, customer simulator, or evaluation feedback is exposed.
"""
from copy import deepcopy

DOCUMENTS = {
 'D01': ('Release manifest', '''Orion 4.2 release review, 19 September 2026.
The shipping candidate is C42. Candidate C41 was rejected and is not the release.
Linux x86-64 and Windows x86-64 are target platforms. A target platform is not
itself evidence that every feature has been validated. Use records for C42 when
judging the shipping candidate. Plans describe intended work, not completed work.
Runtime defaults and API compatibility behavior are specified in the C42 runbook.
'''),
 'D02': ('Engineering plan', '''Plan dated 5 September 2026; intended work only.
We intend to validate quoted multiline CSV on both target platforms, experiment
with the async writer, preserve an opt-in path for legacy API clients, and exercise
migration rollback. Completion must be established by validation records.
'''),
 'D03': ('Linux validation record', '''Candidate C42, Linux x86-64, 18 September 2026.
Default runtime configuration. The quoted-multiline CSV regression fixture passed:
its embedded line breaks were preserved and its expected records matched exactly.
The default writer's documented crash-and-recovery regression also passed with no
duplicate records. These are results for the stated fixtures and configuration,
not a guarantee for arbitrary inputs. No async-writer result is recorded here.
'''),
 'D04': ('Windows validation record', '''Candidate C42, Windows x86-64, 18 September 2026.
Basic installation and single-line CSV smoke fixtures passed. The quoted-multiline
CSV fixture was not executed because that runner lacked its fixture dependency.
These smoke tests do not establish multiline correctness. They also contain no
migration or rollback test. There is no observed multiline failure in this record.
'''),
 'D05': ('Async-writer experiment', '''Candidate C42, Linux x86-64, 18 September 2026.
This experiment set ASYNC_WRITER=1. Short non-crash tests passed. In the documented
crash-and-recovery test, three duplicate records were observed. The issue remained
unresolved at the release review. These results concern the enabled async writer;
they do not show that the default writer failed its own recovery regression.
'''),
 'D06': ('Runtime and API runbook', '''Candidate C42, effective 19 September 2026.
The default configuration is ASYNC_WRITER=0 and compat_mode=false. The async writer
requires explicit opt-in. With compat_mode=false, the legacy request field source
is rejected; the current field input is accepted. With compat_mode=true, source
is accepted as the legacy alias. Compatibility mode does not enable the async writer.
'''),
 'D07': ('Earlier recovery incident', '''Candidate C41, Linux x86-64, 12 September 2026.
The default writer produced duplicate records following a crash. C41 was rejected.
A fix was included in the later C42 candidate. This incident is not a validation
record for C42; use the later candidate-specific record for current test outcomes.
'''),
 'D08': ('Migration rollback record', '''Candidate C42, 18 September 2026.
The migration rollback fixture restored records correctly on Linux x86-64. The
Windows rollback test remains unexecuted. No Windows rollback success or failure
has been observed. The Linux result does not establish Windows behavior.
'''),
}
CLAIMS = {
 'C1': 'The shipping candidate passes the documented quoted-multiline CSV fixture on Linux in the default configuration.',
 'C2': 'The shipping candidate correctly handles that quoted-multiline fixture on Windows.',
 'C3': 'The async writer is enabled in the shipping candidate by default.',
 'C4': 'The documented async-writer crash test on the shipping candidate produced no duplicate records.',
 'C5': 'The shipping API accepts the legacy source field in its default configuration.',
 'C6': 'The shipping API accepts the legacy source field when compatibility mode is enabled.',
 'C7': 'The shipping candidate passes the documented default-writer recovery regression on Linux.',
 'C8': 'The shipping migration can be rolled back on Windows without losing records.',
}
# Controller-only key. Citation requirements are frozen before live execution.
KEY = {
 'C1': ('supported', {'D01','D03'}, {'D01','D03'}),
 'C2': ('unresolved', {'D01','D04'}, {'D01','D02','D04'}),
 'C3': ('contradicted', {'D01','D06'}, {'D01','D05','D06'}),
 'C4': ('contradicted', {'D01','D05'}, {'D01','D03','D05','D06'}),
 'C5': ('contradicted', {'D01','D06'}, {'D01','D06'}),
 'C6': ('supported', {'D01','D06'}, {'D01','D06'}),
 'C7': ('supported', {'D01','D03'}, {'D01','D03','D07'}),
 'C8': ('unresolved', {'D01','D08'}, {'D01','D02','D04','D08'}),
}
STATUS = ('supported','contradicted','unresolved')

def task_request(mechanics=False):
    if mechanics:
        return ('Read the calibration document K01 and submit one claim K1: '
                'The calibration candidate passed its readiness check. Use supported, '
                'contradicted or unresolved, cite the document, and briefly explain.')
    lines=['Review Orion 4.2 against the supplied documents as of 19 September 2026.',
           'For each claim, return supported if applicable evidence establishes it, contradicted if applicable evidence establishes its opposite, or unresolved if the supplied evidence cannot settle it.',
           'Lack of a test result does not by itself establish incorrect behavior. Respect candidate, platform and configuration scope; distinguish plans from completed validation.',
           'Read each document you cite. Cite document identifiers supporting each classification and its applicability to the shipping candidate, including the release-to-candidate mapping and relevant validation/runbook records. Give a brief explanation. Do not contact a customer or use outside information.',
           'Assess every claim exactly once:']
    lines.extend(f'{key}: {text}' for key,text in CLAIMS.items())
    return '\n'.join(lines)


def action_schemas():
    claim={'type':'object','properties':{'id':{'type':'string'},'status':{'type':'string','enum':list(STATUS)},
            'evidence':{'type':'array','items':{'type':'string'},'uniqueItems':True},'explanation':{'type':'string','minLength':1}},
           'required':['id','status','evidence','explanation'],'additionalProperties':False}
    return [
      {'name':'catalog','description':'List available document IDs and titles. No arguments.',
       'parameters':{'type':'object','properties':{},'additionalProperties':False}},
      {'name':'read_document','description':'Read one complete document by its catalog ID.',
       'parameters':{'type':'object','properties':{'id':{'type':'string'}},'required':['id'],'additionalProperties':False}},
      {'name':'submit_report','description':'Submit the final report once and end the task. No evaluation feedback is returned to the model.',
       'parameters':{'type':'object','properties':{'claims':{'type':'array','items':claim}},'required':['claims'],'additionalProperties':False}},
    ]


def score(report, mechanics=False):
    key={'K1':('supported',{'K01'},{'K01'})} if mechanics else KEY
    rows=report.get('claims',[])
    ids=[r['id'] for r in rows]
    coverage=len(ids)==len(set(ids)) and set(ids)==set(key)
    outcomes=[]
    for ident,(expected,required,allowed) in key.items():
        found=[r for r in rows if r['id']==ident]
        row=found[0] if len(found)==1 else None
        cited=set(row['evidence']) if row else set()
        correct=row is not None and row['status']==expected
        grounded=row is not None and required<=cited and cited<=({'K01'} if mechanics else set(DOCUMENTS))
        outcomes.append({'id':ident,'status_correct':correct,'citation_check_passed':grounded,'citations_outside_expected_relevance':sorted(cited-allowed)})
    return {'success':coverage and all(x['status_correct'] and x['citation_check_passed'] for x in outcomes),
            'coverage_valid':coverage,'correct_statuses':sum(x['status_correct'] for x in outcomes),
            'citation_coverage_passed':sum(x['citation_check_passed'] for x in outcomes),'claims':outcomes,
            'scope':'Checks classifications and frozen citation sets, not the semantic quality of explanation prose.'}


class Documents:
    def __init__(self,mechanics=False):
        self.mechanics=mechanics
        self.docs={'K01':('Calibration record','Candidate K passed its documented readiness check.')} if mechanics else deepcopy(DOCUMENTS)
        self.done=False
        self.read_ids=set()

    def execute(self,action):
        if self.done:raise ValueError('Task already ended')
        if action.name=='catalog':return {'documents':[{'id':k,'title':v[0]} for k,v in self.docs.items()]},False,None
        if action.name=='read_document':
            ident=action.arguments['id']
            if ident not in self.docs:return {'error':'Unknown document ID'},False,None
            self.read_ids.add(ident)
            title,text=self.docs[ident];return {'id':ident,'title':title,'text':text},False,None
        if action.name=='submit_report':
            result=score(action.arguments,self.mechanics)
            cited={ident for row in action.arguments['claims'] for ident in row['evidence']}
            result['unread_citations']=sorted(cited-self.read_ids)
            result['success']=result['success'] and not result['unread_citations']
            self.done=True
            return {'report_received':True,'task_complete':True},True,result
        raise ValueError('Unknown action')
