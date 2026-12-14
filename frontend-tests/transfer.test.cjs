const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");
const artifact=(filename)=>fs.readFileSync(path.join(__dirname,'../static',filename),'utf8');
const fixture=()=>JSON.parse(artifact('transfer.json'));
const tick=()=>new Promise(resolve=>setImmediate(resolve));
async function open(t,params="",provide=fixture) {
  const dom=new JSDOM(artifact('bench.html'),{
    url:'https://stelioszach.com/demos/forgerl/'+params,
    runScripts:'outside-only',pretendToBeVisual:true
  });
  t.after(()=>dom.window.close());
  const win=dom.window, d=win.document, calls=[], $=id=>d.getElementById(id);
  win.HTMLElement.prototype.scrollIntoView=()=>{};
  win.scrollTo=()=>{};
  win.fetch=async (url,opts)=>{
    calls.push([String(url),opts?.method||'GET']);
    return {ok:true,json:async()=>provide()};
  };
  const set=(id,v)=>{ $(id).value=v;$(id).dispatchEvent(new win.Event("change",{bubbles:true})); };
  win.eval(artifact("workspace.js"));win.eval(artifact("transfer.js"));
  await tick();
  return {win,d,calls,$,set};
}

test("overview has one pilot action and distinct destinations for prior evidence and new runs", async t=>{
  const {d,$,calls}=await open(t);
  assert.equal(d.body.dataset.desk,'home');
  assert.equal(d.querySelectorAll('.eyebrow').length,0);
  assert.equal($("transfer-body").hidden,false);
  assert.equal($("case-model").value,"14B");
  assert.match($("effect-copy").textContent,/19 of 24/);
  assert.equal($("case-task").value,"raster-collapse");
  assert.equal($("answers").querySelectorAll(".answer-pane").length,2);
  assert.equal($("model-bars").children.length,3);
  for (const [desk,hash] of [['repairs','#explorer'],['studies','#studies'],['trial','#live-trial'],['method','#protocol'],['home','#comparison']]){
    d.querySelector('a[data-desk="'+desk+'"]').click();
    assert.equal(d.body.dataset.desk,desk);
    assert.equal(d.querySelector('nav a[aria-current="page"]').hash,hash);
  }
  assert.deepEqual(calls,[['transfer.json?v=1','GET']]);
});

test('review regressions are distinct from retries and external tasks stay separate',async t=>{
  const {$,d,set,win}=await open(t);
  set('case-model','7B');
  set('strategy','review');
  set('case-kind','loss');
  assert.equal($('case-task').value,'counters-reset');
  assert.match($('case-message').textContent,/broke/);
  $('share-fresh').click();await tick();
  assert.match($('fresh-link').querySelector('input').value,/repair=counters-reset/);
  d.querySelector('input[value=external]').click();
  assert.equal($('strategy').disabled,true);
  assert.equal($('case-task').options.length,8);
  assert.equal($('routing').hidden,true);
  const x=$('case-task').value;
  $('next-fresh').click();$('previous-fresh').click();
  assert.equal($('case-task').value,x);
  assert.equal(win.location.hash,'');
});

test('held-family replay derives both interventions from logged actions',async t=>{
  const {$}=await open(t);
  assert.match($('rule-outcome').textContent,/17 of 24 solved · 45 calls/);
  $('rule-keep').click();$('rule-send').click();
  assert.match($('rule-outcome').textContent,/19 of 24 solved · 44 calls/);
  assert.equal($('rule-links').children.length,3);
  $('rule-links').lastChild.click();
  assert.equal($('case-task').value,'runs-pack');
  assert.equal($('case-model').value,'14B');
  $('rule-keep').click();$('rule-send').click();
  assert.match($('rule-outcome').textContent,/17 of 24/);
});

test('answer deep links preserve selected model and show code only as inert text',async t=>{
  const data=fixture();
  data.primary.tasks[0].runs['7B'].review.source='<img src=x onerror=alert(1)>';
  const {$,d}=await open(t,'?cohort=primary&repair=quoted-decode&model=7B&strategy=review#transfer-case',()=>data);
  assert.equal($('case-task').value,'quoted-decode');
  assert.equal($('case-model').value,'7B');
  assert.equal(d.querySelector('#answers img'),null);
  assert.match($('answers').textContent,/onerror/);
});

test('corrupt counts fail closed and the retry button reloads a clean report',async t=>{
  let n=0;
  const {$,calls}=await open(t,'',()=>{
    const data=fixture();
    if(!n++)data.primary.models['14B'].retry.solved=999;
    return data;
  });
  assert.equal($('transfer-body').hidden,true);
  assert.equal($('retry-transfer').hidden,false);
  $('retry-transfer').click();await tick();
  assert.equal($('transfer-body').hidden,false);
  assert.equal(calls.length,2);
});
