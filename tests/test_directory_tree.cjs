const test=require('node:test');
const assert=require('node:assert/strict');
const {DirectoryTree,initialRoot}=require('../src/bootstrap_graph/web_assets/directory-tree.js');
const listing=(path,children=[])=>({path,directories:children.map(name=>({name,path:(path==='/'?'':path)+'/'+name})),truncated:false});
function fixture(loader){
 const calls=[],selections=[],saved=[];
 const storage={getItem(){return null;},setItem(key,value){saved.push(value);}};
 class Tree extends DirectoryTree{
  render(){this.elements=new Map(this.visible().map(node=>[node.id,{focus(){},setAttribute(){}}]));}
 }
 const tree=new Tree({setAttribute(){}},path=>{calls.push(path);return loader(path);},path=>selections.push(path),storage);
 return {tree,calls,selections,saved,storage};
}
test('explicit root takes precedence over remembered root and launch directory',()=>{
 const settings={browse_root:'/launch',browse_root_explicit:false};
 assert.equal(initialRoot(settings,{getItem:()=>'/remembered'}),'/remembered');
 assert.equal(initialRoot({...settings,browse_root_explicit:true},{getItem:()=>'/remembered'}),'/launch');
 for(const value of [null,{},'relative/path','x'.repeat(9000)])assert.equal(initialRoot(settings,{getItem:()=>value}),'/launch');
 assert.equal(initialRoot(settings,{getItem(){throw Error('blocked');}}),'/launch');
});
test('load only expanded folders; selecting does not request children or open instances',async()=>{
 const {tree,calls,selections}=fixture(path=>Promise.resolve(listing(path,path==='/root'?['a','b']:['nested'])));
 await tree.setRoot('/root');assert.deepEqual(calls,['/root']);
 const child=tree.root.children[0];tree.select(child);assert.equal(tree.selectedPath,'/root/a');assert.deepEqual(calls,['/root']);
 await tree.toggle(child);assert.deepEqual(calls,['/root','/root/a']);assert.equal(tree.visible().length,4);
 await tree.toggle(child);await tree.toggle(child);assert.equal(calls.length,2);assert.equal(selections.at(-1),'/root/a');
});
test('missing remembered root falls back, while an explicit unavailable root stays visible',async()=>{
 const load=path=>path==='/missing'?Promise.reject(Error('unavailable')):Promise.resolve(listing(path));
 const {tree,calls,storage,saved}=fixture(load);storage.getItem=()=>'/missing';
 await tree.start({browse_root:'/launch',browse_root_explicit:false});
 assert.deepEqual(calls,['/missing','/launch']);assert.equal(tree.root.path,'/launch');assert.match(tree.message,/remembered/);assert.deepEqual(saved,['/launch']);
 const explicit=fixture(load);explicit.storage.getItem=()=>'/other';
 await explicit.tree.start({browse_root:'/missing',browse_root_explicit:true});
 assert.deepEqual(explicit.calls,['/missing']);assert.match(explicit.tree.root.error,/unavailable/);assert.equal(explicit.tree.selectedPath,null);
});
test('stale root responses never replace a newer root or its preference',async()=>{
 let resolve;const {tree,saved}=fixture(path=>path==='/old'?new Promise(r=>resolve=r):Promise.resolve(listing(path)));
 const old=tree.setRoot('/old');await tree.setRoot('/new');resolve(listing('/old'));await old;
 assert.equal(tree.root.path,'/new');assert.equal(tree.selectedPath,'/new');assert.deepEqual(saved,['/new']);
});
test('collapsing a loading folder keeps it collapsed when the result arrives',async()=>{
 let resolve;const {tree}=fixture(path=>path==='/root'?Promise.resolve(listing(path,['a'])):new Promise(r=>resolve=r));
 await tree.setRoot('/root');const child=tree.root.children[0];tree.select(child);
 const opening=tree.toggle(child);await tree.toggle(child);resolve(listing(child.path,['nested']));await opening;
 assert.equal(child.expanded,false);assert.equal(child.loaded,true);assert.equal(tree.visible().length,2);
});
test('refresh supersedes older requests and discovers new child directories',async()=>{
 const pending=[];const {tree}=fixture(path=>new Promise(resolve=>pending.push(value=>resolve(listing(path,value)))));
 const initial=tree.setRoot('/root');pending.shift()(['a']);await initial;
 const old=tree.refresh(),next=tree.refresh();pending[1](['a','b']);await next;pending[0](['old']);await old;
 assert.deepEqual(tree.root.children.map(node=>node.name),['a','b']);
});
test('refreshing a subtree removes stale selected descendants',async()=>{
 let children=['a'];const {tree}=fixture(path=>Promise.resolve(listing(path,children)));
 await tree.setRoot('/root');tree.select(tree.root.children[0]);children=[];
 await tree.load(tree.root);assert.equal(tree.selectedPath,'/root');
});
test('permission errors appear inline and can be retried without changing a root',async()=>{
 let fail=true;const {tree}=fixture(path=>fail?Promise.reject(Error('Permission denied')):Promise.resolve(listing(path)));
 await assert.rejects(tree.setRoot('/root'),/Permission denied/);assert.match(tree.root.error,/Permission denied/);
 fail=false;await tree.refresh();assert.equal(tree.root.error,'');assert.equal(tree.selectedPath,'/root');
});
test('ancestor symlinks do not produce infinite expansion',async()=>{
 const {tree}=fixture(()=>Promise.resolve(listing('/root',['back'])));
 await tree.setRoot('/root');const child=tree.root.children[0];await tree.toggle(child);
 assert.match(child.error,/ancestor/);assert.equal(child.children.length,0);
});
test('arrow keys navigate folders and Enter selects without opening an instance',async()=>{
 const {tree,calls}=fixture(path=>Promise.resolve(listing(path,path==='/root'?['a','b']:['nested'])));
 await tree.setRoot('/root');
 async function key(key,node=tree.selection){let prevented=false;await tree.key({key,target:tree.elements.get(node.id),preventDefault(){prevented=true;}},node);assert.equal(prevented,true);}
 await key('ArrowDown');assert.equal(tree.selectedPath,'/root/a');assert.equal(calls.length,1);
 await key('ArrowRight');await key('ArrowRight');assert.equal(tree.selectedPath,'/root/a/nested');
 await key('ArrowLeft');assert.equal(tree.selectedPath,'/root/a');
 await key('ArrowLeft');assert.equal(tree.selection.expanded,false);
 await key('End');assert.equal(tree.selectedPath,'/root/b');await key('Home');assert.equal(tree.selectedPath,'/root');
 await key('Enter');assert.deepEqual(calls,['/root','/root/a']);
});
test('root changes remain usable when preference storage is blocked',async()=>{
 const {tree,storage}=fixture(path=>Promise.resolve(listing(path)));
 storage.setItem=()=>{throw Error('blocked');};await tree.setRoot('/root');assert.equal(tree.selectedPath,'/root');
});
