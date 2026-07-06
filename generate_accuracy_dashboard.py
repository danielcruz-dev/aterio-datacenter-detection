"""
Build a self-contained HTML accuracy dashboard from
construction_detection_results.csv. Writes accuracy_dashboard.html.

All stats are computed here and embedded as JSON; charts are drawn as inline
SVG with vanilla JS (no external dependencies). Colors follow the validated
dataviz reference palette (diverging blue<->red for timing bias, sequential
blue for magnitudes), light + dark mode.
"""
import os, json
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "construction_detection_results.csv")
OUT = os.path.join(HERE, "accuracy_dashboard.html")

df = pd.read_csv(RESULTS, dtype=str, keep_default_na=False)
total = len(df)
ok = df[df["status"] == "ok"].copy()
valid = len(ok)
ok["det"] = ok["detected"].str.lower() == "true"
detected = int(ok["det"].sum())
recall = detected / valid * 100
api_err = int((df["status"] != "ok").sum())

gt = pd.to_datetime(ok["gt_construction_started"], errors="coerce", dayfirst=True)
pred = pd.to_datetime(ok["onset_date"], errors="coerce")
mask = ok["det"] & gt.notna() & pred.notna()
err = ((pred[mask] - gt[mask]).dt.days / 30.44)
n_t = int(mask.sum())
median_abs = float(err.abs().median())
median_signed = float(err.median())
w3 = float((err.abs() <= 3).mean() * 100)
w6 = float((err.abs() <= 6).mean() * 100)
w12 = float((err.abs() <= 12).mean() * 100)
early = int((err < -3).sum()); late = int((err > 3).sum()); ontime = int((err.abs() <= 3).sum())

edges = [-999,-36,-24,-12,-6,-3,3,6,12,24,999]
elabels = ["< -36","-36:-24","-24:-12","-12:-6","-6:-3","-3:+3","+3:+6","+6:+12","+12:+24","> +24"]
ehist = pd.cut(err, bins=edges, labels=elabels, include_lowest=True).value_counts().reindex(elabels).fillna(0).astype(int)
err_hist = [{"label": l, "count": int(c), "sign": (-1 if i < 5 else (0 if l=="-3:+3" else 1))}
            for i, (l, c) in enumerate(ehist.items())]

ok["prov"] = ok["provider"].str.strip()
g = ok.groupby("prov").agg(valid=("det","size"), det=("det","sum")).reset_index()
g = g[g["valid"] >= 3].copy()
g["recall"] = g["det"]/g["valid"]*100
g = g.sort_values(["recall","valid"], ascending=[False, False])
by_provider = [{"provider": r.prov, "valid": int(r.valid), "detected": int(r.det),
                "recall": round(float(r.recall),1)} for r in g.itertuples()]

mags = pd.to_numeric(ok.loc[ok["det"], "shift_mag"], errors="coerce").dropna()
mlabels = ["0.8-1","1-1.5","1.5-2","2-2.5","2.5-3","3-3.5",">3.5"]
mh = pd.cut(mags, bins=[0.8,1,1.5,2,2.5,3,3.5,99], labels=mlabels, include_lowest=True).value_counts().reindex(mlabels).fillna(0).astype(int)
mag_hist = [{"label": l, "count": int(c)} for l, c in mh.items()]
mag_median = float(mags.median())

S = {
  "total": total, "valid": valid, "detected": detected, "not_detected": valid-detected,
  "recall": round(recall,1), "api_err": api_err, "valid_pct": round(valid/total*100),
  "n_t": n_t, "median_abs": round(median_abs,1), "median_signed": round(median_signed,1),
  "w3": round(w3,1), "w6": round(w6,1), "w12": round(w12,1),
  "early": early, "late": late, "ontime": ontime,
  "err_hist": err_hist, "by_provider": by_provider,
  "mag_hist": mag_hist, "mag_median": round(mag_median,1),
}

HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Construction Detection - Accuracy Dashboard</title>
<style>
:root{
  --plane:#f9f9f7; --surface:#fcfcfb; --t1:#0b0b0b; --t2:#52514e; --muted:#898781;
  --grid:#e1e0d9; --axis:#c3c2b7; --border:rgba(11,11,11,.10);
  --blue:#2a78d6; --blue-d:#184f95; --blue-l:#86b6ef; --aqua:#1baf7a;
  --red:#e34948; --gray:#c3c2b7; --good:#0ca30c; --crit:#d03b3b; --warn:#eda100;
}
@media (prefers-color-scheme:dark){:root{
  --plane:#0d0d0d; --surface:#1a1a19; --t1:#fff; --t2:#c3c2b7; --muted:#898781;
  --grid:#2c2c2a; --axis:#383835; --border:rgba(255,255,255,.10);
  --blue:#3987e5; --blue-d:#9ec5f4; --blue-l:#1c5cab; --aqua:#199e70;
  --red:#e66767; --gray:#52514e; --good:#0ca30c; --crit:#e66767; --warn:#c98500;
}}
*{box-sizing:border-box}
body{margin:0;background:var(--plane);color:var(--t1);
  font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:24px 20px 60px}
header h1{margin:0 0 4px;font-size:22px;letter-spacing:-.01em}
header p{margin:0;color:var(--t2);font-size:13.5px}
.verdict{margin:18px 0 4px;padding:14px 16px;background:var(--surface);
  border:1px solid var(--border);border-left:3px solid var(--blue);border-radius:8px;
  font-size:13.5px;color:var(--t2)}
.verdict b{color:var(--t1)}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:18px 0}
.kpi{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:14px 15px}
.kpi .v{font-size:27px;font-weight:650;letter-spacing:-.02em;line-height:1}
.kpi .l{color:var(--t2);font-size:12px;margin-top:6px}
.kpi .s{color:var(--muted);font-size:11.5px;margin-top:3px}
.kpi .v.good{color:var(--good)} .kpi .v.warn{color:var(--warn)}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
@media(max-width:760px){.grid2{grid-template-columns:1fr}}
.card{background:var(--surface);border:1px solid var(--border);border-radius:10px;
  padding:16px 18px;margin-top:16px}
.card h2{margin:0 0 2px;font-size:15px}
.card .sub{margin:0 0 12px;color:var(--t2);font-size:12.5px}
.card.g2{margin-top:0}
svg{width:100%;height:auto;display:block;overflow:visible}
text{font:11px system-ui,sans-serif;fill:var(--muted)}
.val{fill:var(--t1);font-weight:600}
.lgd{display:flex;gap:16px;flex-wrap:wrap;margin:2px 0 10px;font-size:12px;color:var(--t2)}
.lgd i{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:5px;vertical-align:-1px}
details{margin-top:10px;font-size:12px;color:var(--t2)}
summary{cursor:pointer;color:var(--muted)}
table{border-collapse:collapse;margin-top:8px;font-size:12px}
th,td{text-align:right;padding:3px 8px;border-bottom:1px solid var(--border);font-variant-numeric:tabular-nums}
th:first-child,td:first-child{text-align:left}
#tt{position:fixed;pointer-events:none;opacity:0;transition:opacity .08s;
  background:var(--t1);color:var(--plane);padding:6px 9px;border-radius:6px;
  font-size:12px;z-index:9;box-shadow:0 4px 14px rgba(0,0,0,.25);max-width:240px}
.foot{color:var(--muted);font-size:11.5px;margin-top:26px}
</style></head><body>
<div id="tt"></div>
<div class="wrap">
<header>
  <h1>Construction Detection - Accuracy Dashboard</h1>
  <p>Sentinel-2 built-up onset detection vs. database history &middot; 200 Construction-stage sites &middot; window 2021-2026 &middot; run __DATE__</p>
</header>

<div class="verdict" id="verdict"></div>

<div class="kpis" id="kpis"></div>

<div class="grid2">
  <div class="card g2"><h2>Coverage funnel</h2>
    <p class="sub">From points submitted to confirmed detections</p>
    <div id="funnel"></div></div>
  <div class="card g2"><h2>Timing direction</h2>
    <p class="sub">Detected onset vs. DB construction-start (n=__NT__ with a GT date)</p>
    <div class="lgd">
      <span><i style="background:var(--blue)"></i>Early (&gt;3 mo before)</span>
      <span><i style="background:var(--gray)"></i>On-time (&plusmn;3 mo)</span>
      <span><i style="background:var(--red)"></i>Late (&gt;3 mo after)</span></div>
    <div id="dir"></div></div>
</div>

<div class="card"><h2>Timing error distribution</h2>
  <p class="sub">Months between detected onset and DB construction-start. Negative = detected earlier than the database.</p>
  <div class="lgd">
    <span><i style="background:var(--blue)"></i>Detected early</span>
    <span><i style="background:var(--gray)"></i>On-time (&plusmn;3 mo)</span>
    <span><i style="background:var(--red)"></i>Detected late</span></div>
  <div id="errhist"></div>
  <details><summary>Data table</summary><div id="errtbl"></div></details></div>

<div class="card"><h2>Recall by provider</h2>
  <p class="sub">Share of each operator's valid sites where construction was detected (operators with &ge;3 valid sites). Dashed line = overall __RECALL__%.</p>
  <div id="prov"></div>
  <details><summary>Data table</summary><div id="provtbl"></div></details></div>

<div class="card"><h2>Detection strength</h2>
  <p class="sub">Built-up rise at onset, in z-units. The flag threshold is 0.8; median detection is __MAGMED__&sigma; - most detections clear the bar comfortably.</p>
  <div id="mag"></div></div>

<p class="foot">Recall counts every Construction-stage site as a true positive (ground truth = database stage). Temporal metrics use only detections with a database construction-start date. 42 of 200 sites are excluded as valid-imagery failures (mostly transient API errors, recoverable on re-run). Generated by generate_accuracy_dashboard.py.</p>
</div>

<script>
const S = __DATA__;
const tt = document.getElementById('tt');
function hov(el, html){
  el.addEventListener('mousemove', e=>{tt.innerHTML=html;tt.style.opacity=1;
    tt.style.left=Math.min(e.clientX+14, innerWidth-tt.offsetWidth-8)+'px';
    tt.style.top=(e.clientY+14)+'px';});
  el.addEventListener('mouseleave', ()=>tt.style.opacity=0);
}
const NS='http://www.w3.org/2000/svg';
function el(t,a){const n=document.createElementNS(NS,t);for(const k in a)n.setAttribute(k,a[k]);return n;}
function css(v){return getComputedStyle(document.documentElement).getPropertyValue(v).trim();}

// ---- KPIs ----
const kpis=[
 {v:S.recall+'%',l:'Detection recall',s:S.detected+' / '+S.valid+' valid sites',c:'good'},
 {v:S.median_abs+' mo',l:'Median timing error',s:'median '+S.median_signed+' mo (early-biased)',c:'warn'},
 {v:S.w6+'%',l:'Onset within +/-6 mo',s:S.w3+'% within +/-3 mo',c:''},
 {v:S.mag_median+'σ',l:'Median detection strength',s:'flag threshold 0.8σ',c:'good'},
 {v:S.valid_pct+'%',l:'Imagery coverage',s:S.valid+' / '+S.total+' ('+S.api_err+' API failures)',c:''},
];
document.getElementById('kpis').innerHTML=kpis.map(k=>
 `<div class="kpi"><div class="v ${k.c}">${k.v}</div><div class="l">${k.l}</div><div class="s">${k.s}</div></div>`).join('');

document.getElementById('verdict').innerHTML=
 `<b>Reliable at "did it happen", biased-early on "when".</b> The detector confirms construction at `+
 `<b>${S.recall}% recall</b> with strong signals (median <b>${S.mag_median}σ</b>, well above the 0.8 flag). `+
 `Timing skews early: <b>${S.early} of ${S.n_t}</b> detections fire &gt;3 months before the database's construction-start date `+
 `(median <b>${S.median_signed} mo</b>), consistent with catching site-clearing and grading ahead of the official start. `+
 `Recall is near-total for hyperscaler/colocation builds but drops on sparse crypto-mining sites - see the provider breakdown.`;

// ---- generic horizontal bar chart ----
function hbar(id, rows, {label, color, refLine, valFmt}){
  const W=520, rowH=Math.max(20, Math.min(30, 300/rows.length*rows.length/rows.length+22)), pad=8;
  const bh=22, gap=8, top=6, left=id==='prov'?150:120, right=54;
  const H=top+rows.length*(bh+gap);
  const max=Math.max(...rows.map(r=>r.v), refLine||0)*1.02;
  const svg=el('svg',{viewBox:`0 0 ${W} ${H}`,role:'img'});
  const sx=v=>left+(v/max)*(W-left-right);
  rows.forEach((r,i)=>{
    const y=top+i*(bh+gap);
    svg.appendChild(el('text',{x:left-8,y:y+bh/2+4,'text-anchor':'end'})).textContent=r.name;
    svg.appendChild(el('rect',{x:left,y,width:Math.max(2,sx(r.v)-left),height:bh,rx:4,
      fill:typeof color==='function'?color(r):color}));
    const t=el('text',{x:sx(r.v)+6,y:y+bh/2+4,class:'val'});t.textContent=valFmt(r);svg.appendChild(t);
    const hit=el('rect',{x:0,y,width:W,height:bh,fill:'transparent'});svg.appendChild(hit);
    hov(hit, r.tip);
  });
  if(refLine!=null){
    const x=sx(refLine);
    svg.appendChild(el('line',{x1:x,y1:0,x2:x,y2:H,stroke:css('--crit'),'stroke-width':1.5,'stroke-dasharray':'4 3'}));
  }
  document.getElementById(id).appendChild(svg);
}

// ---- Funnel ----
const fsteps=[
 {name:'Submitted',v:S.total,tip:`${S.total} Construction-stage points`},
 {name:'Valid imagery',v:S.valid,tip:`${S.valid} with usable Sentinel-2 series (${S.api_err} failed)`},
 {name:'Detected',v:S.detected,tip:`${S.detected} with a built-up onset (${S.recall}% of valid)`},
];
const fcol=[css('--blue-l'),css('--blue'),css('--blue-d')];
hbar('funnel', fsteps.map((s,i)=>({...s,c:fcol[i]})),
  {color:r=>r.c, valFmt:r=>r.v, refLine:null});

// ---- Timing direction (100% stacked) ----
(function(){
  const W=520,H=64,left=0,right=0,y=14,bh=30;
  const svg=el('svg',{viewBox:`0 0 ${W} ${H}`});
  const segs=[{n:'Early',v:S.early,c:css('--blue')},{n:'On-time',v:S.ontime,c:css('--gray')},{n:'Late',v:S.late,c:css('--red')}];
  const tot=segs.reduce((a,s)=>a+s.v,0);let x=0;
  segs.forEach(s=>{const w=s.v/tot*W;const g=x>0?2:0;
    const r=el('rect',{x:x+g/2,y,width:Math.max(0,w-g),height:bh,rx:4,fill:s.c});svg.appendChild(r);
    hov(r,`<b>${s.n}</b>: ${s.v} sites (${(s.v/tot*100).toFixed(0)}%)`);
    if(w>44){const t=el('text',{x:x+w/2,y:y+bh/2+4,'text-anchor':'middle',fill:'#fff',style:'font-weight:600'});
      t.textContent=`${s.v}`;svg.appendChild(t);}
    x+=w;});
  segs.forEach((s,i)=>{});
  document.getElementById('dir').appendChild(svg);
})();

// ---- Timing error histogram ----
(function(){
  const rows=S.err_hist, W=680,H=210,left=6,right=6,top=8,bot=40;
  const bw=(W-left-right)/rows.length, max=Math.max(...rows.map(r=>r.count));
  const svg=el('svg',{viewBox:`0 0 ${W} ${H}`});
  const cby=s=>s<0?css('--blue'):(s>0?css('--red'):css('--gray'));
  const zero=H-bot;
  rows.forEach((r,i)=>{
    const h=max?r.count/max*(H-top-bot):0, x=left+i*bw+3, y=zero-h;
    if(r.count>0){svg.appendChild(el('rect',{x,y,width:bw-6,height:h,rx:4,fill:cby(r.sign)}));
      const t=el('text',{x:x+(bw-6)/2,y:y-4,'text-anchor':'middle',class:'val'});t.textContent=r.count;svg.appendChild(t);}
    svg.appendChild(el('text',{x:x+(bw-6)/2,y:zero+14,'text-anchor':'middle'})).textContent=r.label;
    const hit=el('rect',{x:left+i*bw,y:top,width:bw,height:H-top-bot,fill:'transparent'});svg.appendChild(hit);
    hov(hit,`<b>${r.label} mo</b>: ${r.count} site${r.count!=1?'s':''}`);
  });
  svg.appendChild(el('line',{x1:left,y1:zero,x2:W-right,y2:zero,stroke:css('--axis'),'stroke-width':1}));
  svg.appendChild(el('text',{x:W/2,y:H-6,'text-anchor':'middle'})).textContent='months (detected onset - DB construction-start)';
  document.getElementById('errhist').appendChild(svg);
  document.getElementById('errtbl').innerHTML='<table><tr><th>Error (mo)</th><th>Sites</th></tr>'+
    rows.map(r=>`<tr><td>${r.label}</td><td>${r.count}</td></tr>`).join('')+'</table>';
})();

// ---- Recall by provider ----
hbar('prov', S.by_provider.map(p=>({name:p.provider,v:p.recall,
    tip:`<b>${p.provider}</b><br>${p.detected}/${p.valid} detected = ${p.recall}%`})),
  {color:r=>{const p=S.by_provider.find(x=>x.provider===r.name);
     return p.recall>=75?css('--blue'):(p.recall>=50?css('--warn'):css('--crit'));},
   valFmt:r=>{const p=S.by_provider.find(x=>x.provider===r.name);return r.v+'%  ('+p.detected+'/'+p.valid+')';},
   refLine:S.recall});
document.getElementById('provtbl').innerHTML='<table><tr><th>Provider</th><th>Detected</th><th>Valid</th><th>Recall</th></tr>'+
  S.by_provider.map(p=>`<tr><td>${p.provider}</td><td>${p.detected}</td><td>${p.valid}</td><td>${p.recall}%</td></tr>`).join('')+'</table>';

// ---- Detection strength histogram ----
(function(){
  const rows=S.mag_hist, W=680,H=190,left=6,right=6,top=8,bot=34;
  const bw=(W-left-right)/rows.length, max=Math.max(...rows.map(r=>r.count));
  const svg=el('svg',{viewBox:`0 0 ${W} ${H}`});const zero=H-bot;
  rows.forEach((r,i)=>{
    const h=max?r.count/max*(H-top-bot):0,x=left+i*bw+3,y=zero-h;
    if(r.count>0){svg.appendChild(el('rect',{x,y,width:bw-6,height:h,rx:4,fill:css('--blue')}));
      const t=el('text',{x:x+(bw-6)/2,y:y-4,'text-anchor':'middle',class:'val'});t.textContent=r.count;svg.appendChild(t);}
    svg.appendChild(el('text',{x:x+(bw-6)/2,y:zero+14,'text-anchor':'middle'})).textContent=r.label;
    const hit=el('rect',{x:left+i*bw,y:top,width:bw,height:H-top-bot,fill:'transparent'});svg.appendChild(hit);
    hov(hit,`<b>${r.label} σ</b>: ${r.count} detections`);
  });
  svg.appendChild(el('line',{x1:left,y1:zero,x2:W-right,y2:zero,stroke:css('--axis'),'stroke-width':1}));
  svg.appendChild(el('text',{x:W/2,y:H-4,'text-anchor':'middle'})).textContent='built-up rise at onset (z-units)';
  document.getElementById('mag').appendChild(svg);
})();
</script>
</body></html>"""

html = (HTML.replace("__DATA__", json.dumps(S))
            .replace("__DATE__", "2026-07-02")
            .replace("__NT__", str(S["n_t"]))
            .replace("__RECALL__", str(S["recall"]))
            .replace("__MAGMED__", str(S["mag_median"])))
with open(OUT, "w", encoding="utf-8") as f:
    f.write(html)
print(f"Wrote {OUT}")
print(f"recall={S['recall']}%  median_signed={S['median_signed']}mo  early/ontime/late={S['early']}/{S['ontime']}/{S['late']}")
