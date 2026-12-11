// node tools/mornin_plate/plate.js '<items json [{k,v}]>' OUT.gif
// Mid-Mornin' moving nameplate: a highlight sweeps across the name left to right, then the band
// slides each item in, swipes a brick highlighter under its label left to right, holds, slides it out.
// Frame 1 is the whole nameplate with the first item, so clients that show one frame (Outlook) look right.
const {chromium}=require('playwright');const {execFileSync}=require('child_process');const fs=require('fs');const path=require('path');
const items=JSON.parse(process.argv[2]);const out=process.argv[3];const tmp=fs.mkdtempSync('/tmp/mplate-');
(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:536,height:200},deviceScaleFactor:Number(process.env.PLATE_DSF||1.5)});
await p.goto('file://'+path.join(__dirname,'plate.html'),{waitUntil:'networkidle'});await p.evaluate(()=>document.fonts.ready);await p.waitForTimeout(300);
await p.evaluate(x=>setL(x),items);const durs=[];let n=0;
const shot=async d=>{await p.screenshot({path:`${tmp}/f-${String(n++).padStart(3,'0')}.png`});durs.push(d)};
await p.evaluate(()=>{shine(null);item(0,1,1)});await shot(1800);           // cover frame
for(const r of [0,.15,.32,.5,.68,.84,1]){await p.evaluate(r=>reveal(r),r);await shot(r==0?250:50)}
for(const x of [-5,10,25,40,55,70,85,100,112]){await p.evaluate(x=>shine(x),x);await shot(55)}
await p.evaluate(()=>shine(null));
for(let i=0;i<items.length;i++){
  if(i>0){for(const s of [.25,.5,.75,1])await p.evaluate(([i,s])=>item(i,s,0),[i,s]),await shot(50);
          for(const h of [.35,.7,1])await p.evaluate(([i,h])=>item(i,1,h),[i,h]),await shot(45);}
  if(i>0){await shot(2200)} else {await p.evaluate(()=>item(0,1,1));await shot(1400)}
  for(const s of [1.3,1.6,2]){await p.evaluate(([i,s])=>item(i,s,1),[i,s]);await shot(45)}
}
await b.close();
fs.writeFileSync(`${tmp}/d.json`,JSON.stringify(durs));
execFileSync('python3',['-I',path.join(__dirname,'gif.py'),tmp,out],{stdio:'inherit'});})();
