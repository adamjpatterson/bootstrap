'use strict';
const base = new URL('./', window.location.href);
const token = base.pathname.split('/').filter(Boolean)[0];
const $ = id => document.getElementById(id);
let selected = null, currentRevision = '', configDigest = '', active = false;
let recordRows = [], activityRequest = 0, activitySignature = null, eventRows = [], question = null, typedQuestion = null, lastConversation = '';
let configPending=0,configLoadTicket=0;
let generation = 0, savedConfig = '', hasConfig = false, draftRequest = null, configInfo = null, loadedConfigRevision = '';
const configEditor=new ConfigurationEditor(api,configControls);
const viewerFilters=new Map(),viewerText=new Map();let viewerRequest='',viewerHome='';
function configDirty(){return configEditor.formDirty || $('config-text').value!==savedConfig || Boolean(configInfo?.purpose_available && $('purpose').value);}
function notice(text) { $('notice').textContent = text; $('notice').hidden = !text; }
async function api(path, data, home=selected) {
  const options = data === undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json','X-Bootstrap-Token':token},body:JSON.stringify(data)};
  if(home&&!path.startsWith('status')){options.headers={...options.headers,'X-Bootstrap-Instance':encodeURIComponent(home)};}
  const response = await fetch(new URL('api/' + path, base), options);
  const value = await response.json();
  if (!response.ok) throw Error(value.error || 'Request failed');
  return value;
}
function task(fn) { return async event => { if(event) event.preventDefault(); try { notice(''); await fn(); } catch(error) {notice(error.message);} }; }
function tab(name) {
  if(!selected)name='welcome';
  document.querySelectorAll('.tab').forEach(node => node.hidden = node.id !== name);
  document.querySelectorAll('.workspace-heading nav button').forEach(node => node.setAttribute('aria-pressed',node.dataset.tab === name));
}
document.querySelectorAll('.workspace-heading nav button').forEach(node => node.onclick = () => tab(node.dataset.tab));
function viewerId(){
  // getRandomValues also works on HTTP connections outside localhost.
  return Array.from(crypto.getRandomValues(new Uint8Array(16)),value=>value.toString(16).padStart(2,'0')).join('');
}
function refreshGraph() {
  viewerRequest=viewerId();viewerHome=selected;
  if (!hasConfig) {
    $('graph-frame').srcdoc='<p style="font:16px system-ui;padding:32px;color:#617188">Open an existing instance, or initialize this directory to view its starting graph.</p>';
    return;
  }
  $('graph-frame').removeAttribute('srcdoc');
  const url=new URL('api/graph?viewer_id='+encodeURIComponent(viewerRequest)+'&home='+encodeURIComponent(selected),base);
  const filters=new URLSearchParams({text:viewerText.get(selected)||'name'});for(const type of viewerFilters.get(selected)||[])filters.append('hide',type);url.hash=filters.toString();
  $('graph-frame').src=url;

}
window.addEventListener('message',event=>{
  const value=event.data;
  if(viewerHome!==selected || event.source!==$('graph-frame').contentWindow || value?.type!=='ttl-explorer:filters' || value.viewerId!==viewerRequest)return;
  if(!Array.isArray(value.hiddenTypes)||value.hiddenTypes.length>512||!value.hiddenTypes.every(type=>typeof type==='string'&&type.length<=4096))return;
  viewerFilters.set(selected,[...value.hiddenTypes]);
  if(['name','label','both'].includes(value.nodeText))viewerText.set(selected,value.nodeText);
});
function configControls(){
  const locked=active||configEditor.busy||configPending>0;
  for(const id of ['browse-instance','new-instance'])$(id).disabled=locked||!directoryTree.selectedPath;
  configEditor.lock(locked);
  $('instances').disabled=locked;
  $('initialize').disabled=locked||!selected||!configInfo||configInfo.ready;
  $('initialize').title=configInfo?.ready?'This instance already has its required inputs.':'Create missing starting inputs using the reviewed settings.';
  $('save-config').hidden=!configInfo?.exists;$('save-config').disabled=locked;
  $('reload-config').disabled=locked||!selected;$('purpose').disabled=locked||!configInfo?.purpose_available;
}
async function configurationTask(fn){
  configPending++;configControls();updateResume();
  try{return await fn();}finally{configPending--;configControls();updateResume();}
}
async function loadConfig() {
  if(!selected){configLoadTicket++;configInfo=null;hasConfig=false;loadedConfigRevision='';return false;}
  const version=generation,ticket=++configLoadTicket,editVersion=configEditor.version,
        original=$('config-text').value,purpose=$('purpose').value;
  return configurationTask(async()=>{
    const value=await api('config');if(version!==generation||ticket!==configLoadTicket)return false;
    // Readiness is server state, independent of unsaved form edits.
    hasConfig=value.ready;
    if(hasConfig && $('graph-frame').hasAttribute('srcdoc'))refreshGraph();
    if(configEditor.version!==editVersion||$('config-text').value!==original||$('purpose').value!==purpose){
      notice('Configuration changed while loading. Your current draft was preserved; reload when ready.');return false;
    }
    configInfo=value;loadedConfigRevision=value.revision;configDigest=value.digest;
    savedConfig=value.draft_text;configEditor.load(value);
    $('setup-summary').textContent=value.ready?'This instance is initialized. You can edit settings below; choose Save configuration to apply them.':'Initialize creates missing inputs. Existing files and active graph state are preserved.';
    $('input-files').replaceChildren(...value.inventory.map(item=>{const row=document.createElement('li');row.textContent=item.name+' · '+item.status;return row;}));
    if(!value.purpose_available)$('purpose').value=value.starting_purpose??'';
    $('purpose').placeholder=value.purpose_available?'What would you like this instance to investigate?':'Starting purpose unavailable';
    $('purpose-help').textContent=value.purpose_available?'Optional. Sets the purpose in the new starting graph.':value.starting_purpose!=null?'Saved in initial-graph.ttl. The model’s current purpose may differ.':'The starting purpose could not be loaded from initial-graph.ttl.';
    return true;
  });
}
function selectedRecord() {
  return recordRows.find(row=>row.path===$('records').value) || (!$('records').value?recordRows[0]:null);
}
function updateResume() {
  const row=recordRows[0];
  $('start').disabled=active || configPending>0 || !hasConfig;
  $('resume').disabled=active || configPending>0 || !hasConfig || !row?.resumable;
  $('resume-help').hidden=$('start').disabled || $('resume').disabled;
}
async function records() {
  if(!selected){recordRows=[];eventRows=[];renderEvents();updateResume();return;}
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
  if(active||configPending)return;
  if(configDirty())throw Error('Save or reload your configuration edits before resuming.');
  const home=selected,version=generation;
  const rows=await api('records',undefined,home), latest=rows[0];
  if(home!==selected||version!==generation)throw Error('The selected instance changed; review its run controls.');
  if(configDirty())throw Error('Save or reload your configuration edits before resuming.');
  if(!latest?.resumable)throw Error('The most recent run is not available to resume.');
  await api('start',{resume:latest.path},home);
}
$('records').onchange=task(records);
async function select(home) {
  if(configDirty()&&!window.confirm('Discard unsaved configuration edits?'))return;
  return configurationTask(async()=>{
    await api('select',{home});
    const value=await api('status');
    // Discard was approved for this selection, but keep a newly typed message.
    configEditor.formDirty=false;configEditor.changedFields.clear();configEditor.version++;
    $('config-text').value=savedConfig;$('purpose').value='';loadedConfigRevision='';
    await applySnapshot(value);
  });
}
$('instances').onchange=task(()=>{if($('instances').value)return select($('instances').value);});
async function saveConfiguration(initializing){
  const home=selected,version=generation,digest=configDigest,
        purpose=$('purpose').disabled?null:$('purpose').value||null;
  return configurationTask(async()=>{
    const text=await configEditor.text();
    if(home!==selected||version!==generation)throw Error('The selected instance changed; the current configuration was preserved.');
    await api(initializing?'init':'config',{text,digest,...(initializing?{purpose}:{})},home);
    if(home!==selected||version!==generation)return;
    if(await loadConfig()){
      if(initializing)refreshGraph();
      notice(initializing?'Instance inputs are ready.':'Configuration saved.');
    }
  });
}
$('initialize').onclick=task(()=>saveConfiguration(true));
$('save-config').onclick=task(()=>saveConfiguration(false));
$('reload-config').onclick=task(async()=>{if(!configDirty() || window.confirm('Discard unsaved configuration edits?')){$('purpose').value='';await loadConfig();}});
for(const mode of ['form','toml'])$('config-'+mode).onclick=task(()=>configEditor.switch(mode));
$('start').onclick=task(async()=>{if(configDirty())throw Error('Save or reload your configuration edits before starting.');await api('start',{});});
$('resume').onclick=task(resumeLatest);
$('stop').onclick=task(async()=>{await api('stop',{});notice('Pause requested. Waiting for the current request and its tools to finish.');});
$('message-form').onsubmit=task(async()=>{
  const text=$('message').value,home=selected,version=generation,status=await api('status');
  if(home!==selected||version!==generation||status.home!==home)throw Error('The selected instance changed. Your message draft was preserved; review its destination.');
  const pending=status.pending;
  const target=draftRequest || pending?.id;
  if(pending && target===pending.id) await api('answer',{id:target,text},home);
  else await api('message',{text,reply_to:draftRequest},home);
  if(home!==selected||version!==generation)return;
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
  if(event.warning) return event.warning;
  if(event.reason) return event.reason;
  if(event.event==='api_error')return [event.status_code,event.error_code||event.error_type,event.error_message?.slice(0,160)].filter(value=>value!==undefined&&value!==null&&value!=='').join(' · ');
  if(event.event==='api_request') {
    const parts=[`Call ${event.call}`,event.request?.model||'model'];
    if(Number.isFinite(event.input_bytes)&&event.input_bytes>=0)parts.push(`${event.input_bytes.toLocaleString()} input bytes`);
    return parts.join(' · ');
  }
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
  active=value.active;configControls();let appliedGeneration=generation;
  if(!treeStarted){treeStarted=true;directoryTree.start(value).catch(()=>{});}
  if(value.home!==selected){
    const entering=!selected;
    generation++;appliedGeneration=generation;selected=value.home;currentRevision='';lastConversation='';
    recordRows=[];eventRows=[];activitySignature=null;$('records').value='';
    // Selection in another tab must not silently discard this tab's draft.
    if($('message').value)notice('The selected instance changed. Your draft remains; review its destination before sending.');
    draftRequest=null;question=null;typedQuestion=null;
    $('purpose').value='';await loadConfig();refreshGraph();if(entering||!hasConfig)tab(hasConfig?'graph':'config');
  } else if(selected && value.configuration_revision!==loadedConfigRevision){
    hasConfig=value.inputs_ready;
    if(!configDirty())await loadConfig();
    else notice('Instance inputs changed on disk. Your configuration draft is preserved; reload before saving.');
  }
    if(appliedGeneration!==generation||value.home!==selected)return;
    active=value.active;
    $('status').textContent=active?(value.pending?'Waiting for you':value.stopping?'Pausing…':'Running'):value.result?`${value.result.status} · ${value.result.reason}`:value.exit_code?'Host stopped · see Activity':'Idle';$('status').dataset.active=active;
    $('instance-title').textContent=selected?selected.split('/').filter(Boolean).pop() || selected:'No instance selected';$('instance-path').textContent=selected?'Current: '+selected:'';$('instance-path').title=selected||'';
    $('workspace-instance').textContent=$('instance-title').textContent;$('workspace-instance').title=selected||'';
    $('conversation-target').textContent=$('instance-title').textContent;
    const recent=recentInstances(value.homes,selected);
    if(JSON.stringify([...$('instances').options].map(o=>o.value))!==JSON.stringify(['',...recent])){
      const placeholder=document.createElement('option');placeholder.value='';placeholder.textContent='Choose an instance…';
      $('instances').replaceChildren(placeholder,...recent.map(home=>{const option=document.createElement('option');option.value=home;option.textContent=home;return option;}));
    }
    $('instances').value=selected||'';
    $('message').disabled=!selected;$('send-input').disabled=!selected;
    if(!selected)tab('welcome');
    updateResume();
    configControls();$('stop').disabled=!active||value.stopping;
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
let stream=null,pendingSnapshot=null;
function connectUpdates(){
  stream?.close();$('connection-status').textContent='Connecting…';const source=new EventSource(new URL('api/stream',base));stream=source;
  source.onopen=()=>{if(stream===source)$('connection-status').textContent='Connected';};
  source.onerror=()=>{if(stream===source)$('connection-status').textContent='Reconnecting…';};
  source.addEventListener('snapshot',event=>{
  if(stream!==source)return;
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
}
connectUpdates();
window.addEventListener('pagehide',()=>{stream?.close();stream=null;pendingSnapshot=null;});
window.addEventListener('pageshow',event=>{if(event.persisted)connectUpdates();});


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


// Recent paths are browser preferences, never model context or instance state.
function recentInstances(open, current){
  let saved=[];try{saved=JSON.parse(localStorage.getItem('bootstrap-recent-instances')||'[]');}catch(_){}
  if(!Array.isArray(saved))saved=[];
  const paths=[...new Set([current,...open,...saved].filter(path=>typeof path==='string'&&path.length>0&&path.length<=8192))].slice(0,30);
  try{localStorage.setItem('bootstrap-recent-instances',JSON.stringify(paths));}catch(_){}
  return paths;
}
let treeStorage;try{treeStorage=window.localStorage;}catch(_){}
let treeStarted=false;
const directoryTree=new BootstrapDirectoryTree.DirectoryTree($('directory-tree'),
  path=>api('directories?path='+encodeURIComponent(path)),
  path=>{
    $('tree-selection').textContent=path?'Selected: '+path:'Select a folder.';
    $('tree-selection').title=path||'';
    $('tree-root-path').textContent=directoryTree.root?.path?'Root: '+directoryTree.root.path:'';
    $('tree-root-path').title=directoryTree.root?.path||'';
    configControls();
  },treeStorage);
let directoryMode='root',directoryTicket=0,directoryEditVersion=0;
$('directory-path').addEventListener('input',()=>directoryEditVersion++);
async function browseDirectory(path){
  const ticket=++directoryTicket,editVersion=directoryEditVersion;
  try{
    const value=await api('directories'+(path?'?path='+encodeURIComponent(path):''));
    if(ticket!==directoryTicket||editVersion!==directoryEditVersion||!$('directory-picker').open)return;
    $('directory-path').value=value.path;
    $('directory-error').hidden=true;
    $('directory-list').replaceChildren(...value.directories.map(entry=>{
      const item=document.createElement('li'),button=document.createElement('button');
      button.type='button';button.textContent=entry.name;button.onclick=()=>browseDirectory(entry.path);item.append(button);return item;
    }));
    $('directory-up').disabled=value.path===value.parent;$('directory-up').onclick=()=>browseDirectory(value.parent);
    const root=document.createElement('button');root.type='button';root.textContent='/';root.onclick=()=>browseDirectory('/');
    const crumbs=[root];let prefix='';
    for(const part of value.path.split('/').filter(Boolean)){
      prefix+='/'+part;const target=prefix,button=document.createElement('button');button.type='button';button.textContent=part;button.onclick=()=>browseDirectory(target);crumbs.push(button);
    }
    $('directory-crumbs').replaceChildren(...crumbs);
    $('directory-note').textContent=value.truncated?'Showing the first 1,000 folders. Enter a path to reach another folder.':value.directories.length?'':'No subdirectories.';
  }catch(error){if(ticket===directoryTicket&&editVersion===directoryEditVersion&&$('directory-picker').open){$('directory-error').textContent=error.message;$('directory-error').hidden=false;}}
}
function directoryPicker(mode){
  directoryMode=mode;
  $('directory-title').textContent=mode==='new'?'New instance':'Choose root';
  $('directory-description').textContent=mode==='new'?'Choose a name for a new directory inside the selected folder.':'Browse directories on the Host.';
  $('directory-path-label').textContent=mode==='new'?'Parent directory':'Directory path';
  $('directory-name-row').hidden=mode!=='new';$('directory-name').required=mode==='new';
  $('directory-choose').textContent=mode==='new'?'Create directory':'Use this root';
  $('directory-name').value='';$('directory-error').hidden=true;
  const path=directoryTree.selectedPath||directoryTree.root?.path;
  $('directory-path').value=path||'';$('directory-path').readOnly=mode==='new';
  for(const id of ['directory-go','directory-crumbs','directory-up','directory-list','directory-note'])$(id).hidden=mode==='new';
  $('directory-picker').showModal();
  if(mode==='root')browseDirectory(directoryTree.root?.path);
  else $('directory-name').focus();
}
$('browse-instance').onclick=task(()=>select(directoryTree.selectedPath));
$('new-instance').onclick=()=>directoryPicker('new');
$('choose-root').onclick=()=>directoryPicker('root');
$('refresh-tree').onclick=()=>directoryTree.refresh();
$('directory-go').onclick=()=>browseDirectory($('directory-path').value);
$('directory-path').onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();if(directoryMode==='root')browseDirectory($('directory-path').value);}};
$('directory-cancel').onclick=()=>{$('directory-picker').close();directoryTicket++;};
$('directory-form').onsubmit=async event=>{
  event.preventDefault();$('directory-choose').disabled=true;
  try{
    if(directoryMode==='new'){
      if(configDirty()&&!window.confirm('Discard unsaved configuration edits?'))return;
      await api('create',{parent:$('directory-path').value,name:$('directory-name').value});
      configEditor.formDirty=false;configEditor.changedFields.clear();configEditor.version++;
      $('config-text').value=savedConfig;$('purpose').value='';loadedConfigRevision='';
      const value=await api('status');await applySnapshot(value);tab('config');
      await directoryTree.refresh();
      const child=directoryTree.selection?.children.find(node=>node.path===value.home);
      if(child)directoryTree.select(child);
    }else await directoryTree.setRoot($('directory-path').value);
    $('directory-picker').close();directoryTicket++;
  }catch(error){$('directory-error').textContent=error.message;$('directory-error').hidden=false;}
  finally{$('directory-choose').disabled=false;}
};
