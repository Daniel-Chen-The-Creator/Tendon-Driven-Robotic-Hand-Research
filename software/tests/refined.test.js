// Exercise the exported, offline replay with a small document test double.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const dir = path.resolve(__dirname, '../../results/simulation/refinement');
const html = fs.readFileSync(path.join(dir, 'replay.html'), 'utf8');
const payload = html.match(/id="dataset" type="application\/json">([^<]+)<\/script>/)[1];
const script = new vm.Script(html.match(/<script>([\s\S]*?)<\/script>/)[1]);
const scores = fs.readFileSync(path.join(dir,'intervals.csv'),'utf8').trim().split(/\r?\n/).slice(1);

function fixture(width = 940, hash = '') {
  const ids = new Map(), events = {};
  let callback = null, now = 0;
  class Element {
    constructor(tagName) {
      this.tagName = tagName.toUpperCase();
      this.attrs = {};
      this.style = {};
      this.value = '';
      this.dataset = {};
      this.children = [];
      this.clientWidth = width;
      this.clientHeight = 242;
    }
    setAttribute(name,value) { this.attrs[name] = String(value); }
    set innerHTML(markup) {
      this.markup = markup;
      if (markup.includes('id="cursor"')) ids.set('cursor',new Element('g'));
    }
    get innerHTML() { return this.markup; }
    replaceChildren(...children) { this.children = children; }
    setPointerCapture(id) { this.pointer = id; }
    getBoundingClientRect() { return {left: 10}; }
    scrollIntoView() { this.seen = true; }
    choose(value) { this.value = String(value); this.onchange(); }
    click() { this.onclick(); }
  }
  for(const [,tag,id] of html.matchAll(/<([a-z]+)[^>]*\bid="([^"]+)"/g)) ids.set(id,new Element(tag));
  const $ = id=>ids.get(id);
  $('dataset').textContent = payload;
  const addEventListener = (key,fn)=>{events[key]=fn;};
  const doc = {getElementById:$,createElement:t=>new Element(t),addEventListener};
  const context = vm.createContext({
    document:doc,window:{addEventListener},location:{hash},performance:{now:()=>now},
    requestAnimationFrame:fn=>{callback=fn;return 1;},cancelAnimationFrame:()=>{callback=null;}
  });
  script.runInContext(context);
  const run = js => vm.runInContext(js,context);
  const step = ms => { const f=callback; callback=null; now+=ms; if(f)f(now); };
  const scrub = i => { $('scrub').value=String(i); $('scrub').oninput(); };
  return {$,run,step,scrub,events,doc};
}

test('Both archived misses, one-step diagnostic and current run agree at the cursor',()=>{
  const {$,run,scrub} = fixture();
  for (const [id,channel] of [['ringCase','ring'],['middleCase','middle']]) {
    $(id).click();
    assert.equal($('digit').value,channel);
    assert.equal($('time').textContent,'3.68 s');
    assert.equal($('refValue').textContent,'413');
    assert.equal($('newValue').textContent,'403');
    assert.equal(run('stats.M2.longest'),8);
    assert.equal(run('stats.M2.onset'),null);
    assert.equal(run('stats.M2R.longest'),84);
    assert.equal(run('stats.M2R.confirmed'),500);
    assert.match($('interval').innerHTML,/Miss/);
    $('probe').checked=true; $('probe').onchange();
    assert.match($('interval').innerHTML,/Diagnostic/);
    assert.match($('chart').innerHTML,/4 5/);
    $('markers').children[0].click();
    $('signal').choose(1);
    assert.equal($('refValue').textContent,'386');
    assert.equal($('newValue').textContent,'400');
    $('markers').children[2].click();
    assert.equal(run('at'),185);
    assert.match($('interval').innerHTML,/data-field="Run now">10<\/td><td data-field="Longest">84<\/td>/);
    scrub(260);
    assert.doesNotMatch($('interval').innerHTML,/Diagnostic/);
    $('readings').children[1].click();
    assert.equal($('digit').value,'index');
    assert.equal($('probeLabel').hidden,true);
  }
});

test('Decoded traces reproduce all 8,800 CSV interval scores for all four controllers',()=>{
  const {run} = fixture();
  const actual = run('(function(){'+
    'const out=[]; for(const p of panels){if(p.spec.condition==="steady")continue;'+
    'for(const [m,digits] of Object.entries(p.modes))for(let d=0;d<5;d++){'+
    'const trace=unpack(digits[d]);for(let e=0;e<4;e++){const a=edges_ms[e],b=edges_ms[e+1]||release_ms;'+
    'const v=score(trace,a/tick_ms,b/tick_ms);out.push([p.spec.id_M2,m,names[d],a,b,v.onset,v.confirmed,'+
    'Number(v.onset!==null),v.longest,v.clipped].join(","));}}}return out;})()');
  assert.equal(actual.length,8800);
  assert.equal(scores.length,actual.length);
  for(let i=0;i<scores.length;i++) {
    const r=scores[i].split(',');
    assert.equal(actual[i],[r[1],r[3],r[4],...r.slice(5,11),r.at(-3)].join(','));
  }
});

test('All 220 scenarios and all five digits load with finite chart coordinates',()=>{
  const {$,run} = fixture(310,'#SIM-070');
  assert.equal($('digit').value,'middle');
  const all = run('panels.map(p=>p.spec.pair_id)');
  assert.equal(new Set(all).size,220);
  for(const key of all) {
    $('pair').choose(key);
    for(const ch of ['thumb','index','middle','ring','pinky']) {
      $('digit').choose(ch);
      assert.equal($('pair').value,key);
      assert.doesNotMatch($('chart').innerHTML,/NaN|Infinity|undefined|null/);
      assert.equal($('readings').children.length,5);
      assert.equal($('newValue').textContent,run('String(traces.M2R[digit][at][0])'));
    }
  }
});

test('No edge, zero delay, controller availability and challenge losses remain distinct',()=>{
  const {$,run,scrub} = fixture(315);
  $('study').choose('grid-steady');
  assert.equal($('events').children.length,3);
  assert.doesNotMatch($('summary').innerHTML,/0\/0|Miss/);
  assert.doesNotMatch($('interval').innerHTML,/Miss/);
  $('study').choose('grid-disturbed');
  $('reference').choose('M1');
  assert.match($('summary').innerHTML,/<td>0 ms<\/td>/);
  $('reference').choose('M0');
  for(const v of ['full','hold','interval','detail']) {
    $('view').choose(v);
    for(let k=0;k<5;k++) {
      $('signal').choose(k);
      assert.doesNotMatch($('chart').innerHTML,/NaN|Infinity|undefined|null/);
      if(k===1)assert.equal($('refValue').textContent,'—');
    }
  }
  $('stress').onclick({target:{dataset:{jump:'5'}}});
  assert.equal($('study').value,'challenge-1.75');
  assert.equal($('reference').value,'M2');
  assert.doesNotMatch($('reference').innerHTML,/M0|M1/);
  assert.match($('groupNote').textContent,/M2 alone in 2/);
  for(let i=0;i<14;i++){
    $('changes').onclick({target:{dataset:{jump:String(i)}}});
    const gained=run('data.changes['+i+'].outcome==="gained"');
    assert.equal(run('stats.M2R.onset!==null'),gained);
    assert.equal(run('stats.M2.onset===null'),gained);
    if(!gained)assert.ok(run('stats.M2R.clipped')>0);
  }
  scrub(570);
  assert.equal($('gap').textContent,'Gap change 0 mm');
  assert.match($('window').textContent,/Release/);
});

test('Playback, 20 ms steps, keyboard, drag, resize, page hiding and restart',()=>{
  const {$,run,step,scrub,events,doc} = fixture();
  const key = (key,tagName='BODY')=>events.keydown({key,target:{tagName},preventDefault(){}});
  $('play').click(); step(200);
  assert.equal($('time').textContent,'3.78 s');
  $('speed').value='2'; step(100);
  assert.equal($('time').textContent,'3.98 s');
  key(' ');
  step(200);
  assert.equal(run('playing'),false);
  key('ArrowRight'); key('ArrowLeft','INPUT');
  assert.equal($('time').textContent,'4.00 s');
  $('previous').click();
  assert.equal($('time').textContent,'3.98 s');
  $('view').choose('full');
  const chart=$('chart');
  chart.onpointerdown({button:0,pointerId:2,clientX:-5});
  assert.equal(run('at'),0);
  chart.onpointermove({pointerId:3,clientX:1200});
  assert.equal(run('at'),0);
  chart.onpointermove({pointerId:2,clientX:1200});
  chart.onpointerup({pointerId:2});
  assert.equal(run('at'),649);
  chart.clientWidth=301;events.resize();
  assert.match(chart.attrs.viewBox,/301/);
  $('play').click();
  assert.equal(run('at'),0);
  doc.hidden=true; events.visibilitychange();
  assert.equal(run('playing'),false);
  scrub(648);
  $('play').click();step(40);
  assert.equal(run('at'),649);
  assert.equal(run('playing'),false);
  $('view').choose('hold');
  assert.equal(run('at'),70);
  $('events').children[2].click();
  assert.equal($('time').textContent,'3.20 s');
});
