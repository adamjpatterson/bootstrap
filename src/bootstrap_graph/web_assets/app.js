'use strict';
const base = new URL('./', window.location.href);
const token = base.pathname.split('/').filter(Boolean)[0];
const $ = id => document.getElementById(id);
let selected = '', currentRevision = '', configDigest = '', active = false;
let recordRows = [], activityRequest = 0, activitySignature = null, eventRows = [], question = null, typedQuestion = null, lastConversation = '';
let generation = 0, savedConfig = '', hasConfig = false, draftRequest = null, configInfo = null, loadedConfigRevision = '';
const configEditor=new ConfigurationEditor(api,configControls);
const viewerFilters=new Map();let viewerRequest='',viewerHome='';
function configDirty(){return configEditor.formDirty || $('config-text').value!==savedConfig || Boolean(configInfo?.purpose_available && $('purpose').value);}
function notice(text) { $('notice').textContent = text; $('notice').hidden = !text; }
async function api(path, data) {
  const options = data === undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json','X-Bootstrap-Token':token},body:JSON.stringify(data)};
  const response = await fetch(new URL('api/' + path, base), options);
  const value = await response.json();
  if (!response.ok) throw Error(value.error || 'Request failed');
  return value;
}
function task(fn) { return async event => { if(event) event.preventDefault(); try { notice(''); await fn(); } catch(error) {notice(error.message);} }; }
function tab(name) {
  document.querySelectorAll('.tab').forEach(node => node.hidden = node.id !== name);
  document.querySelectorAll('nav button').forEach(node => node.setAttribute('aria-pressed',node.dataset.tab === name));
}
document.querySelectorAll('nav button').forEach(node => node.onclick = () => tab(node.dataset.tab));
function refreshGraph() {
  viewerRequest=crypto.randomUUID();viewerHome=selected;
  if (!hasConfig) {
    $('graph-frame').srcdoc='<p style="font:16px system-ui;padding:32px;color:#617188">Open an existing instance, or initialize this directory to view its starting graph.</p>';
    return;
  }
  $('graph-frame').removeAttribute('srcdoc');
  const url=new URL('api/graph?viewer_id='+encodeURIComponent(viewerRequest),base);
  const filters=new URLSearchParams();for(const type of viewerFilters.get(selected)||[])filters.append('hide',type);url.hash=filters.toString();
  $('graph-frame').src=url;

}
window.addEventListener('message',event=>{
  const value=event.data;
  if(viewerHome!==selected || event.source!==$('graph-frame').contentWindow || value?.type!=='ttl-explorer:filters' || value.viewerId!==viewerRequest)return;
  if(!Array.isArray(value.hiddenTypes)||value.hiddenTypes.length>512||!value.hiddenTypes.every(type=>typeof type==='string'&&type.length<=4096))return;
  viewerFilters.set(selected,[...value.hiddenTypes]);
});
function configControls(){
  const locked=active||configEditor.busy;
  configEditor.lock(locked);
  $('initialize').disabled=locked||!configInfo||configInfo.ready;
  $('initialize').title=configInfo?.ready?'This instance already has its required inputs.':'Create missing starting inputs using the reviewed settings.';
  $('save-config').hidden=!configInfo?.exists;$('save-config').disabled=locked;
  $('reload-config').disabled=locked;$('purpose').disabled=locked||!configInfo?.purpose_available;
}
async function loadConfig() {
  const version=generation,value=await api('config');if(version!==generation)return;
  configInfo=value;loadedConfigRevision=value.revision;configDigest=value.digest;
  savedConfig=value.draft_text;hasConfig=value.ready;configEditor.load(value);
  $('setup-summary').textContent=value.ready?'Inputs are ready. Save configuration changes explicitly.':'Initialize creates missing inputs. Existing files and active graph state are preserved.';
  $('input-files').replaceChildren(...value.inventory.map(item=>{const row=document.createElement('li');row.textContent=item.name+' · '+item.status;return row;}));
  $('purpose-help').textContent=value.purpose_available?'Optional. Sets the purpose in the new starting graph.':'The starting graph or active state already exists. Configuration edits do not replace its purpose.';
  configControls();updateResume();
}
function selectedRecord() {
  return recordRows.find(row=>row.path===$('records').value) || (!$('records').value?recordRows[0]:null);
}
function updateResume() {
  const row=recordRows[0];
  $('start').disabled=active || !hasConfig;
  $('resume').disabled=active || !hasConfig || !row?.resumable;
  $('resume-help').hidden=$('start').disabled || $('resume').disabled;
}
async function records() {
  const version=generation, request=++activityRequest, choice=$('records').value;
  const rows=await api('records');
  if(version!==generation || request!==activityRequest)return;
  recordRows=rows;
  const options=[document.createElement('option')];options[0].value='';options[0].textContent='Current run';
  for(const row of rows){
    const opt=document.createElement('option');opt.value=row.path;
    const date=row.created_at?new Date(row.created_at*1000):null;
    opt.textContent=(date&&!Number.isNaN(date.getTime())?date.toLocaleString():row.name)+' · '+row.status;
    opt.title=row.name;options.push(opt);
  }
  // A removed archive must not silently switch the human back to live activity.
  if(choice&&!rows.some(row=>row.path===choice)){
    const missing=document.createElement('option');missing.value=choice;missing.textContent='Selected run is no longer available';options.push(missing);
  }
  const optionKey=rows=>JSON.stringify([...rows].map(row=>[row.value,row.textContent,row.title]));
  if(optionKey($('records').options)!==optionKey(options))$('records').replaceChildren(...options);
  $('records').value=choice;
  const row=selectedRecord(), following=!choice;
  $('activity-mode').textContent=following?(active?'Watching current run':row?'Viewing most recent run':'No runs yet'):'Viewing earlier run';
  $('result').textContent=row?row.status:'';updateResume();
  const events=row?await api('events?record='+encodeURIComponent(row.path)):[];
  if(version!==generation || request!==activityRequest || choice!==$('records').value)return;
  const outcome=[...events].reverse().find(event=>event.event==='paused'||event.event==='stopped');
  $('result').textContent=row?[row.status,outcome?.reason,outcome?.calls!=null?`${outcome.calls} API calls`:null].filter(Boolean).join(' · '):'';
  const signature=JSON.stringify([row?.path,events]);
  if(signature!==activitySignature){activitySignature=signature;eventRows=events;renderEvents();}
}
async function resumeLatest() {
  if(active)return;
  const rows=await api('records'), latest=rows[0];
  if(!latest?.resumable)throw Error('The most recent run is not available to resume.');
  await api('start',{resume:latest.path});
}
$('records').onchange=task(records);
async function select(home) {
  if (configDirty() && !window.confirm('Discard unsaved configuration edits?')) return;
  await api('select',{home}); generation++;selected=home;currentRevision='';eventRows=[];recordRows=[];activitySignature=null;$('records').value='';lastConversation='';question=null;typedQuestion=null;
  draftRequest=null;$('message').value='';$('purpose').value='';renderEvents();await loadConfig();await records();refreshGraph();if(!hasConfig)tab('config');
}
$('open-form').onsubmit=task(()=>select($('home').value));
$('instances').onchange=task(()=>select($('instances').value));
$('initialize').onclick=task(async()=>{
  const text=await configEditor.text();await api('init',{text,digest:configDigest,purpose:$('purpose').disabled?null:$('purpose').value || null});
  await loadConfig();refreshGraph();notice('Instance inputs are ready.');
});
$('save-config').onclick=task(async()=>{
  const text=await configEditor.text();await api('config',{text,digest:configDigest});await loadConfig();notice('Configuration saved.');
});
$('reload-config').onclick=task(async()=>{if(!configDirty() || window.confirm('Discard unsaved configuration edits?')){$('purpose').value='';await loadConfig();}});
for(const mode of ['form','toml'])$('config-'+mode).onclick=task(()=>configEditor.switch(mode));
$('start').onclick=task(async()=>{if(configDirty())throw Error('Save or reload your configuration edits before starting.');await api('start',{});});
$('resume').onclick=task(resumeLatest);
$('stop').onclick=task(async()=>{await api('stop',{});notice('Pause requested. Waiting for the current request and its tools to finish.');});
$('message-form').onsubmit=task(async()=>{
  const text=$('message').value, pending=(await api('status')).pending;
  const target=draftRequest || pending?.id;
  if(pending && target===pending.id) await api('answer',{id:target,text});
  else await api('message',{text,reply_to:draftRequest});
  if($('message').value===text){$('message').value='';draftRequest=null;typedQuestion=null;}
  else notice('Sent. Your newer edits remain in the composer.');
});
$('message').addEventListener('input',()=>{
  if(!$('message').value){draftRequest=null;typedQuestion=null;}
  if(question && !draftRequest)draftRequest=question.id;
  if(question && draftRequest===question.id && typedQuestion!==question.id){typedQuestion=question.id;api('typing',{id:question.id}).catch(()=>{});}
});
$('message').addEventListener('keydown',event=>{if(event.key==='Enter'&&(event.ctrlKey||event.metaKey)){event.preventDefault();$('message-form').requestSubmit();}});
function describe(event) {
  if(event.tool) return event.tool.name;
  if(event.text) return event.text.slice(0,160);
  if(event.summary) return event.summary;
  if(event.reason) return event.reason;
  if(event.response) return `${event.response.status || 'response'} · ${event.response.usage?.total_tokens ?? '?'} tokens`;
  if(event.revision) return event.revision;
  if(event.result) return event.result.ok===false ? 'Tool failed' : 'Tool completed';
  return '';
}
function renderEvents() {
  const expanded=new Set([...$('events').querySelectorAll('details[open]')].map(node=>node.dataset.eventKey));
  const scroll=$('events').closest('.table-wrap'),position=scroll.scrollTop;
  $('events').replaceChildren();
  for(const event of eventRows.slice(-500).reverse()) {
    const row=document.createElement('tr');
    for(const text of [new Date(event.time*1000).toLocaleTimeString(),event.cycle ?? '—',event.event]){const td=document.createElement('td');td.textContent=text;row.append(td);}
    const td=document.createElement('td'), details=document.createElement('details'),summary=document.createElement('summary'),pre=document.createElement('pre');
    details.dataset.eventKey=JSON.stringify([event.time,event.event,event.call_id,event.tool?.call_id,event.call,event.cycle]);details.open=expanded.has(details.dataset.eventKey);
    summary.textContent=describe(event)||'Details';pre.textContent=JSON.stringify(event,null,2);details.append(summary,pre);td.append(details);row.append(td);$('events').append(row);
  }
  scroll.scrollTop=position;
}
function conversation(rows) {
  const signature=JSON.stringify(rows);if(signature===lastConversation)return;lastConversation=signature;
  const nearBottom=$('messages').scrollHeight-$('messages').scrollTop-$('messages').clientHeight<50;
  $('messages').replaceChildren();
  if(!rows.length){const empty=document.createElement('p');empty.className='muted empty-conversation';empty.textContent='Model messages and questions appear here. Tool calls appear in Activity.';$('messages').append(empty);}
  for(const message of rows){
    const bubble=document.createElement('div');bubble.className='bubble '+message.role;if(message.id)bubble.id='message-'+message.id;
    const heading=document.createElement('small');heading.textContent=(message.role==='model'?'Model':'You')+(message.kind?' · '+message.kind[0].toUpperCase()+message.kind.slice(1):message.status?' · '+message.status:'');bubble.append(heading);
    if(message.reply_to){const reference=document.createElement('button');reference.type='button';reference.className='reply-reference';const original=rows.find(item=>item.id===message.reply_to);reference.textContent=original?'Reply to: '+original.text.slice(0,64):'Reply to earlier message';reference.title=message.reply_to;reference.onclick=()=>document.getElementById('message-'+message.reply_to)?.scrollIntoView({block:'nearest'});bubble.append(reference);}
    bubble.append(document.createTextNode(message.text));$('messages').append(bubble);
  }
  if(nearBottom) $('messages').scrollTop=$('messages').scrollHeight;
}
let applyingSnapshot = false;
async function applySnapshot(value) {
  active=value.active;configControls();
  if(value.home!==selected){
    generation++;selected=value.home;currentRevision='';lastConversation='';
    recordRows=[];eventRows=[];activitySignature=null;$('records').value='';
    // Selection in another tab must not silently discard this tab's draft.
    if($('message').value)notice('The selected instance changed. Your draft remains; review its destination before sending.');
    draftRequest=null;question=null;typedQuestion=null;
    $('purpose').value='';await loadConfig();refreshGraph();if(!hasConfig)tab('config');
  } else if(value.configuration_revision!==loadedConfigRevision){
    hasConfig=value.inputs_ready;
    if(!configDirty())await loadConfig();
    else notice('Instance inputs changed on disk. Your configuration draft is preserved; reload before saving.');
  }
    active=value.active;selected=value.home;
    $('status').textContent=active?(value.pending?'Waiting for you':value.stopping?'Pausing…':'Running'):value.result?`${value.result.status} · ${value.result.reason}`:value.exit_code?'Host stopped · see Activity':'Idle';$('status').dataset.active=active;
    $('instance-title').textContent=selected.split('/').filter(Boolean).pop() || selected;$('instance-path').textContent=selected;
    $('home').placeholder=selected;
    $('workspace-instance').textContent=$('instance-title').textContent;$('workspace-instance').title=selected;
    $('conversation-target').textContent=$('instance-title').textContent;
    if(JSON.stringify([...$('instances').options].map(o=>o.value))!==JSON.stringify(value.homes)){$('instances').replaceChildren(...value.homes.map(home=>{const option=document.createElement('option');option.value=home;option.textContent=home;return option;}));}
    $('instances').value=selected;
    for(const id of ['instances']) $(id).disabled=active;
    updateResume();
    configControls();$('stop').disabled=!active||value.stopping;$('open-form').querySelector('button').disabled=active;
    $('mode').textContent=value.local?'Local mode · tools use your account.':'Separate-user mode · tools use the configured worker.';
    if(value.revision && value.revision!==currentRevision){currentRevision=value.revision;refreshGraph();}
    conversation(value.conversation);
    question=value.pending;$('request-context').hidden=!question;
    $('message').required=!question;$('send-input').textContent=question && (!draftRequest||draftRequest===question.id)?'Send reply':draftRequest?'Queue late reply':'Queue message';$('waiting').textContent=question?'●':'';
    $('layout').classList.toggle('has-question',Boolean(question));$('toggle-conversation').title=question?'Question waiting · Open Conversation':'Toggle Conversation sidebar';
    $('toggle-conversation').setAttribute('aria-label',($('toggle-conversation').getAttribute('aria-expanded')==='true'?'Collapse':'Expand')+' Conversation sidebar'+(question?' · Question waiting':''));
    if(question)$('question-label').textContent=question.question;
    await records();
}
const stream=new EventSource(new URL('api/stream',base));
stream.onopen=()=>{$('connection-status').textContent='Connected';};
stream.onerror=()=>{$('connection-status').textContent='Reconnecting…';};
let pendingSnapshot=null;
stream.addEventListener('snapshot',event=>{
  // Coalesce bursts instead of building an unbounded rendering queue.
  pendingSnapshot=JSON.parse(event.data);
  if(applyingSnapshot)return;
  applyingSnapshot=true;
  (async()=>{
    try{while(pendingSnapshot){
      const value=pendingSnapshot;pendingSnapshot=null;
      try{await applySnapshot(value);}catch(error){notice('Update: '+error.message);}
    }}finally{applyingSnapshot=false;}
  })();
});
window.addEventListener('pagehide',()=>stream.close());


// Layout preferences belong to the human interface, never to model context.
const layoutPreferences={left:240,right:380,leftClosed:null,rightClosed:null};
try {
  const saved=JSON.parse(localStorage.getItem('bootstrap-panel-layout') || '{}');
  for(const side of ['left','right']) if(Number.isFinite(saved[side])) layoutPreferences[side]=saved[side];
  for(const key of ['leftClosed','rightClosed']) if(typeof saved[key]==='boolean') layoutPreferences[key]=saved[key];
} catch (_) { /* Storage can be disabled by browser policy. */ }
function rememberLayout(){try{localStorage.setItem('bootstrap-panel-layout',JSON.stringify(layoutPreferences));}catch(_){}}
function arrangeColumns(){
  const root=$('layout'),width=root.clientWidth;
  let leftClosed=layoutPreferences.leftClosed ?? width<1100;
  let rightClosed=layoutPreferences.rightClosed ?? width<760;
  let left=Math.max(200,Math.min(500,layoutPreferences.left)),right=Math.max(280,Math.min(700,layoutPreferences.right));
  if(width<=700&&!leftClosed&&!rightClosed) leftClosed=true;
  if(width>700){
    if(!leftClosed&&!rightClosed&&width-left-right-12<360) leftClosed=true;
    if(!rightClosed) right=Math.max(280,Math.min(right,width-(leftClosed?36:left)-12-360));
    if(!leftClosed) left=Math.max(200,Math.min(left,width-(rightClosed?36:right)-12-360));
  }
  root.style.setProperty('--instance-width',(leftClosed?36:left)+'px');
  root.style.setProperty('--conversation-width',(rightClosed?36:right)+'px');
  root.classList.toggle('instances-collapsed',leftClosed);root.classList.toggle('conversation-collapsed',rightClosed);
  for(const [side,closed,size] of [['left',leftClosed,left],['right',rightClosed,right]]){
    const name=side==='left'?'instances':'conversation',pane=$(side==='left'?'instance-sidebar':'conversation-sidebar');
    pane.classList.toggle('is-collapsed',closed);
    const button=$('toggle-'+name);button.textContent=side==='left'?(closed?'›':'‹'):(closed?'‹':'›');button.setAttribute('aria-expanded',String(!closed));button.setAttribute('aria-label',(closed?'Expand ':'Collapse ')+(side==='left'?'Instance':'Conversation')+' sidebar');
    const divider=$(side==='left'?'instance-divider':'conversation-divider');divider.setAttribute('aria-valuenow',closed?36:Math.round(size));divider.setAttribute('aria-valuemin',closed?36:side==='left'?200:280);
    const otherSize=side==='left'?(rightClosed?36:right):(leftClosed?36:left);divider.setAttribute('aria-valuemax',Math.max(side==='left'?200:280,Math.min(side==='left'?500:700,width-otherSize-372)));divider.tabIndex=width<=700?-1:0;divider.setAttribute('aria-disabled',String(width<=700));
  }
}
function toggleSidebar(side){
  const left=side==='left',closed=$('layout').classList.contains(left?'instances-collapsed':'conversation-collapsed');
  layoutPreferences[side+'Closed']=!closed;
  const desired=Math.max(left?200:280,Math.min(left?500:700,layoutPreferences[side]));
  const other=$(left?'conversation-sidebar':'instance-sidebar').getBoundingClientRect().width;
  if(closed&&(window.innerWidth<=700||window.innerWidth<desired+other+372))layoutPreferences[(left?'right':'left')+'Closed']=true;
  rememberLayout();arrangeColumns();
}
$('toggle-instances').onclick=()=>toggleSidebar('left');
$('toggle-conversation').onclick=()=>toggleSidebar('right');
for(const [id,side] of [['instance-divider','left'],['conversation-divider','right']]){
  const handle=$(id);let dragging=false;
  function change(width){
    if(window.innerWidth<=700)return;
    const other=side==='left'?$('conversation-sidebar'):$('instance-sidebar');
    const max=Math.min(side==='left'?500:700,$('layout').clientWidth-other.getBoundingClientRect().width-372);
    layoutPreferences[side]=Math.max(side==='left'?200:280,Math.min(max,width));layoutPreferences[side+'Closed']=false;arrangeColumns();
  }
  handle.addEventListener('pointerdown',event=>{if(window.innerWidth<=700)return;dragging=true;handle.setPointerCapture(event.pointerId);$('layout').classList.add('resizing');event.preventDefault();});
  handle.addEventListener('pointermove',event=>{if(dragging){const bounds=$('layout').getBoundingClientRect();change(side==='left'?event.clientX-bounds.left:bounds.right-event.clientX);}});
  for(const name of ['pointerup','pointercancel'])handle.addEventListener(name,()=>{dragging=false;$('layout').classList.remove('resizing');rememberLayout();});
  handle.addEventListener('keydown',event=>{
    const width=$(side==='left'?'instance-sidebar':'conversation-sidebar').getBoundingClientRect().width;
    if(event.key==='ArrowLeft')change(width+(side==='left'?-20:20));
    else if(event.key==='ArrowRight')change(width+(side==='left'?20:-20));
    else if(event.key==='Home')change(side==='left'?200:280);
    else if(event.key==='End')change(side==='left'?500:700);else return;
    event.preventDefault();rememberLayout();
  });
}
window.addEventListener('resize',arrangeColumns);arrangeColumns();

let columnStorage;try{columnStorage=window.localStorage;}catch(_){columnStorage={getItem:()=>null,setItem:()=>{}};}
const activityTable=new BootstrapActivityTable.ActivityTable($('activity-table'),columnStorage);
