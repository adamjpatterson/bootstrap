'use strict';
const base = new URL('./', window.location.href);
const token = base.pathname.split('/').filter(Boolean)[0];
const $ = id => document.getElementById(id);
let cursor = 0, selected = '', currentRevision = '', configDigest = '', active = false;
let live = true, eventRows = [], question = null, typedQuestion = null, lastConversation = '';
let generation = 0, savedConfig = '', hasConfig = false, draftRequest = null;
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
  if (!hasConfig) {
    $('graph-frame').srcdoc='<p style="font:16px system-ui;padding:32px;color:#617188">Open an existing instance, or initialize this directory to view its starting graph.</p>';
    return;
  }
  $('graph-frame').removeAttribute('srcdoc');
  $('graph-frame').src = new URL('api/graph?t=' + Date.now(),base);
}
async function loadConfig() { const value = await api('config'); $('config-text').value = value.text; savedConfig=value.text; hasConfig=Boolean(value.text); configDigest=value.digest; }
async function records() {
  const prior = $('records').value;
  const rows = await api('records'); $('records').replaceChildren();
  for (const row of rows) {const opt=document.createElement('option');opt.value=row.path;opt.textContent=row.name + (row.resumable?' · paused':'');opt.dataset.paused=row.resumable;$('records').append(opt);}
  if(rows.some(row=>row.path===prior)) $('records').value=prior;
  updateResume();
}
function updateResume() { const opt=$('records').selectedOptions[0];$('resume').disabled=active || !opt || opt.dataset.paused!=='true'; }
$('records').onchange=updateResume;
async function select(home) {
  if ($('config-text').value !== savedConfig && !window.confirm('Discard unsaved configuration edits?')) return;
  await api('select',{home}); generation++; cursor=0;selected=home;currentRevision='';eventRows=[];lastConversation='';question=null;typedQuestion=null;
  draftRequest=null;$('message').value='';renderEvents();await loadConfig();await records();refreshGraph();
}
$('open-form').onsubmit=task(()=>select($('home').value));
$('instances').onchange=task(()=>select($('instances').value));
$('initialize').onclick=task(async()=>{await api('init',{purpose:$('purpose').value || null});await loadConfig();refreshGraph();notice('Starting inputs are ready. Review Configuration before starting.');});
$('save-config').onclick=task(async()=>{const text=$('config-text').value;const saved=await api('config',{text,digest:configDigest});configDigest=saved.digest;savedConfig=text;notice('Configuration saved.');});
$('reload-config').onclick=task(async()=>{if($('config-text').value===savedConfig || window.confirm('Discard unsaved configuration edits?')) await loadConfig();});
$('start').onclick=task(async()=>{if($('config-text').value!==savedConfig) throw Error('Save or reload your configuration edits before starting.');await api('start',{});});
$('resume').onclick=task(async()=>{await api('start',{resume:$('records').value});});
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
$('load-record').onclick=task(async()=>{if(!$('records').value) return;eventRows=await api('events?record='+encodeURIComponent($('records').value));live=false;$('activity-mode').textContent='Saved events · latest 500';renderEvents();});
$('live-events').onclick=()=>{live=true;cursor=0;eventRows=[];$('activity-mode').textContent='Live events';};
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
async function poll() {
  const version=generation;
  try {
    const value=await api('status?after='+cursor);if(version!==generation)return;
    const wasActive=active;active=value.active;selected=value.home;
    $('status').textContent=active?(value.pending?'Waiting for you':value.stopping?'Pausing…':'Running'):value.result?`${value.result.status} · ${value.result.reason}`:value.exit_code?'Host stopped · see Activity':'Idle';$('status').dataset.active=active;
    $('instance-title').textContent=selected.split('/').filter(Boolean).pop() || selected;$('instance-path').textContent=selected;
    $('home').placeholder=selected;
    $('workspace-instance').textContent=$('instance-title').textContent;$('workspace-instance').title=selected;
    $('conversation-target').textContent=$('instance-title').textContent;
    if(JSON.stringify([...$('instances').options].map(o=>o.value))!==JSON.stringify(value.homes)){$('instances').replaceChildren(...value.homes.map(home=>{const option=document.createElement('option');option.value=home;option.textContent=home;return option;}));}
    $('instances').value=selected;
    for(const id of ['start','initialize','save-config','reload-config','instances']) $(id).disabled=active;
    $('config-text').readOnly=active;$('stop').disabled=!active||value.stopping;$('open-form').querySelector('button').disabled=active;
    $('mode').textContent=value.local?'Local mode · tools use your account.':'Separate-user mode · tools use the configured worker.';
    if(value.events.length && live){eventRows.push(...value.events);eventRows=eventRows.slice(-1000);renderEvents();}cursor=value.sequence;
    if(value.revision && value.revision!==currentRevision){currentRevision=value.revision;refreshGraph();}
    conversation(value.conversation);
    question=value.pending;$('request-context').hidden=!question;
    $('message').required=!question;$('send-input').textContent=question && (!draftRequest||draftRequest===question.id)?'Send reply':draftRequest?'Queue late reply':'Queue message';$('waiting').textContent=question?'●':'';
    $('layout').classList.toggle('has-question',Boolean(question));$('toggle-conversation').title=question?'Question waiting · Open Conversation':'Toggle Conversation sidebar';
    $('toggle-conversation').setAttribute('aria-label',($('toggle-conversation').getAttribute('aria-expanded')==='true'?'Collapse':'Expand')+' Conversation sidebar'+(question?' · Question waiting':''));
    if(question)$('question-label').textContent=question.question;
    $('result').textContent=value.result?`${value.result.status}: ${value.result.reason} · ${value.result.calls} API calls`:'';
    if(wasActive&&!active) await records();updateResume();
  } catch(error){notice('Connection: '+error.message);}
  finally {setTimeout(poll,1000);}
}
(async()=>{try{const value=await api('status');selected=value.home;await loadConfig();await records();refreshGraph();}catch(error){notice(error.message);}poll();})();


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
