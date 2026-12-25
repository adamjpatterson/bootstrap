const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../src/bootstrap_graph/web_assets/app.js'),'utf8');
const context=vm.createContext({});
vm.runInContext(source.slice(source.indexOf('function describe(event)'),source.indexOf('function renderEvents()')),context);
const describe=event=>context.describe(event);
test('API request descriptions tolerate missing and invalid optional byte counts',()=>{
  for(const input_bytes of [undefined,null,'123',NaN,Infinity,-1]) {
    assert.equal(describe({event:'api_request',call:3,request:{model:'example'},input_bytes}),'Call 3 · example');
  }
  assert.equal(describe({event:'api_request',call:4}),'Call 4 · model');
});
test('API request descriptions retain valid byte counts including zero',()=>{
  for(const input_bytes of [0,1234])assert.equal(describe({event:'api_request',call:2,request:{model:'example'},input_bytes}),`Call 2 · example · ${input_bytes.toLocaleString()} input bytes`);
});
