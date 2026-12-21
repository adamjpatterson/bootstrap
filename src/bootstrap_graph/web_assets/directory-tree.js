/* Directory navigation is browser-owned; selecting a folder never opens an instance. */
(function(root){
  'use strict';
  const preference='bootstrap-browse-root';
  function initialRoot(settings,storage){
    let remembered;
    try{remembered=storage?.getItem(preference);}catch(_){}
    const valid=typeof remembered==='string'&&remembered.startsWith('/')&&remembered.length<=8192;
    return settings.browse_root_explicit?settings.browse_root:valid?remembered:settings.browse_root;
  }
  class DirectoryTree{
    constructor(container,load,onSelect,storage){
      this.container=container;this.loader=load;this.onSelect=onSelect;this.storage=storage;
      this.epoch=0;this.serial=0;this.root=null;this.selection=null;this.elements=new Map();this.message='';
      container.setAttribute('role','tree');container.setAttribute('aria-label','Host directories');
    }
    node(path,name,parent=null){return {id:++this.serial,path,name,parent,children:[],expanded:false,loaded:false,known:Boolean(parent),loading:false,error:'',ticket:0,realPath:null,truncated:false};}
    get selectedPath(){return this.selection?.known?this.selection.path:null;}
    visible(){
      const rows=[];
      const visit=node=>{if(!node)return;rows.push(node);if(node.expanded)node.children.forEach(visit);};
      visit(this.root);return rows;
    }
    async start(settings){
      const preferred=initialRoot(settings,this.storage);
      try{await this.setRoot(preferred);}
      catch(error){
        if(!settings.browse_root_explicit&&preferred!==settings.browse_root){
          await this.setRoot(settings.browse_root);
          this.message='The remembered folder is unavailable. Showing the Host launch directory.';this.render();
        }
      }
    }
    async setRoot(path){
      this.epoch++;this.message='';this.root=this.node(path,path.split('/').filter(Boolean).pop()||'/');
      this.root.expanded=true;this.selection=this.root;this.render();this.onSelect(this.selectedPath);
      const node=this.root,loaded=await this.load(node);
      if(loaded&&this.root===node)this.remember();
    }
    remember(){try{this.storage?.setItem(preference,this.root.path);}catch(_){} }
    async load(node){
      const epoch=this.epoch,ticket=++node.ticket;node.loading=true;node.error='';this.render();
      try{
        const value=await this.loader(node.path);
        if(epoch!==this.epoch||ticket!==node.ticket)return false;
        // A link to an ancestor must not create an endlessly nested tree.
        for(let parent=node.parent;parent;parent=parent.parent){
          if(value.path===parent.realPath)throw Error('This folder links to an ancestor. Choose it as the root to browse it.');
        }
        node.realPath=value.path;node.known=true;node.loaded=true;node.truncated=value.truncated;
        if(node===this.root){node.path=value.path;node.name=value.path.split('/').filter(Boolean).pop()||'/';}
        const previous=new Map(node.children.map(child=>[child.path,child]));
        node.children=value.directories.map(entry=>previous.get(entry.path)||this.node(entry.path,entry.name,node));
        // If refreshing removes the selected descendant, select the refreshed folder.
        if(!this.visible().includes(this.selection))this.selection=node;
        return true;
      }catch(error){
        if(epoch!==this.epoch||ticket!==node.ticket)return false;
        node.error=error.message;throw error;
      }finally{
        if(epoch===this.epoch&&ticket===node.ticket){node.loading=false;this.render();this.onSelect(this.selectedPath);}
      }
    }
    select(node,focus=false){
      this.selection=node;
      for(const [id,item] of this.elements){item.setAttribute('aria-selected',String(id===node.id));item.tabIndex=id===node.id?0:-1;}
      this.onSelect(this.selectedPath);if(focus)this.elements.get(node.id)?.focus();
    }
    async toggle(node){
      node.expanded=!node.expanded;
      if(!node.expanded){
        for(let selected=this.selection?.parent;selected;selected=selected.parent){if(selected===node){this.select(node);break;}}
      }
      this.render();
      if(node.expanded&&!node.loaded&&!node.loading){try{await this.load(node);}catch(_){} }
    }
    async refresh(){
      const node=this.selection||this.root;if(!node)return;
      node.expanded=true;try{await this.load(node);if(node===this.root)this.remember();}catch(_){}
    }
    async key(event,node){
      if(event.target!==this.elements.get(node.id))return;
      const rows=this.visible(),index=rows.indexOf(node);
      if(!['ArrowDown','ArrowUp','Home','End','ArrowRight','ArrowLeft','Enter',' '].includes(event.key))return;
      event.preventDefault();
      switch(event.key){
        case 'ArrowDown':this.select(rows[Math.min(index+1,rows.length-1)],true);break;
        case 'ArrowUp':this.select(rows[Math.max(index-1,0)],true);break;
        case 'Home':this.select(rows[0],true);break;
        case 'End':this.select(rows[rows.length-1],true);break;
        case 'ArrowRight':if(!node.expanded)await this.toggle(node);else if(node.children.length)this.select(node.children[0],true);break;
        case 'ArrowLeft':if(node.expanded)await this.toggle(node);else if(node.parent)this.select(node.parent,true);break;
        case 'Enter':case ' ':this.select(node,true);break;
        default:return;
      }
    }
    render(){
      const document=this.container.ownerDocument,scrollTop=this.container.scrollTop;
      const focused=this.container.contains(document.activeElement)?document.activeElement?.dataset.node:null;
      this.elements=new Map();
      const list=document.createElement('ul');list.setAttribute('role','none');
      const visit=(node,level)=>{
        const item=document.createElement('li');item.setAttribute('role','treeitem');item.dataset.node=String(node.id);item.dataset.path=node.path;
        item.tabIndex=this.selection===node?0:-1;item.setAttribute('aria-selected',String(this.selection===node));
        item.setAttribute('aria-level',String(level));item.setAttribute('aria-expanded',String(node.expanded));
        item.setAttribute('aria-busy',String(node.loading));item.title=node.path;this.elements.set(node.id,item);
        const row=document.createElement('div');row.className='folder-row';row.style.paddingLeft=(8+(level-1)*14)+'px';
        const disclosure=document.createElement('span');disclosure.className='folder-disclosure';disclosure.setAttribute('aria-hidden','true');disclosure.textContent=node.expanded?'▾':'▸';
        const label=document.createElement('span');label.textContent=node.name;row.append(disclosure,label);item.append(row);
        item.addEventListener('keydown',event=>this.key(event,node));
        row.onclick=event=>{this.select(node,true);if(event.target===disclosure)this.toggle(node);};
        row.ondblclick=event=>{if(event.target!==disclosure)this.toggle(node);};
        if(node.expanded){
          if(node.children.length){const children=document.createElement('ul');children.setAttribute('role','group');node.children.forEach(child=>children.append(visit(child,level+1)));item.append(children);}
          const text=node.loading?'Loading…':node.error?node.error:node.loaded&&!node.children.length?'No folders.':'';
          if(text){const status=document.createElement('p');status.className='folder-status';status.textContent=text;status.setAttribute('role',node.error?'alert':'status');item.append(status);}
          if(node.truncated){const note=document.createElement('p');note.className='folder-status';note.textContent='Showing up to 1,000 folders. Use Choose root to enter another path.';item.append(note);}
        }
        return item;
      };
      if(this.root)list.append(visit(this.root,1));
      this.container.replaceChildren(list);
      if(this.message){const note=document.createElement('p');note.className='folder-status';note.textContent=this.message;this.container.append(note);}
      this.container.scrollTop=scrollTop;
      if(focused){this.elements.get(Number(focused))?.focus({preventScroll:true});}
    }
  }
  const api={DirectoryTree,initialRoot};
  if(typeof module==='object'&&module.exports)module.exports=api;
  else root.BootstrapDirectoryTree=api;
})(typeof globalThis==='object'?globalThis:this);
