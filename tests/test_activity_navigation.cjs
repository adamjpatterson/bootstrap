const test=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../src/bootstrap_graph/web_assets/app.js'),'utf8');
function setup(){
 const elements=new Map();
 const $=id=>{if(!elements.has(id))elements.set(id,{value:'',hidden:false,disabled:false,textContent:'',options:[],replaceChildren(...rows){this.options=rows;},append(row){this.options.push(row);}});return elements.get(id);};
 const context=vm.createContext({$,document:{createElement:()=>({})},Date,Number,JSON,encodeURIComponent,
  dirty:false,configDirty:()=>context.dirty,generation:0,activityRequest:0,recordRows:[],activitySignature:null,eventRows:[],active:false,hasConfig:true,configPending:0,selected:'fixture',requests:[],
  renderEvents(){context.rendered=context.eventRows;},task:fn=>fn,
  async api(route,data){if(route==='records')return context.rows;if(route==='start'){context.requests.push(data);return {};}return context.events[decodeURIComponent(route.split('=')[1])];},rows:[],events:{}});
 vm.runInContext(source.slice(source.indexOf('function selectedRecord()'),source.indexOf('async function select(home)')),context);
 return {context,$,refresh:()=>vm.runInContext('records()',context)};
}
const run=(path,status='stopped',resumable=false)=>({path,name:path,created_at:1797800000,status,resumable});
test('idle loads the most recent journal automatically and selection loads history',async()=>{
 const {context:c,$,refresh}=setup();c.rows=[run('new'),run('old')];c.events={new:[{event:'new'}],old:[{event:'old'}]};
 await refresh();assert.equal(c.rendered[0].event,'new');assert.equal($('activity-mode').textContent,'Viewing most recent run');
 const option=$('records').options[0];await refresh();assert.equal($('records').options[0],option);
 assert.equal($('records').options[0].textContent,'Current run');assert.match($('records').options[1].textContent,/stopped/);
 $('records').value='old';await $('records').onchange();assert.equal(c.rendered[0].event,'old');assert.equal($('activity-mode').textContent,'Viewing earlier run');
 c.active=true;c.rows.unshift(run('running','running'));c.events.running=[{event:'running'}];await refresh();
 assert.equal($('records').value,'old');assert.equal(c.rendered[0].event,'old');
 $('records').value='';await refresh();assert.equal(c.rendered[0].event,'running');assert.equal($('activity-mode').textContent,'Watching current run');
});
test('footer controls follow instance state, independently of historical selection',async()=>{
 const {context:c,$,refresh}=setup();c.rows=[run('pause','paused',true),run('done')];c.events={pause:[],done:[]};
 await refresh();assert.equal($('resume').disabled,false);assert.equal($('start').disabled,false);assert.equal($('resume-help').hidden,false);
 $('records').value='done';await refresh();assert.equal($('resume').disabled,false);
 await vm.runInContext('resumeLatest()',c);assert.equal(c.requests[0].resume,'pause');
 c.active=true;await refresh();assert.equal($('resume').disabled,true);assert.equal($('start').disabled,true);assert.equal($('resume-help').hidden,true);
 c.active=false;c.rows=[run('done'),run('pause','paused',true)];$('records').value='pause';await refresh();assert.equal($('resume').disabled,true);
 await assert.rejects(vm.runInContext('resumeLatest()',c),/most recent run/);
 c.hasConfig=false;await refresh();assert.equal($('start').disabled,true);
});
test('no journals is empty; removed historical selection stays explicit',async()=>{
 const {context:c,$,refresh}=setup();await refresh();assert.equal($('activity-mode').textContent,'No runs yet');assert.equal(c.rendered.length,0);
 $('records').value='removed';await refresh();assert.equal($('records').value,'removed');assert.match($('records').options[1].textContent,/no longer available/);assert.equal($('resume').disabled,true);
});
test('a slow historical response cannot overwrite a newer selection or another instance',async()=>{
 const {context:c,$,refresh}=setup();c.rows=[run('a'),run('b')];c.events={a:[{event:'a'}],b:[{event:'b'}]};
 let release;const api=c.api;c.api=route=>route.includes('=a')?new Promise(resolve=>{release=resolve;}):api(route);
 const first=refresh();await new Promise(resolve=>setImmediate(resolve));$('records').value='b';await refresh();release([{event:'stale'}]);await first;assert.equal(c.rendered[0].event,'b');
 c.api=()=>new Promise(resolve=>{release=resolve;});const second=refresh();c.generation++;release([]);await second;assert.equal(c.rendered[0].event,'b');
});

test('resume requires unsaved configuration edits to be resolved',async()=>{
 const {context:c}=setup();c.rows=[run('pause','paused',true)];c.dirty=true;
 await assert.rejects(vm.runInContext('resumeLatest()',c),/Save or reload/);
 assert.equal(c.requests.length,0);
});
test('configuration edits made while resume loads records prevent the start request',async()=>{
 const {context:c}=setup();let release;
 const api=c.api;c.api=(route,data)=>route==='records'?new Promise(resolve=>release=resolve):api(route,data);
 const pending=vm.runInContext('resumeLatest()',c);c.dirty=true;release([run('pause','paused',true)]);
 await assert.rejects(pending,/Save or reload/);assert.equal(c.requests.length,0);
});
