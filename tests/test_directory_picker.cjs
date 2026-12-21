const test=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../src/bootstrap_graph/web_assets/app.js'),'utf8');
function fixture(){
 const nodes=new Map();
 const $=id=>{if(!nodes.has(id))nodes.set(id,{open:true,value:'',hidden:false,addEventListener(){},replaceChildren(...children){this.children=children;}});return nodes.get(id);};
 const requests=[];
 const context=vm.createContext({$,document:{createElement:()=>({append(){}})},
  api:route=>new Promise((resolve,reject)=>requests.push({route,resolve,reject})),encodeURIComponent});
 vm.runInContext(source.slice(source.indexOf("let directoryMode='open'"),source.indexOf('function directoryPicker(mode)')),context);
 return {context,$,requests,browse:path=>vm.runInContext(`browseDirectory(${JSON.stringify(path)})`,context)};
}
const listing=path=>({path,parent:'/',directories:[],truncated:false});
test('a late directory response cannot erase a newly typed path',async()=>{
 const {context:c,$,requests,browse}=fixture();const pending=browse('/old');
 $('directory-path').value='/typed';vm.runInContext('directoryEditVersion++',c);
 requests[0].resolve(listing('/old'));await pending;
 assert.equal($('directory-path').value,'/typed');
 const next=browse('/typed');requests[1].resolve(listing('/typed'));await next;
 assert.equal($('directory-path').value,'/typed');assert.equal($('directory-error').hidden,true);
});
test('later navigation wins and closed dialogs ignore delayed directory results',async()=>{
 const {context:c,$,requests,browse}=fixture();const old=browse('/old'),latest=browse('/new');
 requests[1].resolve(listing('/new'));await latest;requests[0].resolve(listing('/old'));await old;
 assert.equal($('directory-path').value,'/new');
 const closed=browse('/closed');$('directory-picker').open=false;requests[2].resolve(listing('/closed'));await closed;
 assert.equal($('directory-path').value,'/new');
});

test('viewer correlation IDs work without secure-context randomUUID',()=>{
 const {webcrypto}=require('node:crypto');
 const context=vm.createContext({crypto:{getRandomValues:values=>webcrypto.getRandomValues(values)},Uint8Array,Array});
 vm.runInContext(source.slice(source.indexOf('function viewerId()'),source.indexOf('function refreshGraph()')),context);
 const first=vm.runInContext('viewerId()',context),second=vm.runInContext('viewerId()',context);
 assert.match(first,/^[a-f0-9]{32}$/);assert.notEqual(first,second);
});
