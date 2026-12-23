const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const root=path.join(__dirname,'../src/bootstrap_graph/web_assets');
function editorFixture(api){
 const elements=new Map();const $=id=>{if(!elements.has(id))elements.set(id,{value:'',hidden:false,addEventListener(){},setAttribute(){},checkValidity(){return true;}});return elements.get(id);};
 const context=vm.createContext({document:{getElementById:$},Set,Number,Error});
 vm.runInContext(fs.readFileSync(path.join(root,'config-editor.js'),'utf8'),context);
 const Editor=vm.runInContext('ConfigurationEditor',context),editor=new Editor(api,()=>{});
 editor.render=()=>{};editor.show=()=>{};
 return {editor,$};
}
test('form edits serialize changed fields only and reject unsafe integer conversions',async()=>{
 let sent;const {editor:e,$}=editorFixture(async(_,payload)=>{sent=payload;return {text:'updated'};});
 e.fields=[{key:'model',kind:'text',label:'Model'},{key:'max_records',kind:'integer',label:'Records'}];
 $('config-text').value='max_records=9007199254740993';$('setting-model').value='changed';$('setting-max_records').value='9007199254740993';
 e.changedFields.add('model');e.formDirty=true;await e.text();
 assert.deepEqual(Object.keys(sent.values),['model']);assert.equal(sent.values.model,'changed');
 e.changedFields.add('max_records');assert.throws(()=>e.values(),/Edit TOML/);
});
test('a delayed conversion cannot overwrite a newly loaded instance draft',async()=>{
 let resolve;const {editor:e,$}=editorFixture(()=>new Promise(r=>resolve=r));
 e.fields=[{key:'model',kind:'text',label:'Model'}];$('setting-model').value='old';$('config-text').value='model="old"';e.changedFields.add('model');e.formDirty=true;
 const pending=e.text();e.load({fields:[],draft_text:'model="new"',values:{}});resolve({text:'model="stale"'});
 await assert.rejects(pending,/current draft was preserved/);assert.equal($('config-text').value,'model="new"');assert.equal(e.busy,false);
});
test('a delayed raw-to-form conversion leaves newer raw edits intact',async()=>{
 let resolve;const {editor:e,$}=editorFixture(()=>new Promise(r=>resolve=r));
 e.mode='toml';$('config-text').value='model="old"';const pending=e.switch('form');$('config-text').value='model="new"';resolve({values:{}});
 await assert.rejects(pending,/current draft was preserved/);assert.equal(e.mode,'toml');assert.equal($('config-text').value,'model="new"');
});
test('a delayed configuration load cannot replace edits made while it was pending',async()=>{
 const source=fs.readFileSync(path.join(root,'app.js'),'utf8');let resolve;
 const nodes={'config-text':{value:'original'},purpose:{value:''},'graph-frame':{hasAttribute:()=>false}};
 const context=vm.createContext({$:id=>nodes[id],selected:'fixture',generation:0,configLoadTicket:0,configEditor:{version:0,load(){throw Error('must not overwrite');}},hasConfig:true,
  configurationTask:fn=>fn(),api:()=>new Promise(r=>resolve=r),notice:message=>context.message=message});
 vm.runInContext(source.slice(source.indexOf('async function loadConfig()'),source.indexOf('function selectedRecord()')),context);
 const pending=vm.runInContext('loadConfig()',context);nodes['config-text'].value='new edits';context.configEditor.version++;
 resolve({ready:true,draft_text:'old response'});assert.equal(await pending,false);assert.equal(nodes['config-text'].value,'new edits');assert.match(context.message,/preserved/);
});
test('page restoration opens a new event connection and ignores closed connections',()=>{
 const source=fs.readFileSync(path.join(root,'app.js'),'utf8'),listeners={},connections=[];
 class Events{constructor(){this.listeners={};connections.push(this);}close(){this.closed=true;}addEventListener(name,fn){this.listeners[name]=fn;}}
 const node={};const context=vm.createContext({EventSource:Events,URL,base:new URL('http://127.0.0.1/abc/'),$:()=>node,
 window:{addEventListener:(name,fn)=>listeners[name]=fn},applyingSnapshot:false,applySnapshot:async()=>{},JSON,notice(){}});
 vm.runInContext(source.slice(source.indexOf('let stream=null'),source.indexOf('// Layout preferences')),context);
 assert.equal(connections.length,1);listeners.pagehide();assert.equal(connections[0].closed,true);
 listeners.pageshow({persisted:true});assert.equal(connections.length,2);connections[0].onerror();assert.equal(node.textContent,'Connecting…');
 connections[1].onopen();assert.equal(node.textContent,'Connected');
});
test('a save prepared for an earlier instance cannot continue after selection changes',async()=>{
 const source=fs.readFileSync(path.join(root,'app.js'),'utf8');let resolve;const requests=[];
 const context=vm.createContext({selected:'A',generation:0,configDigest:'digest-A',$:()=>({disabled:false,value:'purpose-A'}),
 configEditor:{text:()=>new Promise(r=>resolve=r)},configurationTask:fn=>fn(),api:async(...args)=>requests.push(args)});
 vm.runInContext(source.slice(source.indexOf('async function saveConfiguration('),source.indexOf("$('initialize').onclick")),context);
 const pending=vm.runInContext('saveConfiguration(true)',context);context.selected='B';context.generation++;
 resolve('model="A"');await assert.rejects(pending,/selected instance changed/);assert.equal(requests.length,0);
});
test('browser HTTP commands keep their intended instance in an encoded header',async()=>{
 const source=fs.readFileSync(path.join(root,'app.js'),'utf8');let sent;
 const context=vm.createContext({selected:'/instance/é猫%',base:new URL('http://127.0.0.1/token/'),token:'token',URL,JSON,encodeURIComponent,
 fetch:async(url,options)=>{sent=options;return {ok:true,json:async()=>({ok:true})};}});
 vm.runInContext(source.slice(source.indexOf('async function api('),source.indexOf('function task(')),context);
 await vm.runInContext("api('message',{text:'hello'})",context);
 assert.equal(sent.headers['X-Bootstrap-Instance'],encodeURIComponent('/instance/é猫%'));
 context.selected='/other';await vm.runInContext("api('config',{},'/original')",context);
 assert.equal(sent.headers['X-Bootstrap-Instance'],encodeURIComponent('/original'));
});

function purposeLoaderFixture(value,purpose=''){
 const source=fs.readFileSync(path.join(root,'app.js'),'utf8');
 const nodes=new Map();const $=id=>{if(!nodes.has(id))nodes.set(id,{value:'',textContent:'',replaceChildren(){},hasAttribute(){return false;}});return nodes.get(id);};
 $('config-text').value='model="test"';$('purpose').value=purpose;
 const context=vm.createContext({$: $,selected:'fixture',generation:0,configLoadTicket:0,configEditor:{version:0,formDirty:false,load(){}},
  configInfo:null,loadedConfigRevision:'',configDigest:'',savedConfig:'',hasConfig:false,
  configurationTask:fn=>fn(),api:async()=>value,notice(){},document:{createElement:()=>({})}});
 vm.runInContext(source.slice(source.indexOf('async function loadConfig()'),source.indexOf('function selectedRecord()')),context);
 vm.runInContext(source.slice(source.indexOf('function configDirty()'),source.indexOf('function notice(')),context);
 return {context,$};
}
test('configuration displays the original purpose without making the read-only value a draft',async()=>{
 const purpose='Starting "purpose"\nCafé <script>literal</script>';
 const {context,$}=purposeLoaderFixture({ready:true,purpose_available:false,starting_purpose:purpose,draft_text:'model="test"',inventory:[],revision:'r',digest:'d'});
 assert.equal(await vm.runInContext('loadConfig()',context),true);
 assert.equal($('purpose').value,purpose);assert.equal(vm.runInContext('configDirty()',context),false);
 assert.match($('purpose-help').textContent,/current purpose may differ/);
});
test('configuration preserves a new purpose draft and clears unavailable original text',async()=>{
 const value={ready:false,purpose_available:true,starting_purpose:null,draft_text:'model="test"',inventory:[],revision:'r',digest:'d'};
 const {context,$}=purposeLoaderFixture(value,'Unsaved purpose');
 await vm.runInContext('loadConfig()',context);assert.equal($('purpose').value,'Unsaved purpose');
 assert.equal(vm.runInContext('configDirty()',context),true);
 value.purpose_available=false;await vm.runInContext('loadConfig()',context);
 assert.equal($('purpose').value,'');assert.equal($('purpose').placeholder,'Starting purpose unavailable');
});

test('prepared inputs replace the graph placeholder before the first active revision',async()=>{
 const value={ready:true,purpose_available:false,starting_purpose:'Goal',draft_text:'model="test"',inventory:[],revision:'r',digest:'d'};
 const {context,$}=purposeLoaderFixture(value);let placeholder=true,refreshes=0;
 $('graph-frame').hasAttribute=name=>name==='srcdoc'&&placeholder;
 context.refreshGraph=()=>{refreshes++;placeholder=false;};
 await vm.runInContext('loadConfig()',context);
 assert.equal(refreshes,1);
 // Loading configuration again must preserve the existing graph camera.
 await vm.runInContext('loadConfig()',context);assert.equal(refreshes,1);
 value.ready=false;placeholder=true;
 await vm.runInContext('loadConfig()',context);assert.equal(refreshes,1);
});

test('readiness loads the starting graph even when a newer configuration draft is preserved',async()=>{
 const value={ready:true,purpose_available:false,starting_purpose:'Goal',draft_text:'model="test"',inventory:[],revision:'ready',digest:'d'};
 const {context,$}=purposeLoaderFixture(value);let release,refreshes=0,placeholder=true;
 context.api=()=>new Promise(resolve=>release=resolve);
 $('graph-frame').hasAttribute=name=>name==='srcdoc'&&placeholder;
 context.refreshGraph=()=>{refreshes++;placeholder=false;};
 context.configEditor.load=()=>{throw Error('Must preserve the newer draft');};
 const pending=vm.runInContext('loadConfig()',context);
 $('config-text').value='model="new draft"';context.configEditor.version++;
 release(value);assert.equal(await pending,false);
 assert.equal($('config-text').value,'model="new draft"');
 assert.equal(context.hasConfig,true);assert.equal(refreshes,1);
});
