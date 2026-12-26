// Exercise the actual embedded program without a browser, server or device.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const dir = path.resolve(__dirname, '../../results/simulation');
const file = fs.readFileSync(path.join(dir, 'mechanics/replay.html'), 'utf8');
const payload = file.split('<script id="study" type="application/json">')[1].split('</script>')[0];
const code = new vm.Script(file.split('<script>')[1].split('</script>')[0]);

function setup(width = 720) {
  const elements = new Map(), events = {};
  let now = 0, next = null;
  class Element {
    constructor(tag) {
      this.tagName = tag.toUpperCase();
      this.value = '';
      this.attrs = {};
      this.clientWidth = width;
      this.clientHeight = 244;
      this.dataset = {};
    }
    set innerHTML(markup) {
      this.content = markup;
      if (markup.includes('id="cursor"')) elements.set('cursor', new Element('g'));
    }
    get innerHTML() {return this.content;}
    setAttribute(name, value) {this.attrs[name] = String(value);}
    getBoundingClientRect() {return {left:20, width};}
    setPointerCapture(id) {this.pointer=id;}
    hasPointerCapture(id) {return this.pointer===id;}
    choose(value) {this.value=String(value);this.onchange();}
  }
  for(const [,tag,id] of file.matchAll(/<([a-z]+)[^>]*\bid="([^"]+)"/g))elements.set(id,new Element(tag));
  const $=id=>elements.get(id);
  $('study').textContent=payload;
  $('speed').value='1';
  const addEventListener=(type,handler)=>{events[type]=handler;};
  const context = vm.createContext({document:{getElementById:$,addEventListener},window:{addEventListener},
    Blob,Response,DecompressionStream,atob,performance:{now:()=>now},
    requestAnimationFrame:fn=>{next=fn;return 1;},cancelAnimationFrame:()=>{next=null;}});
  code.runInContext(context);
  const run=script=>vm.runInContext(script,context);
  async function loaded() {
    await run('loading');
    assert.equal($('loadError').hidden,true,$('loadError').textContent);
    assert.equal(run('ready'),true);
  }
  const jump=dataset=>events.click({target:{closest:()=>({dataset})}});
  const advance=ms=>{now+=ms;const fn=next;next=null;if(fn)fn(now);};
  return {$,run,loaded,jump,advance,events};
}

test('Paired block trajectories, display precision, playback and support boundaries',async()=>{
  const {$,run,loaded,jump,advance,events}=setup();
  await loaded();
  assert.equal(run('key'),'B-pull-V1-1');
  assert.equal($('time').textContent,'3.30 s');
  assert.match($('stats').innerHTML,/12.12/);
  assert.equal($('state').textContent,'Pulling');
  $('play').onclick();
  advance(100);
  assert.equal($('state').textContent,'Caught');
  assert.equal($('time').textContent,'3.40 s');
  jump({controller:'M0'});
  assert.equal(run('playing'),false);
  assert.equal($('state').textContent,'Free');
  jump({finger:'ring'});
  assert.equal(run('digit'),'ring');
  $('window').choose('lift');
  assert.equal(run('at'),60);
  $('chart').onpointerdown({clientX:10000,pointerId:9});
  assert.equal(run('at'),115);
  $('chart').onpointermove({clientX:0,pointerId:9});
  assert.equal(run('at'),60);
  jump({time:'570'});
  assert.equal($('window').value,'full');
  assert.equal($('state').textContent,'Removed');
  $('home').onclick();
  events.keydown({target:{tagName:'BODY'},key:'ArrowRight',preventDefault(){}});
  assert.equal(run('at'),1);
  $('scrub').value='648';
  $('scrub').oninput();
  $('play').onclick();
  advance(25);
  assert.equal(run('at'),649);
  assert.equal(run('playing'),false);
});

test('All plot choices and a second selection during decompression',async()=>{
  const {$,run,loaded,events,jump}=setup(294);
  await loaded();
  $('stress').choose(13);
  $('condition').choose('steady');
  $('placement').choose('V2-3');
  await loaded();
  assert.equal(run('key'),'I13-B-steady-V2-3');
  assert.equal(run('Object.keys(traces).join()'),'M2R,M2P');
  for(const measure of ['normal','slip','adc','closure','drop']) {
    $('signal').choose(measure);
    assert.doesNotMatch($('chart').innerHTML,/NaN|undefined|Infinity/);
  }
  $('object').choose('D');
  await loaded();
  assert.equal(run('key'),'D-steady-V2-3');
  assert.equal($('stressLabel').hidden,true);
  $('response').onclick();
  await loaded();
  assert.equal(run('key'),'U200-03-V2-3');
  jump({scale:'225'});
  await loaded();
  $('stress').choose(0);
  await loaded();
  assert.equal(run('key'),'U225-00-V2-3');
  jump({time:'350'});
  assert.equal(run('at'),350);
  assert.equal($('window').value,'350');
  for(const measure of ['adc','closure','filtered','error']) {
    $('signal').choose(measure);
    events.resize();
    assert.doesNotMatch($('chart').innerHTML+' '+$('stats').innerHTML,/NaN|undefined|Infinity/);
  }
  $('movement').onclick();
  await loaded();
  assert.equal(run('key'),'D-steady-V2-3');
});

test('Every compressed sensor trace reproduces both interval scores and travel flags',async()=>{
  const {run,loaded}=setup();
  await loaded();
  const db=run('data'),decode=run('decode'),score=run('score');
  const intervals=fs.readFileSync(path.join(dir,'robustness/intervals.csv'),'utf8').trim().split(/\r?\n/).slice(1);
  const expected=new Map(intervals.map(line=>{
    const [,pair,mode,digit,start,end,plant,input,clips]=line.split(',');
    return [[pair,mode,digit,start].join(), [end,plant,input,clips].join()];
  }));
  const bounds=[160,260,350,450,570];
  assert.equal(expected.size,67200);
  for(const [pair,modes] of Object.entries(db.signals))for(const [mode,bin] of Object.entries(modes)) {
    const s=await decode(bin,false);
    for (const d of db.names)for(let i=0;i<4;i++) {
      const a=bounds[i],b=bounds[i+1];
      const key=[pair,mode,d,a*20].join();
      const clipped=s['flags_'+d].slice(a,b).filter(v=>v&2).length;
      const result=[b*20,score(s['plant_'+d],a,b),score(s['observed_'+d],a,b),clipped].join();
      assert.equal(result,expected.get(key),key);
      expected.delete(key);
    }
  }
  assert.equal(expected.size,0);
});

test('All mechanical trajectories respect substep outcomes and the catch plane',async()=>{
  const {run,loaded}=setup();
  await loaded();
  const db=run('data'),decode=run('decode');
  let count=0;
  for(const [trial,modes] of Object.entries(db.motion))for(const [m,bin] of Object.entries(modes)) {
    const f=await decode(bin,true);
    const [peak,crossed,caught,,slip]=db.outcomes[trial][m];
    assert.ok(Math.max(...f.drop_mm)<=peak+.00051);
    assert.equal(f.caught.indexOf(1),caught===null?-1:Math.ceil(caught/20));
    assert.equal(crossed===null,peak<=5);
    for(const d of db.names){
      assert.equal(f['closure_'+d][649],0);
      assert.ok(f['slip_mm_'+d][649]<=slip+.00501);
    }
    count++;
  }
  assert.equal(count,1680);
});
