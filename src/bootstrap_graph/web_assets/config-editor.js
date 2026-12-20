/* Form and TOML share one draft. Parsing and lossless edits stay on the Host. */
'use strict';
class ConfigurationEditor {
  constructor(api, changed) {
    this.api=api;this.changed=changed;this.fields=[];this.mode='form';this.formDirty=false;this.busy=false;
  }
  load(value) {
    this.fields=value.fields;this.formDirty=false;
    document.getElementById('config-text').value=value.draft_text;
    this.render(value.values);
    if(!value.values)this.mode='toml';
    document.getElementById('config-error').textContent=value.form_error || '';
    document.getElementById('config-error').hidden=!value.form_error;
    this.show();
  }
  render(values) {
    const container=document.getElementById('config-fields'),advancedOpen=container.querySelector('details')?.open;container.replaceChildren();
    for(const advanced of [false,true]){
      const group=document.createElement(advanced?'details':'fieldset');
      if(advanced)group.open=Boolean(advancedOpen);
      const heading=document.createElement(advanced?'summary':'legend');heading.textContent=advanced?'Advanced':'Model and call controls';group.append(heading);
      const grid=document.createElement('div');grid.className='config-grid';
      for(const field of this.fields.filter(field=>field.advanced===advanced)){
        const cell=document.createElement('div'),label=document.createElement('label'),input=document.createElement('input'),help=document.createElement('p');
        input.id='setting-'+field.key.replaceAll('.','-');input.dataset.key=field.key;
        label.htmlFor=input.id;label.textContent=field.label;input.type=['integer','number'].includes(field.kind)?'number':'text';
        if(input.type==='number'){input.step=field.kind==='integer'?'1':'any';input.min='0';}
        input.value=Array.isArray(values?.[field.key])?values[field.key].join(', '):values?.[field.key]??'';
        input.placeholder=field.default==null?'Optional':'Default: '+(Array.isArray(field.default)?field.default.join(', '):field.default);
        help.id=input.id+'-help';help.className='muted';help.textContent=field.help;input.setAttribute('aria-describedby',help.id);
        input.oninput=()=>{this.formDirty=true;this.changed();};
        cell.append(label,input,help);grid.append(cell);
      }
      group.append(grid);container.append(group);
    }
  }
  values() {
    const values={};
    for(const field of this.fields){
      const input=document.getElementById('setting-'+field.key.replaceAll('.','-')),text=input.value;
      if(!input.checkValidity())throw Error(field.label+': enter a valid '+field.kind+' value.');
      values[field.key]=!text?null:field.kind==='roles'?text.split(',').map(role=>role.trim()):['integer','number'].includes(field.kind)?Number(text):text;
    }
    return values;
  }
  async text() {
    const raw=document.getElementById('config-text');
    if(this.mode==='form'&&this.formDirty){
      const values=this.values();
      this.busy=true;this.changed();
      try{const result=await this.api('config/preview',{text:raw.value,values});raw.value=result.text;this.formDirty=false;}
      finally{this.busy=false;this.changed();}
    }
    return raw.value;
  }
  async switch(mode) {
    if(mode===this.mode)return;
    if(mode==='toml')await this.text();
    else{
      this.busy=true;this.changed();
      try{const value=await this.api('config/preview',{text:document.getElementById('config-text').value});this.render(value.values);this.formDirty=false;document.getElementById('config-error').hidden=true;}
      finally{this.busy=false;this.changed();}
    }
    this.mode=mode;this.show();this.changed();
  }
  show() {
    document.getElementById('config-fields').hidden=this.mode!=='form';
    document.getElementById('config-raw').hidden=this.mode!=='toml';
    for(const mode of ['form','toml'])document.getElementById('config-'+mode).setAttribute('aria-pressed',String(this.mode===mode));
  }
  lock(disabled) {
    for(const input of document.querySelectorAll('#config-fields input'))input.disabled=disabled;
    document.getElementById('config-text').readOnly=disabled;
    for(const mode of ['form','toml'])document.getElementById('config-'+mode).disabled=disabled;
  }
}
