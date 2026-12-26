// Optional Node test of the exported replay's event handlers with a small DOM test double.
// Browser layout and native input behavior still require separate visual checks.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const html = fs.readFileSync(path.resolve(__dirname, '../../results/simulation/comparison/replay.html'), 'utf8');
const payload = html.match(/id="dataset" type="application\/json">([^<]+)<\/script>/)[1];
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const data = JSON.parse(payload);
const modes = ['M0', 'M1', 'M2'];

function fixture(width = 850) {
  const ids = new Map(), listeners = {};
  let animation, now = 0;
  class Element {
    constructor(tag) {
      this.tag = tag;
      this.children = [];
      this.parts = {};
      this.style = {};
      this.attrs = {};
      this.clientWidth = width;
      this.clientHeight = 229;
      this.dataset = new Proxy({}, {set: (obj, key, val) => {obj[key] = String(val); return true;}});
    }
    get lastChild() { return this.children.at(-1); }
    set innerHTML(markup) {
      this.markup = markup;
      for (const [, id] of markup.matchAll(/id="([^"]+)"/g)) ids.set(id, new Element('svg'));
      if (this.tag === 'button') {
        this.children = Array.from({length: 5}, () => new Element('span'));
      }
    }
    append(el) {
      this.children.push(el); el.parentNode = this;
      if (el.id) ids.set(el.id, el);
    }
    replaceChildren() { this.children = []; }
    querySelector(selector) { return this.parts[selector] ??= new Element(selector); }
    querySelectorAll(tag) { return this.children.filter(el => el.tag === tag); }
    add(option) { this.append(option); }
    setAttribute(key, value) { this.attrs[key] = String(value); }
    click() { this.onclick(); }
    getBoundingClientRect() { return {left: 75}; }
    setPointerCapture(id) { this.pointer = id; }
    hasPointerCapture(id) { return this.pointer === id; }
  }
  const $ = id => ids.get(id);
  for (const [, tag, id] of html.matchAll(/<([a-z]+)[^>]*\bid="([^"]+)"/g)) ids.set(id, new Element(tag));
  $('dataset').textContent = payload;
  $('speed').value = '1';
  for (const id of ['condition', 'signal']) {
    const controls = html.split('id="'+id+'"')[1].split('</div>')[0];
    for (const [, value] of controls.matchAll(/data-value="([^"]+)"/g)) {
      const b = new Element('button'); b.dataset.value = value; $(id).append(b);
    }
  }
  const monitors = Array.from({length: 3}, () => {
    const el = new Element('div'); el.append(new Element('span')); return el;
  });
  const context = vm.createContext({
    document: {getElementById: $, createElement: tag => new Element(tag),
               querySelectorAll: selector => selector === '.mini' ? monitors : []},
    window: {addEventListener: (name, fn) => listeners[name] = fn},
    Option: class {constructor(text, value) {Object.assign(this, {text, value});}},
    performance: {now: () => now},
    requestAnimationFrame: cb => {animation = cb; return 1;},
    cancelAnimationFrame: () => {animation = null;},
  });
  vm.runInContext(script, context, {timeout: 3000});
  const jump = label => $('events').children.find(b => b.textContent === label).click();
  const advance = ms => {now += ms; animation(now);};
  return {$, jump, advance, monitors, listeners};
}

test('Every scene and digit selects the correct contact time and raw readings', () => {
  const {$, monitors} = fixture();
  assert.equal($('scene').children.length, 20);
  for (const b of $('condition').children) {
    b.click();
    const condition = b.dataset.value;
    assert.equal($('events').querySelectorAll('button').length, condition === 'disturbed' ? 8 : 4);
    for (const [i, scene] of data.scenes[condition].entries()) {
      $('scene').value = i; $('scene').onchange();
      for (let f = 0; f < 5; f++) {
        $('finger').children[f].click();
        $('events').children[1].click();
        const t = scene.M2.metrics[f].contact_confirm_ms;
        assert.equal(Number($('seek').value), t / data.meta.tick_ms);
        assert.equal($('status').textContent, 'Contact');
        for (const [m, mode] of modes.entries()) {
          const sample = scene[mode].digits[f][t / data.meta.tick_ms];
          assert.equal(Number(monitors[m].querySelector('b').textContent), sample[2]);
          const row = $('digits').children[m].querySelectorAll('button')[f];
          assert.equal(Number(row.children[3].textContent), sample[1]);
          assert.equal(Number(row.querySelector('b').textContent), sample[2]);
        }
      }
    }
  }
});

test('Play, speed, seek, drag, release and replay work at both chart widths', () => {
  for (const width of [312, 850]) {
    const {$, jump, advance, listeners} = fixture(width);
    $('play').click(); assert.equal($('time').textContent, '0.00 s');
    $('speed').value = '2'; advance(1600); assert.equal($('time').textContent, '3.20 s');
    $('play').click(); assert.match($('phase').textContent, /\+0.65 mm/);
    jump('Restore 1'); assert.equal($('time').textContent, '5.20 s');
    jump('Gap -0.55 mm'); assert.equal($('time').textContent, '7.00 s');
    $('signal').children[1].click(); assert.match($('plotTitle').textContent, /Closure/);
    const svg = $('chart'); assert.equal((svg.markup.match(/<polyline/g) || []).length, 3);
    svg.onpointerdown({pointerId: 5, clientX: 75+36});
    assert.equal($('time').textContent, '0.00 s');
    svg.onpointermove({pointerId: 5, clientX: 75+width});
    assert.equal($('time').textContent, '12.98 s');
    $('seek').value = '70'; $('seek').oninput(); assert.equal($('time').textContent, '1.40 s');
    listeners.keydown({key: 'ArrowLeft', target: {closest: () => null}, preventDefault() {}});
    assert.equal($('time').textContent, '1.38 s');
    jump('Release'); assert.equal($('status').textContent, 'Inactive');
    $('play').click(); advance(1000); assert.match($('play').textContent, /Replay/);
    $('play').click(); assert.equal($('time').textContent, '0.00 s');
    $('condition').children[1].click(); assert.doesNotMatch(svg.markup, /0.65 mm/);
    assert.match($('scope').textContent, /Steady/);
  }
});
