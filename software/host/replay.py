"""Generate an offline, time-synchronized first-cycle replay from a validated log."""

import csv
import json
from pathlib import Path

FINGERS = ("thumb", "index", "middle", "ring", "pinky")
STATES = ("OPEN", "APPROACH", "CONTACT", "HOLD", "RELEASE", "FAULT")


def write_replay(csv_path: Path, output_path: Path) -> None:
    """Encode numeric data only, with five ordered finger readings per frame."""
    records = {}
    with csv_path.open(encoding="utf-8", newline="") as log:
        for row in csv.DictReader(log):
            if row["cycle"] == "1":
                key = row["mode"], int(row["t_ms"]), row["finger"]
                records[key] = (STATES.index(row["state"]), int(row["command_permille"]),
                                int(row["fsr_adc"]), float(row["shaft_deg"]),
                                float(row["thumb_rotation_deg"]))

    def frame(mode, ms):
        samples = [records[mode, ms, finger] for finger in FINGERS]
        return [samples[0][4], [s[:4] for s in samples]]

    frames = [[frame(mode, ms) for ms in range(0, 13000, 20)] for mode in ("M0", "M1")]
    data = json.dumps(frames, allow_nan=False, separators=(",", ":"))
    output_path.write_text(PAGE.replace("__FRAMES__", data), encoding="utf-8")


PAGE = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>五指灵巧手 · 控制策略回放</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#f3f6f9;color:#142c40;font:15px/1.55 system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1200px;margin:auto;padding:clamp(12px,3vw,38px)}
small{font-weight:700;color:#06776d;letter-spacing:.08em}
h1{font-size:clamp(24px,3vw,34px);margin:4px 0}p{margin:0;color:#506276}
nav,section{border:1px solid #dbe3eb;border-radius:15px;background:white;padding:18px}
nav,header,.steps{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
nav{margin:20px 0 16px}input{flex:1;min-width:130px;accent-color:#06776d;cursor:pointer}
button,select{cursor:pointer;font:inherit;color:inherit;border:none;border-radius:8px;background:#edf2f6;padding:7px 13px}
button:hover,select:hover{filter:brightness(.95)}#play{color:white;background:#18364e;width:105px}
output{font:600 18px ui-monospace,monospace;min-width:7ch}
.steps{width:100%;font-size:13px;gap:8px;color:#41586d}.steps button{padding:4px 10px}
article{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
section{--ink:#b34c23;border-top:4px solid var(--ink)}section+section{--ink:#00796b}
header{justify-content:space-between}h2{font-size:21px;color:var(--ink);margin:0}
aside{color:#516578;font-size:13px}.note{font-size:14px;margin:6px 0 16px}
.grid{display:grid;grid-template-columns:58px 1fr 1fr 62px;gap:14px;align-items:center}
.scale{color:#526478;font-size:12px}.row{border-top:1px solid #e4eaf0;margin-top:9px;padding-top:9px}
.row span{display:block;font-size:12px;color:#53667a}.row span[data-state="2"],.row span[data-state="3"]{color:var(--ink);font-weight:700}
.row span[data-state="5"]{color:#ad171e}.grid>:last-child{text-align:right}
.bar{height:9px;border-radius:3px;background:#e8eef3;position:relative;margin-top:6px}
.bar i{display:block;height:100%;background:var(--ink);border-radius:3px}
.adc:after{content:"";position:absolute;left:29.3255%;top:-3px;height:15px;border-left:2px solid #75398d}
footer{margin:18px 2px;color:#495f73;font-size:14px}footer b{color:#75398d}
@media(max-width:935px){article{grid-template-columns:1fr}}
@media(max-width:520px){section,nav{padding:12px}.grid{grid-template-columns:46px 1fr 1fr 53px;gap:6px}
input{order:1;flex-basis:100%}.steps{order:2}select{margin-left:auto}.scale{font-size:11px}h2{font-size:18px}}
</style>
<main>
<small>合成数据　/　第 1 次循环　/　50 Hz</small>
<h1>五指灵巧手 · 控制策略回放</h1>
<p>比较两种策略在同一模拟场景下何时停止收紧。数据来自简化模型，未使用 CAD 动力学或实物测量。</p>
<nav aria-label="回放控制">
<button id="play">从头播放</button><output id="time"></output>
<input id="seek" type="range" min="0" max="649" step="1" aria-label="回放时间">
<select id="speed" aria-label="回放速度"><option value=".25">0.25×</option><option selected value="1">1×</option><option value="2">2×</option></select>
<div class="steps">跳至<button id="start">开始闭合</button><button id="contact">首次确认接触</button>
<button id="hold">保持阶段</button><button id="release">开始松开</button></div>
</nav>
<article>
<section><header><h2>M0　固定闭合</h2><aside></aside></header><p class="note">按预设行程收紧，记录指尖信号。</p></section>
<section><header><h2>M1　接触即停</h2><aside></aside></header><p class="note">每根手指连续 3 次读数达到 300 后，单独停止收紧。</p></section>
</article>
<footer><b>紫线标记 ADC 阈值 300。</b> 闭合指令用千分比表示，轴角为模拟的舵机相对转角。指尖读数不能直接换算为牛顿。</footer>
</main>
<script>
const data = __FRAMES__;
const $ = id => document.getElementById(id);
const states = ['张开','闭合中','已接触','保持','松开中','故障'];
const bar = '<div><strong></strong><div class="bar"><i></i></div></div>';
const panels = Array.from(document.querySelectorAll('section'));
for (const panel of panels) {
  panel.insertAdjacentHTML('beforeend','<div class="grid scale"><div>手指</div><div>闭合指令<br>0–600 ‰</div><div>指尖 ADC<br>0–1023</div><div>轴角</div></div>');
  for (const finger of ['拇指','食指','中指','无名指','小指']) {
    const row = document.createElement('div');
    row.className = 'grid row';
    row.innerHTML = '<div><b>'+finger+'</b><span></span></div>'+bar+bar+'<div></div>';
    row.children[2].lastChild.classList.add('adc');
    panel.append(row);
  }
}
const play = $('play'), seek = $('seek'), speed = $('speed');
let playing = false, preview = true, frame = 70, lastTime, position, animation;
function render(index) {
  seek.value = frame = index;
  $('time').textContent = (frame / 50).toFixed(2)+' s';
  seek.setAttribute('aria-valuetext', $('time').textContent);
  panels.forEach((panel, m) => {
    const [rotation, samples] = data[m][frame];
    panel.querySelector('aside').textContent = '拇指旋转 '+rotation.toFixed(1)+'°';
    panel.querySelectorAll('.row').forEach((row, f) => {
      const [state, cmd, adc, angle] = samples[f], tag = row.querySelector('span');
      tag.textContent = states[state]; tag.dataset.state = state;
      row.lastChild.textContent = angle.toFixed(1)+'°';
      row.querySelectorAll('strong').forEach((value, k) => {
        value.textContent = k ? adc : cmd;
        value.nextSibling.firstChild.style.width = 100*(k ? adc/1023 : cmd/600)+'%';
      });
    });
  });
}
function pauseAt(index) {
  cancelAnimationFrame(animation);
  preview = playing = false; play.textContent = index === 649 ? '重新播放' : '播放';
  render(index);
}
function tick(now) {
  position += Math.max(0, now-lastTime)*Number(speed.value)/20; lastTime = now;
  if (position >= 649) return pauseAt(649);
  if (Math.floor(position) !== frame) render(Math.floor(position));
  animation = requestAnimationFrame(tick);
}
play.onclick = () => {
  if (playing) return pauseAt(frame);
  if (frame === 649 || preview) render(0);
  playing = true; play.textContent = '暂停'; position = frame; lastTime = performance.now();
  animation = requestAnimationFrame(tick);
};
seek.oninput = () => pauseAt(Number(seek.value));
const contact = data[1].findIndex(([, samples]) => samples.some(s => s[0] === 2));
$('contact').disabled = contact < 0;
$('contact').onclick = () => pauseAt(contact);
$('start').onclick = () => pauseAt(0);
$('hold').onclick = () => pauseAt(70);
$('release').onclick = () => pauseAt(570);
render(frame);
</script></html>
"""
