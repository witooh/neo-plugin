#!/usr/bin/env node
// Renders every flow, table and section of a built page against a DOM stub.
// Usage: node smoke.js page.html — prints ERROR/WARN lines, exit 1 on any ERROR.
const fs = require("node:fs");
const page = fs.readFileSync(process.argv[2], "utf8");
const data = page.match(/<script type="application\/json" id="explain-data">([\s\S]*?)<\/script>/)[1];
const main = page.match(/<script>\n([\s\S]*?)<\/script>/)[1];
const mk = () => {
	const e = { innerHTML: "", textContent: "", dataset: {}, style: {}, disabled: false, removed: false,
		classList: { toggle() {} }, setAttribute(k, v) { e["@" + k] = v; }, addEventListener() {},
		querySelectorAll: () => [], querySelector: () => null, closest: () => null, focus() {},
		scrollIntoView() {}, remove() { e.removed = true; } };
	return e;
};
const els = {};
global.document = { getElementById: (id) => els[id] || (els[id] = mk()) };
document.getElementById("explain-data").textContent = data;
global.window = { matchMedia: () => ({ matches: false }) };
const out = [];
const err = (m) => out.push("ERROR smoke: " + m);
const warn = (m) => out.push("WARN layout: " + m);
global.__t = { els, err, warn };

const checks = `
const {els,err,warn}=globalThis.__t;
const count=(h,re)=>(h.match(re)||[]).length;
const bad=h=>/undefined|NaN|\\[object/.test(h);
const tw=(s,px)=>[...String(s||'').replace(/[\\u0E31\\u0E34-\\u0E3A\\u0E47-\\u0E4E]/g,'')].length*px;
const hit=(a,b,r,pad)=>{const x0=r.x-pad,x1=r.x+r.w+pad,y0=r.y-pad,y1=r.y+r.h+pad;let t0=0,t1=1;const dx=b[0]-a[0],dy=b[1]-a[1];
 for(const [p,q] of [[-dx,a[0]-x0],[dx,x1-a[0]],[-dy,a[1]-y0],[dy,y1-a[1]]]){if(p===0){if(q<0)return false}else{const r2=q/p;if(p<0){if(r2>t1)return false;if(r2>t0)t0=r2}else{if(r2<t0)return false;if(r2<t1)t1=r2}}}return t0<t1};
if(count(els.arch.innerHTML,/class="n[ "]/g)!==D.arch.nodes.length)err('arch nodes not all rendered');
if(count(els.arch.innerHTML,/<polyline/g)!==D.arch.edges.length)err('arch edges not all rendered');
if(bad(els.arch.innerHTML))err('arch svg has undefined/NaN');
AL.E.forEach(e=>AL.N.forEach(n=>{if(n!==e.s&&n!==e.t&&hit(e.p[0],e.p[1],n,2))warn('arch edge '+e.from+'->'+e.to+' crosses node '+n.id+' (reorder nodes or set y)')}));
AL.N.forEach(n=>{[[n.t,8.6],[n.s,6.9],[n.s2,6.9]].forEach(([s,p])=>{if(tw(s,p)>n.w-8)warn('arch node '+n.id+': text too wide: '+s)})});
if(D.db){
 const EL=erdLayout(D.db,D.db.layout),names=Object.keys(D.db.tables);
 if(count(els.erd.innerHTML,/class="t"/g)!==names.length)err('erd tables not all rendered');
 if(count(els.erd.innerHTML,/class="fk"/g)!==D.db.fks.length)err('erd fk lines not all rendered');
 if(bad(els.erd.innerHTML))err('erd svg has undefined/NaN');
 if(!count(els.tbody.innerHTML,/data-l="column"/g))err('table detail is empty');
 D.db.fks.forEach(f=>{const p=EL.path(f);for(let i=1;i<p.length;i++)names.forEach(t=>{if(t===f[0]||t===f[2])return;const q=EL.P[t];if(hit(p[i-1],p[i],{x:q.x,y:q.y,w:TW,h:q.h},-2))warn('erd line '+f[0]+'.'+f[1]+' crosses table '+t+' (set db.layout)')})});
 names.forEach(t=>D.db.tables[t].cols.forEach(c=>{if(30+tw(c[0],6.95)+tw(c[1],6.95)+18>TW)warn('erd '+t+'.'+c[0]+': name and type overlap')}));
}
F.list.forEach(fw=>{
 pickFlow(fw.id);
 const n=fw.steps.filter(s=>!s.div).length;
 if(count(els.seq.innerHTML,/class="msg/g)!==n)err(fw.id+': rendered steps != '+n);
 if(bad(els.seq.innerHTML))err(fw.id+': svg has undefined/NaN');
 const W=+els.seq['@viewBox'].split(' ')[2],step=(W-180)/Math.max(1,fw.lanes.length-1),bw=Math.min(150,step-8);
 if(W-80+bw/2>W)err(fw.id+': last lane header runs off the diagram');
 fw.lanes.forEach(k=>{if(tw(LANES[k],7)>bw)warn(fw.id+': lane label too wide: '+LANES[k])});
 fw.steps.forEach((s,i)=>{if(s.div)return;const xa=100+fw.lanes.indexOf(s.f)*step,xb=100+fw.lanes.indexOf(s.t)*step,w=tw(s.l,6.7);
  const lo=s.f===s.t?xa:(xa+xb)/2-w/2,hi=s.f===s.t?xa+38+w:(xa+xb)/2+w/2;
  if(lo<32||hi>W)warn(fw.id+' step '+(i+1)+': label runs off the diagram: '+s.l);
  else if(s.f!==s.t&&w>Math.abs(xb-xa)+30)warn(fw.id+' step '+(i+1)+': label wider than its arrow: '+s.l)});
 for(let i=0;i<MS.length;i++){fsel(i);if(bad(els.finfo.innerHTML))err(fw.id+' step '+(i+1)+': panel has undefined')}
});
if(count(els.caps.innerHTML,/data-l="งาน"/g)!==D.caps.groups.reduce((a,g)=>a+g.rows.length,0))err('caps rows not all rendered');
if(D.glossary&&count(els.gloss.innerHTML,/<dt>/g)!==D.glossary.length)err('glossary not all rendered');
`;
try {
	new Function(main + "\n" + checks)();
} catch (e) {
	err(e.message);
}
for (const l of out) console.log(l);
process.exit(out.some((l) => l.startsWith("ERROR")) ? 1 : 0);
