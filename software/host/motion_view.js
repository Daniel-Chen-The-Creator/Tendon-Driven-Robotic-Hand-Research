"use strict";

const labels = {
  F410: "Fixed 410", F425: "Fixed 425", F455: "Fixed 455",
  M2P: "Predictive", M2R: "Revised", M1: "Contact stop", M0: "Fixed closure",
  M3: "Marker feedback"
};
const profiles = {
  primary: "Primary comparison", replication: "Replication", lag80: "80 ms marker delay",
  noise250: "Marker noise ±250 µm", bias_minus: "Marker bias −150 µm",
  bias_plus: "Marker bias +150 µm", interrupted: "Two marker outages",
  blind: "No marker", fsr_minus: "FSR drift −12 counts", fsr_plus: "FSR drift +12 counts",
  early: "Pull at 2.40 s", late: "Pull at 4.60 s", strong: "1.05 N pull"
};
const units = {2:"mm", 3:"mm", 4:"°", 6:"mm", 7:"ADC", 9:"N", 14:"ADC", 19:"‰"};
const missing = -99999;
const count = 650, fields = 34;
const clamp = (value,lo,hi) => Math.max(lo,Math.min(value,hi));
const timeText = ms => (ms/1000).toFixed(2)+" s";
const at = (arr,i,col) => arr[i*fields+col];
const key = (block,load,placement,arm) => ["primary",block,load,placement,arm].join("-");
const eventFrame = (...events) => {
  const times=events.filter(v=>v!==null);
  return times.length ? Math.ceil(Math.min(...times)/20) : null;
};

async function decode(trial) {
  const bytes = Uint8Array.from(atob(trial.bytes), c => c.charCodeAt(0));
  const input = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  const view = new DataView(await new Response(input).arrayBuffer());
  if (view.byteLength !== count*fields*4) throw new Error("Invalid trajectory length.");
  const values = Int32Array.from({length:count*fields}, (_,i) => view.getInt32(i*4,true));
  for (let i=0;i<count;i++) if (at(values,i,0)!==i*20) throw new Error("Invalid frame time.");
  return values;
}

function signal(arr,i,type,digit) {
  const value=at(arr,i,type+([9,14,19].includes(type)?digit:0));
  if ((type===7 && value===0) || value===missing) return null;
  return [2,3,4,6,9].includes(type) ? value/1000 : value;
}

function series(arr,type,digit) {
  return Array.from({length:count},(_,i)=>signal(arr,i,type,digit));
}

function exportText(names,arrays,columns) {
  const lines=["trial,"+columns.join(",")];
  for (let j=0;j<arrays.length;j++) {
    for (let i=0;i<count;i++) {
      lines.push(names[j]+","+arrays[j].subarray(i*fields,(i+1)*fields).join(","));
    }
  }
  return lines.join("\r\n")+"\r\n";
}

function boot(data) {
  const $ = id=>document.getElementById(id);
  const title = arm => arm+" · "+labels[arm];
  function options(id, entries, choice) {
    const el=$(id);
    for (const [value,text] of entries) el.add(new Option(text,value));
    el.value=choice;
  }
  options("block",data.blocks.map(b=>[b.key,b.key+" · "+Math.round(b.mass*1000)+" g"]),"B");
  options("placement",data.placements.map(p=>[p,p]),data.placements[0]);
  options("arm",["F410","F425","F455","M2P","M2R","M1","M0"].map(a=>[a,title(a)]),"F410");
  options("load",[["steady","Steady"],["pull","Pull"]],"pull");
  options("digit",data.digits.map((d,i)=>[String(i),d[0].toUpperCase()+d.slice(1)]),"0");
  options("protocol",Object.entries(profiles),"primary");
  let frame=170, pair=null, version=0, animation=null, start=0, startAt=0;
  let cursor=null, scale=null;
  const pose = [$("m3").querySelector("svg"),$("ref").querySelector("svg")];
  const chart=$("chart");

  function groups() {
    const name=$("protocol").value;
    const text=name==="primary"
      ? "3,200 cycles · 20 placements × 10 blocks × 2 load histories per mode"
      : "240 cycles · 20 independent placements × 4 blocks under pull per mode";
    const extra = {
      fsr_minus:"FSR noise ±8 counts, 40 ms delay and a linear ramp to −12 counts.",
      fsr_plus:"FSR noise ±8 counts, 40 ms delay and a linear ramp to +12 counts.",
      interrupted:"Marker acquisition absent during 1.40–1.70 s and 3.10–3.50 s."
    };
    $("units").textContent=text+(extra[name]?" · "+extra[name]:"");
    $("groups").innerHTML=["M3","F410","F425","F455","M2P","M2R","M1","M0"].map(arm=>{
      const r=data.summary[name+"/"+arm];
      return r?'<tr class="'+(arm==="M3"?"emph":"")+'"><td>'+title(arm)+'</td><td>'+
        r.within_5mm+' / '+r.n+'</td><td>'+r.caught+'</td><td>'+r.mean_max_drop_mm.toFixed(2)+
        ' mm</td><td>'+r.mean_peak_finger_normal_n.toFixed(2)+' N</td></tr>':"";
    }).join("");
  }

  function stop() {
    if (animation!==null) cancelAnimationFrame(animation);
    animation=null;
    $("play").textContent="Play";
  }
  function move(i) {
    stop();
    frame=clamp(Math.round(i),0,count-1);
    if (pair) paint();
  }
  function play() {
    if (!pair) return;
    if (animation!==null) {stop();return;}
    if (frame===count-1) frame=0;
    start=performance.now();
    startAt=frame;
    $("play").textContent="Pause";
    function advance(now) {
      const tick=Math.min(count-1,startAt+Math.floor(Math.max(0,now-start)*Number($("speed").value)/20));
      if (frame!==tick) {frame=tick;paint();}
      if (frame===count-1) stop();
      else animation=requestAnimationFrame(advance);
    }
    paint();
    animation=requestAnimationFrame(advance);
  }

  function event(id,tick) {
    $(id).disabled=tick===null;
    $(id).title=tick===null?"No event in this pair":timeText(tick*20);
    $(id).onclick=()=>{if(tick!==null) move(tick);};
  }
  async function select() {
    stop();
    const token=++version, arm=$("arm").value, load=$("load").value;
    const b=data.blocks.find(o=>o.key===$("block").value);
    const names=["M3",arm].map(a=>key(b.key,load,$("placement").value,a));
    const records=names.map(n=>data.trials[n]);
    pair=null;
    $("status").textContent="Reading the local trajectories…";
    $("download").disabled=$("play").disabled=true;
    try {
      const arrays=await Promise.all(records.map(decode));
      if (version!==token) return;
      pair={names,records,arrays,arm,load,b};
      $("meta").textContent="Block "+b.key+" · "+Math.round(b.width*1000)+" × "+Math.round(b.height*1000)+
        " mm · friction coefficient "+b.mu+" · "+(load==="pull"?"0.70 N for 200 ms":"gravity only during HOLD");
      $("armHeading").textContent=title(arm);
      $("refLegend").textContent=arm;
      $("pull").disabled=$("pulseLegend").hidden=load==="steady";
      event("trigger",eventFrame(records[0].trigger_ms));
      event("cross",eventFrame(...records.map(r=>r.crossing_ms)));
      event("catch",eventFrame(...records.map(r=>r.catch_ms)));
      $("download").disabled=$("play").disabled=false;
      plot();
      paint();
    } catch(e) {
      if (token===version) {
        pair=null;
        $("status").textContent="Could not decode the selected data. Open this local file in a browser with gzip DecompressionStream support. "+e.message;
      }
    }
  }

  function diagram(j) {
    const b=pair.b, values=pair.arrays[j];
    const read=k=>at(values,frame,k);
    const w=1000*b.width, h=1000*b.height, x=80+read(2)/1000;
    const y=55+read(3)/1000, ink=j?"#101317":"#166594";
    const alt=j?"#e8ebef":"#cbe9ff";
    let svg='<rect x="'+(80-w/2)+'" y="'+(55-h/2)+'" width="'+w+'" height="'+h+
      '" fill="none" stroke="#8697a6" stroke-dasharray="2 3" rx="2"/>';
    svg+='<g transform="translate('+x+' '+y+') rotate('+(read(4)/1000)+')">'+
      '<rect x="'+(-w/2)+'" y="'+(-h/2)+'" width="'+w+'" height="'+h+'" fill="'+alt+
      '" stroke="'+ink+'" stroke-width="1.5" rx="3"/><path d="M-7 0h14M0 -7v14" stroke="'+ink+'"/>'+
      '<circle r="2" fill="'+ink+'"/></g>';
    const heights=[-4,-21,-7,7,21,-16,16];
    heights.forEach((d,i)=>{
      const sign=i===0||i>4?-1:1, pad=80+sign*(w/2+5);
      const value=i<5?read(9+i)/1000:0;
      const r=i<5?2.3+Math.min(value*1.7,3.8):3;
      svg+='<line x1="'+pad+'" x2="'+(pad+sign*19)+'" y1="'+(55+d)+'" y2="'+(55+d)+
        '" stroke="#b2c1cc" stroke-width="2.5"/><circle cx="'+pad+'" cy="'+(55+d)+'" r="'+r+
        '" stroke="'+(i<5?ink:"#8999a6")+'" fill="'+(value>0?ink:"#fff")+'"/>';
    });
    const supported=frame<70||frame>=570||read(5);
    if (supported) svg+='<path d="M'+(x-w/2-4)+' '+(y+h/2+3)+'h'+(w+8)+'" stroke="'+ink+'" stroke-width="3"/>';
    if (read(1)>0) svg+='<path d="M134 25v27m-5 -6 5 6 5 -6" fill="none" stroke="'+ink+'" stroke-width="2"/>';
    svg+='<line x1="30" x2="130" y1="'+(75+h/2+3)+'" y2="'+(75+h/2+3)+'" stroke="#8999a6" stroke-dasharray="3 4"/>';
    pose[j].innerHTML=svg;
  }

  function plot() {
    if (!pair) return;
    const type=Number($("trace").value),digit=Number($("digit").value);
    $("digit").hidden=![9,14,19].includes(type);
    $("ruleLegend").hidden=type!==3;
    const w=Math.max(260,chart.clientWidth),h=Math.max(130,chart.clientHeight);
    const left=45, right=w-19, top=14,bottom=h-26;
    const lines=pair.arrays.map(a=>series(a,type,digit));
    const vals=lines.flat().filter(v=>v!==null);
    let lo=Math.min(0,...vals),hi=Math.max(1,...vals);
    if (type===3) hi=Math.max(5,hi);
    if (type===7) {lo=390;hi=460;}
    if (type===19) hi=600;
    const step=Math.max(.001,(hi-lo)/4);
    const x=i=>left+i*(right-left)/(count-1);
    const y=v=>bottom-(v-lo)*(bottom-top)/(hi-lo);
    scale={x,y,left,right,lines,type};
    chart.setAttribute("viewBox","0 0 "+w+" "+h);
    chart.setAttribute("aria-label",$("trace").selectedOptions[0].text+" in "+units[type]+" by time in seconds");
    let svg='<g font-size="11" fill="#50606f">';
    if (pair.load==="pull") svg+='<rect x="'+x(160)+'" width="'+(x(170)-x(160))+'" y="'+top+'" height="'+(bottom-top)+'" fill="#d4ecff"/>';
    for (let k=0;k<=4;k++) {
      const v=lo+k*step;
      svg+='<line x1="'+left+'" x2="'+right+'" y1="'+y(v)+'" y2="'+y(v)+'" stroke="#dce3e9"/>'+
        '<text text-anchor="end" x="'+(left-6)+'" y="'+(y(v)+4)+'">'+Number(v.toFixed(step<.1?3:step<2?2:1))+'</text>';
    }
    for (let t=0;t<=12;t+=w<480?3:2) {
      svg+='<text x="'+x(t*50)+'" y="'+(h-6)+'" text-anchor="middle">'+t+' s</text>';
    }
    for (const t of [70,570]) svg+='<line x1="'+x(t)+'" x2="'+x(t)+'" y1="'+top+'" y2="'+bottom+'" stroke="#b2c1cc" stroke-dasharray="2 4"/>';
    if (type===3) svg+='<line x1="'+left+'" x2="'+right+'" y1="'+y(5)+'" y2="'+y(5)+'" stroke="#6c7e8d" stroke-dasharray="6 4"/>';
    for (const j of [1,0]) {
      let path="",moveTo=true;
      lines[j].forEach((v,i)=>{
        if (v===null) {moveTo=true;return;}
        path+=(moveTo?"M":"L")+x(i).toFixed(2)+" "+y(v).toFixed(2);
        moveTo=false;
      });
      svg+='<path fill="none" d="'+path+'" stroke="'+(j?"#101317":"#166594")+
        '" stroke-width="'+(j?2.8:1.9)+'" stroke-linejoin="round"/>';
    }
    chart.innerHTML=svg+'</g><g id="cursor"></g>';
    cursor=$("cursor");
    drawCursor();
  }

  function drawCursor() {
    if (!scale || !cursor || !pair) return;
    const {x,y,lines,type}=scale;
    const position=x(frame);
    const fmt=v=>v===null?"—":v.toFixed([2,3,4,6,9].includes(type)?2:0)+" "+units[type];
    let svg='<line x1="'+position+'" x2="'+position+'" y1="4" y2="'+(chart.clientHeight-22)+'" stroke="#50606f"/>';
    lines.forEach((r,j)=>{
      if (r[frame]!==null) svg+='<circle cx="'+position+'" cy="'+y(r[frame])+'" r="4" fill="'+
        (j?"#101317":"#166594")+'" stroke="white" stroke-width="1.4"/>';
    });
    cursor.innerHTML=svg;
    $("live").textContent="M3  "+fmt(lines[0][frame])+"  /  "+pair.arm+"  "+fmt(lines[1][frame]);
  }

  function paint() {
    const ms=frame*20;
    $("seek").value=frame;
    $("seek").setAttribute("aria-valuetext",timeText(ms));
    $("clock").textContent=timeText(ms);
    $("phase").textContent=frame<70?"Supported":frame>=570?"Release":
      pair.arrays.every(a=>at(a,frame,5))?"Caught":(at(pair.arrays[0],frame,1)?"Pull":"Free hold");
    pair.arrays.forEach((a,j)=>{
      const suffix=j?"B":"A", r=pair.records[j], ref=at(a,frame,7);
      const caught=at(a,frame,5);
      $("z"+suffix).textContent=(at(a,frame,3)/1000).toFixed(2);
      $("ref"+suffix).textContent=caught?"Caught at "+timeText(r.catch_ms):
        frame>=570?"Support restored":ref?"Reference "+ref+" ADC":labels[pair.arm];
      let load=0;
      for (let k=9;k<14;k++) load+=at(a,frame,k);
      $("force"+suffix).textContent="Digit sum "+(load/1000).toFixed(2)+" N";
      $("result"+suffix).textContent="Trial peak "+r.max_drop_mm.toFixed(2)+" mm";
      diagram(j);
    });
    const r=pair.records[0], z=at(pair.arrays[0],frame,6);
    $("status").textContent="Marker "+(z===missing?"unavailable":(z/1000).toFixed(3)+" mm")+
      " · "+(r.trigger_ms===null?"No M3 activation during free motion":"First M3 activation "+timeText(r.trigger_ms))+
      " · Pull "+(at(pair.arrays[0],frame,1)/1000).toFixed(2)+" N";
    const fmt=(c,v)=>c===24&&v===-1?"—":c===29?["—","R","S","R + S"][v]:c===9?(v/1000).toFixed(2):String(v);
    $("signals").innerHTML=data.digits.map((name,i)=>"<tr><td>"+name[0].toUpperCase()+name.slice(1)+"</td>"+
      [14,24,19,9,29].map(c=>"<td><span class='motion'>"+fmt(c,at(pair.arrays[0],frame,c+i))+
      "</span> / "+fmt(c,at(pair.arrays[1],frame,c+i))+"</td>").join("")+"</tr>").join("");
    drawCursor();
  }

  for (const id of ["block","placement","load","arm"]) $(id).onchange=select;
  for (const id of ["digit","trace"]) $(id).onchange=plot;
  for (const b of document.querySelectorAll("[data-time]")) b.onclick=()=>move(Number(b.dataset.time)/20);
  $("protocol").onchange=groups;
  $("play").onclick=play;
  $("prev").onclick=()=>move(frame-1);
  $("next").onclick=()=>move(frame+1);
  $("speed").onchange=()=>{if(animation!==null){stop();play();}};
  $("seek").oninput=()=>move(+$("seek").value);
  $("download").onclick=()=>{
    if (!pair) return;
    const text=exportText(pair.names,pair.arrays,data.fields);
    const file=new Blob([text],{type:"text/csv;charset=utf-8"});
    const link=document.createElement("a");
    link.href=URL.createObjectURL(file);
    link.download=pair.names[0]+"-vs-"+pair.arm+".csv";
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),2000);
  };
  function seek(e) {
    if (!scale || !pair) return;
    const x=e.clientX-chart.getBoundingClientRect().left;
    move((x-scale.left)/(scale.right-scale.left)*(count-1));
  }
  chart.onpointerdown=e=>{chart.setPointerCapture(e.pointerId);seek(e);};
  chart.onpointermove=e=>{if(chart.hasPointerCapture(e.pointerId)) seek(e);};
  document.addEventListener("keydown",e=>{
    if (e.metaKey||e.ctrlKey||e.altKey||/INPUT|SELECT|BUTTON|SUMMARY/.test(e.target.tagName)) return;
    if (e.code==="Space") {e.preventDefault();play();}
    if (e.code==="ArrowLeft" || e.code==="ArrowRight") {
      e.preventDefault();
      move(frame+(e.code==="ArrowRight"?1:-1)*(e.shiftKey?10:1));
    }
  });
  document.addEventListener("visibilitychange",()=>{if(document.hidden) stop();});
  window.addEventListener("resize",plot);
  groups();
  select();
}

if (typeof document!=="undefined") boot(JSON.parse(document.getElementById("motion").textContent));
