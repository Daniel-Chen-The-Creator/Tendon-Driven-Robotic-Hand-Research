// Compare the embedded offline replay against every retained integer in the archived CSV.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const vm = require('node:vm');

const dir = path.resolve(__dirname, '../../results/simulation/motion');
const read = name => fs.readFileSync(path.join(dir, name),'utf8');
const html = read('replay.html');
const study = JSON.parse(html.split('<script id="motion" type="application/json">')[1].split('</script>')[0]);
const code = html.split('<script>')[1].split('</script>')[0];
const sandbox = {Blob, Response, DecompressionStream, atob};
const {decode,signal,series,exportText,key,eventFrame} =
  vm.runInNewContext(code+'\n({decode,signal,series,exportText,key,eventFrame})', sandbox);

test('All 320 M3 panel records match 208,000 archived frames and the source program',async()=>{
  assert.equal(code,fs.readFileSync(path.resolve(__dirname,'../host/motion_view.js'),'utf8'));
  assert.ok(html.includes("connect-src 'none'"));
  assert.doesNotMatch(html,/<script[^>]*\bsrc=|<link[^>]*\bhref=|fetch\(/i);
  assert.equal(Object.keys(study.trials).length,320);
  const csv=zlib.gunzipSync(fs.readFileSync(path.join(dir,'traces.csv.gz'))).toString('utf8');
  const lines=csv.trimEnd().split('\n');
  assert.equal(lines[0],'trial,'+study.fields.join(','));
  assert.equal(lines.length,208001);
  let line=1;
  for(const [name,trial] of Object.entries(study.trials)) {
    const raw=await decode(trial);
    const chunk=exportText([name],[raw],study.fields).trimEnd().split('\r\n');
    assert.equal(chunk[0],lines[0]);
    assert.equal(chunk.length,651);
    for(let i=1;i<chunk.length;i++)assert.equal(chunk[i],lines[line++]);
  }
  assert.equal(line,lines.length);
});

test('Every named paired scene and aggregate score resolves',()=>{
  const rows=read('summary.csv').trim().split(/\r?\n/);
  const columns=rows.shift().split(',');
  let n=0;
  for(const line of rows) {
    const cells=line.split(',');
    const r=Object.fromEntries(columns.map((field,i)=>[field,cells[i]]));
    if(r.block!=='all'||r.load!=='all'||r.protocol==='fine')continue;
    const actual=study.summary[r.protocol+'/'+r.arm];
    for(const k in actual)assert.equal(actual[k],Number(r[k]));
    n++;
  }
  assert.equal(n,44);
  assert.equal(Object.keys(study.summary).length,n);
  for (const b of study.blocks) for(const load of study.loads) for(const p of study.placements) {
    for(const arm of study.arms) assert.ok(study.trials[key(b.key,load,p,arm)]);
  }
});

test('Event rounding, marker censoring and column offsets preserve displayed measurements',async()=>{
  const m=study.trials[key('B','pull','V1-3','M3')];
  const f=study.trials[key('B','pull','V1-3','F410')];
  const a=await decode(m),b=await decode(f);
  assert.equal(eventFrame(m.trigger_ms),73);
  assert.equal(eventFrame(m.crossing_ms,f.crossing_ms),163);
  assert.equal(eventFrame(m.catch_ms,f.catch_ms),null);
  assert.equal(eventFrame(0,null),0);
  assert.equal(signal(a,70,6,0),null);
  assert.equal(signal(a,570,6,0),null);
  assert.equal(signal(a,73,7,0),422);
  assert.equal(signal(a,170,7,0),455);
  assert.equal(signal(b,170,7,0),410);
  assert.ok(signal(a,170,3,0)<5 && signal(b,170,3,0)>5);
  assert.equal(series(a,3,0).length,650);
  for(let d=0;d<5;d++) {
    assert.equal(signal(a,73,9,d),a[73*34+9+d]/1000);
    assert.equal(signal(a,70,14,d),a[70*34+14+d]);
    assert.equal(signal(a,649,19,d),0);
  }
  const open=await decode(study.trials[key('A','steady','V4-3','M0')]);
  assert.equal(signal(open,73,7,0),null);
  const malformed=Buffer.alloc(650*34*4);
  for(const input of [malformed,malformed.subarray(4)]) {
    await assert.rejects(decode({bytes:zlib.gzipSync(input).toString('base64')}),/Invalid/);
  }
});
