/* Browser-owned Activity column geometry; independent of the Host and graph. */
(function(root){
  'use strict';
  const defaults=[120,70,180,null];
  const minimums=[96,70,140,280];
  const maximum=4096;
  function preferences(value){
    return defaults.map((fallback,index)=>{
      const width=Array.isArray(value)?value[index]:undefined;
      if(index===3 && width===null)return null;
      return typeof width==='number' && Number.isFinite(width)
        ? Math.round(Math.max(minimums[index],Math.min(maximum,width))) : fallback;
    });
  }
  function geometry(value,available){
    const widths=preferences(value);
    const first=widths[0]+widths[1]+widths[2];
    widths[3]=Math.max(widths[3]??minimums[3],Number.isFinite(available)?available-first:0);
    return widths.map(Math.round);
  }
  class ActivityTable{
    constructor(table,storage){
      this.table=table;this.container=table.parentElement;this.storage=storage;this.key='bootstrap-activity-columns';
      let saved;try{saved=JSON.parse(storage.getItem(this.key));}catch(_){}
      this.widths=preferences(saved);
      this.columns=[...table.querySelectorAll('col')];
      this.handles=[...table.querySelectorAll('.table-divider')];
      this.handles.forEach((handle,index)=>this.bind(handle,index));
      this.observer=new ResizeObserver(()=>this.apply());this.observer.observe(this.container);
      this.apply();
    }
    remember(){try{this.storage.setItem(this.key,JSON.stringify(this.widths));}catch(_){}}
    apply(){
      this.actual=geometry(this.widths,this.container.clientWidth);
      this.columns.forEach((col,index)=>col.style.width=this.actual[index]+'px');
      this.table.style.width=this.actual.reduce((sum,width)=>sum+width,0)+'px';
      this.handles.forEach((handle,index)=>{
        handle.setAttribute('aria-valuenow',this.actual[index]);
        handle.setAttribute('aria-valuemin',minimums[index]);
        handle.setAttribute('aria-valuemax',Math.max(maximum,this.actual[index]));
      });
    }
    change(index,width){this.widths[index]=Math.max(minimums[index],Math.min(maximum,Math.round(width)));this.apply();}
    bind(handle,index){
      let drag=null;
      const end=()=>{if(!drag)return;drag=null;this.table.classList.remove('resizing-columns');this.remember();};
      handle.addEventListener('pointerdown',event=>{
        if(event.button!==0)return;
        drag={x:event.clientX,width:this.actual[index]};handle.setPointerCapture(event.pointerId);
        this.table.classList.add('resizing-columns');event.preventDefault();
      });
      handle.addEventListener('pointermove',event=>{if(drag)this.change(index,drag.width+event.clientX-drag.x);});
      for(const name of ['pointerup','pointercancel','lostpointercapture'])handle.addEventListener(name,end);
      window.addEventListener('blur',end);
      handle.addEventListener('dblclick',()=>{this.widths[index]=defaults[index];this.apply();this.remember();});
      handle.addEventListener('keydown',event=>{
        if(event.key==='ArrowLeft')this.change(index,this.actual[index]-16);
        else if(event.key==='ArrowRight')this.change(index,this.actual[index]+16);
        else if(event.key==='Home')this.change(index,minimums[index]);
        else return;
        event.preventDefault();this.remember();
      });
    }
  }
  const api={preferences,geometry,defaults,minimums,ActivityTable};
  if(typeof module!=='undefined' && module.exports)module.exports=api;
  else root.BootstrapActivityTable=api;
})(globalThis);
