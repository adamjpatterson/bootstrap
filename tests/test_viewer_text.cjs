const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const root=path.join(__dirname,'../src/bootstrap_graph/web_assets');
const viewer=fs.readFileSync(path.join(root,'viewer.html'),'utf8');
const app=fs.readFileSync(path.join(root,'app.js'),'utf8');
test('node text defaults to names and respects explicit view URL choices',()=>{
 const init=viewer.slice(viewer.indexOf('const params=new URLSearchParams(location.hash.slice(1));'),viewer.indexOf('const nodeId=Number(params.get'));
 for(const [hash,expected] of [['','name'],['#text=both','both'],['#text=label','label'],['#text=name','name'],['#text=invalid','name']]){
  const context=vm.createContext({URLSearchParams,location:{hash}});vm.runInContext(init,context);
  assert.equal(vm.runInContext('initial.nodeText',context),expected);
 }
 const select={value:'name'},context=vm.createContext({$:()=>select});
 vm.runInContext(viewer.match(/function nodeLines[^\n]+/)[0],context);
 assert.deepEqual(Array.from(vm.runInContext("nodeLines({name:'q:Purpose',label:'Developing inquiry'})",context)),['q:Purpose']);
 select.value='both';assert.deepEqual(Array.from(vm.runInContext("nodeLines({name:'q:Purpose',label:'Developing inquiry'})",context)),['q:Purpose','Developing inquiry']);
});
test('a chosen text mode survives graph refreshes and remains scoped to its instance',()=>{
 let onMessage;const frame={contentWindow:{},removeAttribute(){}};
 const context=vm.createContext({URL,URLSearchParams,selected:'A',viewerHome:'',viewerRequest:'',hasConfig:true,
  viewerFilters:new Map(),viewerText:new Map(),viewerId:()=> 'request',base:new URL('http://localhost/token/'),$:()=>frame,
  window:{addEventListener:(_,callback)=>onMessage=callback}});
 vm.runInContext(app.slice(app.indexOf('function refreshGraph()'),app.indexOf('function configControls()')),context);
 vm.runInContext('refreshGraph()',context);assert.equal(new URL(frame.src).hash,'#text=name');
 onMessage({source:frame.contentWindow,data:{type:'ttl-explorer:filters',viewerId:'request',hiddenTypes:[],nodeText:'both'}});
 vm.runInContext('refreshGraph()',context);assert.equal(new URL(frame.src).hash,'#text=both');
 onMessage({source:{},data:{type:'ttl-explorer:filters',viewerId:'request',hiddenTypes:[],nodeText:'label'}});
 vm.runInContext('refreshGraph()',context);assert.equal(new URL(frame.src).hash,'#text=both');
 context.selected='B';vm.runInContext('refreshGraph()',context);assert.equal(new URL(frame.src).hash,'#text=name');
 context.selected='A';vm.runInContext('refreshGraph()',context);assert.equal(new URL(frame.src).hash,'#text=both');
});
test('stale viewer messages cannot replace preferences after refresh or instance switches',()=>{
 let onMessage,index=0;const frame={contentWindow:{},removeAttribute(){}};
 const context=vm.createContext({URL,URLSearchParams,selected:'A',viewerHome:'',viewerRequest:'',hasConfig:true,
  viewerFilters:new Map(),viewerText:new Map(),viewerId:()=>String(++index),base:new URL('http://localhost/token/'),$:()=>frame,
  window:{addEventListener:(_,callback)=>onMessage=callback}});
 vm.runInContext(app.slice(app.indexOf('function refreshGraph()'),app.indexOf('function configControls()')),context);
 vm.runInContext('refreshGraph()',context);const old=context.viewerRequest;
 vm.runInContext('refreshGraph()',context);
 const message=(id,text,types=[])=>onMessage({source:frame.contentWindow,data:{type:'ttl-explorer:filters',viewerId:id,hiddenTypes:types,nodeText:text}});
 message(old,'both');assert.equal(context.viewerText.has('A'),false);
 message(context.viewerRequest,'label');assert.equal(context.viewerText.get('A'),'label');
 message(context.viewerRequest,'invalid');assert.equal(context.viewerText.get('A'),'label');
 const previous=context.viewerRequest;context.selected='B';vm.runInContext('refreshGraph()',context);
 message(previous,'both');assert.equal(context.viewerText.has('B'),false);
 message(context.viewerRequest,'both',Array(513).fill('type'));assert.equal(context.viewerText.has('B'),false);
});
