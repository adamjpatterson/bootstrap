const test=require('node:test');
const assert=require('node:assert/strict');
const {preferences,geometry}=require('../src/bootstrap_graph/web_assets/activity-table.js');
test('default columns fill a wide workspace',()=>{
 assert.deepEqual(geometry(null,1200),[120,70,180,830]);
});
test('narrow workspaces keep readable widths and require internal overflow',()=>{
 assert.deepEqual(geometry(null,400),[120,70,180,280]);
});
test('stored widths survive while Details takes remaining space',()=>{
 assert.deepEqual(geometry([180,90,240,500],1400),[180,90,240,890]);
 assert.deepEqual(geometry([180,90,240,500],700),[180,90,240,500]);
});
test('invalid stored values cannot collapse columns or inject CSS',()=>{
 assert.deepEqual(preferences(['999px',NaN,-1,null]),[120,70,140,null]);
 assert.deepEqual(preferences({0:800}),[120,70,180,null]);
 assert.deepEqual(preferences([Infinity,0,100000,{}]),[120,70,4096,null]);
});
test('hidden tabs and invalid available widths retain safe minimums',()=>{
 assert.deepEqual(geometry(null,0),[120,70,180,280]);
 assert.deepEqual(geometry(null,NaN),[120,70,180,280]);
});
