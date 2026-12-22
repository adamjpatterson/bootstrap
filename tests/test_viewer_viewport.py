"""Exercise the embedded viewer's actual viewport functions with hidden geometry."""
from importlib.resources import files
import re
import shutil
import subprocess
import unittest


class ViewportTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Optional Node runtime for viewport logic")
    def test_hidden_fit_and_resize_preserve_the_view(self):
        template = files("bootstrap_graph").joinpath("web_assets/viewer.html").read_text(encoding="utf-8")
        functions = "\n".join([
            re.search(r"function bounds[^\n]+", template).group(),
            re.search(r"function fit[^\n]+", template).group(),
            re.search(r"function resizeViewport\(\)\{.*?\n\}", template, re.S).group(),
        ])
        program = r'''const assert=require('node:assert/strict');
let box={width:0,height:0},pendingFit=true,lastViewportSize=null;
let transform={x:0,y:0,k:1},shown=[{id:0},{id:1}];
const positions=new Map([[0,{x:-450,y:-300}],[1,{x:450,y:300}]]);
const svg={getBoundingClientRect:()=>box};
const $=()=>({value:'overview'});
let updates=0;
function updateTransform(){updates++;}
function arrangeDetails(){}
''' + functions + r'''
// Loading while hidden must not create a tiny transform.
fit();assert.equal(pendingFit,true);assert.deepEqual(transform,{x:0,y:0,k:1});
assert.equal(lastViewportSize,null);assert.equal(updates,0);
box={width:1000,height:800};resizeViewport();
assert.equal(pendingFit,false);assert.ok(transform.k>.1);
assert.equal(transform.x,500);assert.equal(transform.y,400);
// Preserve a manually chosen pan and zoom across hide/show notifications.
transform={x:123,y:234,k:2};const previous={...transform};
for(let i=0;i<3;i++){
 box={width:0,height:0};resizeViewport();assert.deepEqual(transform,previous);
 box={width:1000,height:800};resizeViewport();assert.deepEqual(transform,previous);
}
// A resize while hidden retains the same graph point at the new center.
box={width:0,height:0};resizeViewport();
box={width:1200,height:900};resizeViewport();
assert.deepEqual(transform,{x:223,y:284,k:2});
assert.equal((600-transform.x)/2,(500-previous.x)/2);
assert.equal((450-transform.y)/2,(400-previous.y)/2);
// A new view requested while hidden fits when it becomes visible.
box={width:0,height:0};fit();assert.equal(pendingFit,true);
box={width:800,height:600};resizeViewport();assert.equal(pendingFit,false);
assert.equal(transform.x,400);assert.equal(transform.y,300);
// Empty filters and a dimension missing independently must also remain safe.
shown=[];fit();resizeViewport();assert.equal(pendingFit,true);
shown=[{id:0},{id:1}];box={width:800,height:0};fit();
assert.equal(pendingFit,true);box={width:800,height:600};resizeViewport();
assert.equal(pendingFit,false);assert.ok(Number.isFinite(transform.k));
'''
        result = subprocess.run(["node", "-e", program], capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
