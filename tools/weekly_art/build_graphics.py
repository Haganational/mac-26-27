"""Build BricksIt Weekly web art. Inputs are public Bricks schedule JSONs and a literal registry."""
import argparse, ast, collections, csv, datetime as dt, hashlib, html, io, json, math, os, pathlib, random, subprocess, zipfile
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageOps, ImageDraw, ImageFont
from zoneinfo import ZoneInfo
D=pathlib.Path
ET=ZoneInfo('America/New_York')
ROT=[('Mon','mac horizon asun mw'),('Tue','metro bigwest mvc a10'),('Wed','pac12 wcc american sunbelt'),('Thu','ivy caa cusa socon'),('Fri','bigsky southland summit uac'),('Sat','bigsouth ovc americaeast patriot'),('Sun','nec meac swac')]
ROT=[(d,ks.split()) for d,ks in ROT]
BASE='https://github.com/Haganational/mac-26-27/blob/main/'
SITE='https://hardwoodbricks.com/'
def source(k): return BASE+('data/schedule.json' if k=='mac' else f'data/leagues/{k}/schedule.json')
def weekly(k): return SITE+('weekly.html' if k=='mac' else f'{k}/weekly.html')
def make_registry(p):
 out=[]
 for a in ast.parse(D(p).read_text()).body:
  if not (isinstance(a,ast.Assign) and isinstance(a.value,ast.Call) and getattr(a.value.func,'id','')=='League'):continue
  k={x.arg:x.value for x in a.value.keywords}
  lg,short,name=[ast.literal_eval(k[x]) for x in ['key','short','name']]
  for t in k['teams'].elts:
   assert getattr(t.func,'id','')=='Team'
   team,id,abbr,full,display,col,alt=([ast.literal_eval(x) for x in t.args]+['#444444','#ffffff'])[:7]
   out.append(dict(league=lg,league_short=short,league_name=name,team=team,id=id,abbr=abbr,full=full,name=display,color=col,color2=alt))
 assert len(out)==len({r['id'] for r in out})==286
 assert set(r['league'] for r in out)=={k for _,ks in ROT for k in ks}
 return out
def _games(data,team,asof):
 rows=[]
 for g in data['games']:
  if g.get('status')!='STATUS_FINAL' or g.get('completed') is not True: continue
  date=dt.datetime.fromisoformat(g['date'].replace('Z','+00:00')).astimezone(ET)
  if date>asof: continue
  h,a=g['home'],g['away']
  if team['id']==str(h.get('espn_id')): ours,opp,loc=h,a,'H'
  elif team['id']==str(a.get('espn_id')): ours,opp,loc=a,h,'A'
  else: continue
  if g.get('neutral_site'): loc='N'
  f,p=ours.get('score'),opp.get('score')
  assert type(f)==type(p)==int and f!=p, (team,g)
  assert ours.get('winner') in [None,f>p]
  rows.append(dict(id=g['game_id'],day=date.date().isoformat(),when=date.isoformat(),f=f,p=p,m=f-p,opp=opp.get('name','Opponent'),venue=g.get('venue'),loc=loc))
 rows.sort(key=lambda r:r['when'])
 assert len(rows)==len({r['id'] for r in rows}) and rows
 return rows
def mean(xs):return sum(xs)/len(xs)
def stat(rows):
 l5=rows[-5:]; mx=max(rows,key=lambda z:z['m']); hs=max(rows,key=lambda z:z['f']); defg=min(rows,key=lambda z:z['p']); close=[z for z in rows if abs(z['m'])<=5]
 home=[z for z in rows if z['loc']=='H']; away=[z for z in rows if z['loc']=='A']; win=lambda s:sum(z['m']>0 for z in s)
 stretch=run=0
 for z in rows:
  run=run+1 if z['m']>0 else 0;stretch=max(stretch,run)
 coun={'points': mean([z['f'] for z in rows]),'defense':mean([z['p'] for z in rows]),'margin':mean([z['m'] for z in rows]),
  'last5':mean([z['f'] for z in l5]),'form':win(l5),'high':hs['f'],'low':defg['p'],'surge':mx['m'],'wire':win(close),
  'home':win(home),'road':win(away),'streak':stretch,'eighty':sum(z['f']>=80 for z in rows),'clamp':sum(z['p']<65 for z in rows)}
 return coun, dict(l5=l5,mx=mx,hs=hs,defg=defg,close=close,home=home,away=away,stretch=stretch)
KEYS=['points','defense','margin','last5','form','high','low','surge','wire','home','road','streak','eighty','clamp']
LABEL={'points':'Points per game','defense':'Points allowed per game','margin':'Average scoring margin','last5':'Points per game, last five','form':'Wins in the last five','high':'Most points in a game','low':'Fewest points allowed','surge':'Best scoring margin','wire':'Wins in games decided by 5 or fewer','home':'Wins at home','road':'True road wins','streak':'Longest winning streak','eighty':'Games scoring 80 or more','clamp':'Games allowing fewer than 65'}
TITLES={'points':['On the scoreboard','The scoring line','Run up the count'],'defense':['Room to breathe','Make them earn it','On the other end'],'margin':['Points in the bank','The spread in points','Two sides of the score'],'last5':['The last five, in points','A five-game pulse','Five games on the meter'],'form':['The five-game turn','Five on the board','The latest stretch'],'high':['When the board lit up','The high-water mark','The top of the scorebook'],'low':['The lightest night','When the door shut','Keep it down'],'surge':['The widest gap','The clearest separation','Room on the scoreboard'],'wire':['Down to five','At the wire','The one-or-two trip games'],'home':['On home hardwood','In its own house','Protect the floor'],'road':['The road ledger','A long way from home','On the visitors’ bench'],'streak':['The longest run','Put a run together','Wins in a row'],'eighty':['On the way to eighty','Beyond eighty','The eighty-point door'],'clamp':['Below sixty-five','Sixty-five is the ceiling','Under the line']}
def format_hero(key,v):
 if key in ['points','defense','last5']:return f'{v:.1f}'
 if key=='margin':return f'{v:+.1f}'
 if key=='surge':return f'{v:+d}'
 return str(v)
def fdate(s):return dt.date.fromisoformat(s).strftime('%b %-d')
def result(z):return f"{z['f']}–{z['p']} vs. {z['opp']}, {fdate(z['day'])}"
def locvalue(ss):return f"{sum(x['m']>0 for x in ss)}–{sum(x['m']<0 for x in ss)}"
def choose(group):
 # Select an editorial lead per team; no repeat lead metric in a conference.
 def p(t,k):
  v=t['s'][k]; pop=[z['s'][k] for z in group]; reverse=k in ['defense','low']
  rank=1+sum((x<v if reverse else x>v) for x in pop); pct=1-(rank-1)/max(1,len(pop)-1)
  if k in ['wire','home','road'] and not t['detail'][{'wire':'close','home':'home','road':'away'}[k]]: return -100
  if k in ['streak','eighty','clamp'] and v==0:return -40
  bonus={'surge':3,'streak':8 if v>=4 else 1,'wire':8 if v>=3 else 0,'home':8 if v>=4 else 0,'road':11 if v>=3 else 0,'high':8 if v>=100 else 0,'low':8 if v<=50 else 0,'margin':8 if abs(v)>=8 else 0,'last5':5,'form':4}.get(k,0)
  return 42*pct+bonus+(int(hashlib.sha256((t['team']+k).encode()).hexdigest()[:4],16)%100)/50
 chosen=set()
 for score,ti,ki in sorted(((p(t,k),i,j) for i,t in enumerate(group) for j,k in enumerate(KEYS)),reverse=True):
  if 'metric' not in group[ti] and ki not in chosen:
   group[ti]['metric']=KEYS[ki]; chosen.add(ki)
 assert all('metric' in t for t in group)
def story(t):
 s,d,g,k=t['s'],t['detail'],t['games'],t['metric']; v=s[k]
 if k=='points': detail=f"{sum(z['f'] for z in g):,} total points in {len(g)} finals."
 elif k=='defense':detail=f"{sum(z['p'] for z in g):,} points allowed in {len(g)} finals."
 elif k=='margin':detail=f"{s['points']:.1f} scored and {s['defense']:.1f} allowed per game."
 elif k=='last5':detail=f"{sum(z['f'] for z in d['l5'])} points over the five-game window."
 elif k=='form':detail=f"{locvalue(d['l5'])} across the five latest finals."
 elif k in ['high','low','surge']:detail=result(d[{'high':'hs','low':'defg','surge':'mx'}[k]])+'.'
 elif k in ['wire','home','road']:
  sub=d[{'wire':'close','home':'home','road':'away'}[k]]; detail=f"{locvalue(sub)} across {len(sub)} "+{'wire':'games decided by five or fewer.','home':'home games.','road':'true road games; neutral sites excluded.'}[k]
 elif k=='streak': detail=f"Peak run across {len(g)} finals; current record {locvalue(g)}."
 elif k in ['eighty','clamp']:detail=f"{v} of {len(g)} completed games hit the threshold."
 else:raise ValueError(k)
 assert len(d['l5'])==5
 return detail
SANS='Open Sans'; HEAVY='Open Sans Condensed'; SERIF='Playfair Display'; MONO='DejaVu Sans Mono'
def rgb(h):return tuple(int(h[i:i+2],16) for i in (1,3,5))
def mix(a,b,w):return '#'+''.join(f'{round(x*(1-w)+y*w):02x}' for x,y in zip(rgb(a),rgb(b)))
def lum(h):
 def c(x):
  d=x/255
  return d/12.92 if d<=.04045 else ((d+.055)/1.055)**2.4
 return sum(k*c(x) for k,x in zip([.2126,.7152,.0722],rgb(h)))
def contrast(a,b):
 l=sorted([lum(a),lum(b)]);return (l[1]+.05)/(l[0]+.05)
def tone(c,bg,fg,target=4.8):
 for j in range(11):
  t=mix(c,fg,j/10)
  if contrast(t,bg)>=target:return t
 return fg
class Ink:
 def __init__(self):self.s=[]
 def a(self,s):self.s.append(s)
 def rect(self,x,y,w,h,f,o=1,r=0):self.a(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" fill="{f}" opacity="{o}" rx="{r}"/>')
 def circle(self,x,y,r,f='none',s='none',w=1,o=1):self.a(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r:.2f}" fill="{f}" stroke="{s}" stroke-width="{w}" opacity="{o}"/>')
 def line(self,x,y,z,t,c,w=1,o=1):self.a(f'<line x1="{x:.2f}" y1="{y:.2f}" x2="{z:.2f}" y2="{t:.2f}" stroke="{c}" stroke-width="{w}" opacity="{o}"/>')
 def path(self,d,f='none',s='none',w=1,o=1): self.a(f'<path d="{d}" fill="{f}" stroke="{s}" stroke-width="{w}" opacity="{o}"/>')
 def tx(self,x,y,t,size,c,f=SANS,b=400,anc='start',sp=0,it=False):
  self.a(f'<text x="{x:.2f}" y="{y:.2f}" fill="{c}" font-family="{f}" font-size="{size}" font-weight="{b}" text-anchor="{anc}" letter-spacing="{sp}" font-style="{"italic" if it else "normal"}">{html.escape(str(t))}</text>')
def caplines(text,maxlen=59):
 a=[]; line=''
 for w in text.split():
  if len(line)+len(w)>maxlen: a.append(line); line=''
  line+=((' ' if line else '')+w)
 return a+[line]
def gridchart(i,gs,x,y,w,h,ac,fg,base,mode):
 n=len(gs); spl=w/n; start=y+6; end=y+h-8
 vals=[z['m'] for z in gs]; hi=max(15,max(map(abs,vals)))
 for j,z in enumerate(gs):
  xx=x+(j+.5)*spl; win=z['m']>0; c=ac if win else tone(mix(fg,base,.41),base,fg,3.0)
  if mode=='stripe':
   zero=y+h/2; hh=(h*.42)*abs(z['m'])/hi
   i.rect(xx-spl*.27,zero-hh if win else zero,spl*.54,max(2,hh),c,1,2)
  elif mode=='tiles':
   i.rect(xx-spl*.29,y+14,spl*.58,h-28,c,1 if win else .29,3); i.tx(xx,y+h*.62,'W' if win else 'L',min(15,max(8,int(spl*.37))),base if win else fg,MONO,700,'middle')
  else: raise ValueError(mode)
 if mode=='stripe':i.line(x,y+h/2,x+w,y+h/2,fg,1.1,.55)
def plot(i,series,x,y,w,h,fg,a,base,kind='bars',secondary=None,minmax=None):
 n=len(series);step=w/n; cap=max(series+ (secondary or [])); low,hi=minmax or (0,max(10,math.ceil(cap/10)*10))
 for z in range(4):
  yy=y+h-z*h/3
  i.line(x,yy,x+w,yy,fg,.8,.22); i.tx(x-6,yy+4,str(round(low+(hi-low)*z/3)),9,fg,MONO,anc='end')
 for data,c in [(series,a)]+([(secondary,tone(mix(fg,base,.29),base,fg,3.5))] if secondary else []):
  pts=[(x+(j+.5)*step,y+h-(v-low)/(hi-low)*h) for j,v in enumerate(data)]
  if kind=='line':
   i.path('M '+' L '.join(f'{a:.2f},{b:.2f}' for a,b in pts),s=c,w=3.1)
   for a,b in pts:i.circle(a,b,3.8,c)
  else:
   for (a,b),v in zip(pts,data):i.rect(a-step*.26,b,step*.52,y+h-b,c,1,2)
def chart(i,t,x,y,w,h,base,fg,ac):
 g=t['games'];s=t['s'];d=t['detail'];k=t['metric'];v=s[k]
 i.rect(x,y,w,h,base,1,7);i.line(x+20,y+40,x+w-20,y+40,ac,1,.48)
 px=x+45;py=y+67;ww=w-68;hh=h-114
 if k in ['points','defense','last5','eighty','clamp']:
  gg=d['l5'] if k=='last5' else g; yy=[z['p' if k in ['defense','clamp'] else 'f'] for z in gg]
  text='POINTS ALLOWED BY GAME' if k in ['defense','clamp'] else 'POINTS SCORED BY GAME'
  plot(i,yy,px,py,ww,hh,fg,ac,base,kind='line' if k in ['points','last5','clamp'] else 'bars',minmax=(0,max(120,math.ceil(max(yy)/15)*15)))
  if k in ['eighty','clamp']:
   threshold=80 if k=='eighty' else 65
   ry=py+hh*(1-threshold/max(120,math.ceil(max(yy)/15)*15))
   i.line(px,ry,px+ww,ry,fg,2,.83)
  i.tx(px,y+h-18,'EARLIEST → LATEST FINAL',12,fg,MONO,700)
 elif k in ['margin','surge']:
  text='GAME MARGINS  /  ABOVE = WIN'
  gridchart(i,g,px,py,ww,hh,ac,fg,base,'stripe');i.tx(px,y+h-18,'EARLIEST → LATEST FINAL',12,fg,MONO,700)
 elif k in ['form','wire','home','road','streak']:
  gg={'form':d['l5'],'wire':d['close'],'home':d['home'],'road':d['away'],'streak':g}[k]
  text={'form':'LAST FIVE RESULTS','wire':'GAMES DECIDED BY 5 OR FEWER','home':'HOME RESULTS','road':'TRUE ROAD RESULTS','streak':'RESULTS BY GAME'}[k]
  if gg:gridchart(i,gg,px,py,ww,hh,ac,fg,base,'tiles')
  else:i.tx(px,py+hh*.55,'No qualifying finals',26,fg,SERIF)
  i.tx(px,y+h-18,'EARLIEST → LATEST FINAL',12,fg,MONO,700)
 else:
  z=d['hs' if k=='high' else 'defg'];text='THE GAME SCORE  /  ZERO-BASED'
  cap=max(120,z['f'],z['p'])
  for j,(val,lab) in enumerate([(z['f'],t['abbr']),(z['p'],'OPP')]):
   yy=py+j*min(60,hh*.43)
   i.tx(px,yy,lab,15,fg,MONO,700);i.tx(px+ww,yy,val,21,fg,HEAVY,700,'end')
   i.rect(px,yy+7,ww,15,mix(fg,base,.87),1,2)
   i.rect(px,yy+7,ww*val/cap,15,ac if not j else tone(mix(base,fg,.50),base,fg,3.0),1,2)
  i.tx(px,y+h-18,'SCORE AS REPORTED IN FINAL',12,fg,MONO,700)
 i.tx(x+20,y+27,text,14,fg,MONO,700,sp=.5)
def make(t,ordinal,asof):
 i=Ink(); key=t['team']; seed=int(hashlib.sha256(key.encode()).hexdigest()[:10],16); rng=random.Random(seed); k=t['metric']
 frame=(KEYS.index(k)+ordinal)%7; mark=(KEYS.index(k)+seed)%9; light=frame in [1,4,6]; fg='#241b19' if light else '#fbf1d7'
 col=t['color']; alt=t['color2']; bg=mix(col,'#fbedd5',.89) if light else mix(col,'#07101d',.72)
 bg2=mix(bg,fg,.11); ac=tone(col if light else alt,bg,fg); edge=mix(col,ac,.56)
 if contrast(ac,bg)<4.5: ac=fg
 i.rect(0,0,900,1125,bg)
 # Nine print treatments, not a shared color-swapped backdrop.
 if mark==0:
  for j in range(18):i.path(f'M {-55+j*54} 520 L {804+j*45} -28 L {865+j*45} -28 L {-29+j*54} 549 Z',edge,o=.14+(j%3)*.025)
 elif mark==1:
  for j in range(16):i.circle(786,397,47+j*24,s=edge,w=2,o=.18)
 elif mark==2:
  for j in range(11):i.path(f'M0 {414+j*18} C214 {303+j*24} 318 {550+j*11} 495 {426+j*21} S725 {303+j*14} 900 {383+j*11}',s=edge,w=1.6,o=.35)
 elif mark==3:
  for j in range(16):i.path(f'M{47+j*18} 555L{362+j*16} 258L{722+j*15} 555',s=edge,w=2,o=.20)
 elif mark==4:
  for x in range(0,901,37):i.line(x,0,x,1125,edge,1,.26)
  for y in range(0,1126,37):i.line(0,y,900,y,edge,1,.26)
  i.circle(650,415,177,s=edge,w=2,o=.29)
 elif mark==5:
  for j in range(24):
   angle=2*math.pi*j/24
   i.line(695+85*math.cos(angle),410+85*math.sin(angle),695+660*math.cos(angle+.14),410+660*math.sin(angle+.14),edge,13,.16)
 elif mark==6:
  for x in range(19,900,28):
   for y in range(117,953,28):
    rad=2.9+2.4*math.sin((x+y+seed%41)/87)
    i.circle(x,y,rad,edge,o=.27)
 elif mark==7:
  for r in range(13):
   x=(r*183+seed%181)%900;y=165+r*25
   i.path(f'M{x} {y}h21l-55 136h-21Z',edge,o=.31)
 else:
  for j in range(9):
   x=113+j*83; h=46+(seed//(j+5)%109)
   i.path(f'M{x} 525v-{h}a32 32 0 0 1 64 0v{h}',s=edge,w=2.2,o=.42)
 for j in range(440):
  i.circle(rng.randrange(900),rng.randrange(1125),rng.choice([.5,.8,1.0]),fg,o=.08)
 i.rect(41,30,818,75,bg,.94,5);i.tx(58,77,'HARDWOOD BRICKS',23,fg,HEAVY,700,sp=2.8)
 i.tx(842,77,t['league_short'].upper()+'  /  WEEKLY ART',16,fg,MONO,700,'end',1)
 i.line(58,100,842,100,ac,1.2,.71)
 # Use size proportional to title length; longer names wrap to preserve mobile scale.
 name=t['name'].upper(); words=name.split(); head=[name]
 if len(name)>20 and len(words)>1:
  j=min(range(1,len(words)),key=lambda j:abs(len(' '.join(words[:j]))-len(' '.join(words[j:]))))
  head=[' '.join(words[:j]),' '.join(words[j:])]
 hf=SERIF if frame in [1,4] else HEAVY
 for n,s in enumerate(head):
  maxsize=76 if hf==SERIF else 105
  fs=min(maxsize,int(770/max(1,len(s))/(.69 if hf==SERIF else .54)))
  i.tx(57,190+n*76,s,fs,fg,hf,700,it=frame==4,sp=-.6)
 title=TITLES[k][seed%3]
 top=264 if len(head)==1 else 319
 if frame in [0,2,5]:
  i.rect(46,top-15,808,310,bg,.96,8)
  i.tx(66,top+55,title,49,fg,SERIF,700,it=frame==5)
  i.tx(61,top+198,format_hero(k,t['s'][k]),151,ac,HEAVY,700,sp=-3)
  for j,l in enumerate(caplines(LABEL[k].upper(),42)):i.tx(69,top+240+j*25,l,21,fg,MONO,700)
  chart(i,t,55,top+311,790,291,bg2,fg,tone(ac,bg2,fg))
  dy=top+653
 elif frame in [1,4]:
  i.rect(52,top-12,796,190,bg2,1,7)
  i.tx(74,top+50,title,45,fg,SERIF,700,it=frame==4)
  for j,l in enumerate(caplines(LABEL[k].upper(),26)):i.tx(77,top+100+j*24,l,17,fg,MONO,700)
  i.tx(819,top+123,format_hero(k,t['s'][k]),112,tone(ac,bg2,fg),HEAVY,700,'end',-3)
  chart(i,t,54,top+214,792,328,bg,fg,ac)
  dy=top+603
 else:
  i.path(f'M52 {top+26} H846 V{top+214} H52Z',bg2)
  i.tx(76,top+91,title,43,fg,SERIF,700,it=True)
  i.tx(78,top+190,format_hero(k,t['s'][k]),90,tone(ac,bg2,fg),HEAVY,700,sp=-3)
  for j,l in enumerate(caplines(LABEL[k].upper(),24)):i.tx(430,top+151+j*22,l,16,fg,MONO,700)
  chart(i,t,56,top+243,788,307,bg,fg,ac)
  dy=top+608
 det=story(t); ls=caplines(det,60)
 i.rect(48,dy-35,804,42+len(ls)*28,bg,.98,5)
 for n,l in enumerate(ls):i.tx(65,dy+n*29,l,23,fg,SANS,600)
 i.rect(40,1019,820,94,bg,.98);i.line(58,1028,842,1028,ac,1,.65)
 i.tx(58,1060,'2026–27 MEN’S BASKETBALL  /  '+asof.strftime('SNAPSHOT %b %-d').upper(),14,fg,MONO,700)
 i.tx(58,1086,'HARDWOOD BRICKS FINAL-SCORE FEED',14,fg,MONO)
 i.tx(842,1086,locvalue(t['games'])+' OVERALL',16,fg,MONO,700,'end')
 alt=f"{t['name']} men’s basketball: {format_hero(k,t['s'][k])} {LABEL[k].lower()}. {det} Snapshot {asof.strftime('%B %-d, %Y')}. Source: Hardwood Bricks finals feed."
 prefix=f'{t["league"]}-{key}'
 out=f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="1125" viewBox="0 0 900 1125" role="img" aria-labelledby="title desc"><title id="title">{html.escape(t["name"]+" — "+title)}</title><desc id="desc">{html.escape(alt)}</desc>'+''.join(i.s)+'</svg>'
 return prefix,out,title,alt,frame,mark,det
def render(svg):
 png=svg.with_suffix('.png')
 subprocess.run(['inkscape',str(svg),'--export-width=1200','--export-type=png','--export-filename='+str(png)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
 with Image.open(png) as im:
  assert im.size==(1200,1500)
  im.convert('RGB').save(svg.with_suffix('.webp'),quality=90,method=3)
 png.unlink()
def thumbnail(path, imgs, label):
 if not imgs:return
 ncols=min(8,len(imgs)); nrows=math.ceil(len(imgs)/ncols); sheet=Image.new('RGB',(ncols*218+20,nrows*273+76),'#101724')
 draw=ImageDraw.Draw(sheet);ft=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',18);draw.text((16,19),label,font=ft,fill='#fff1d9')
 for j,p in enumerate(imgs):
  with Image.open(p) as im: sheet.paste(ImageOps.contain(im,(206,258)),(15+218*(j%ncols),57+273*(j//ncols)))
 sheet.save(path,quality=92,subsampling=0)
def read_ivy(ivy,j):
 path=D(ivy); manifest=list(csv.DictReader((path/'IVY-EIGHT-publisher-manifest.csv').open()))
 return [(r,path/r['webp'],path/r['editable_svg']) for r in manifest]
def main():
 p=argparse.ArgumentParser();p.add_argument('--asof',required=True);p.add_argument('--output',default='dispatch');p.add_argument('--day',default='all');p.add_argument('--ivy',default='../ivy-beta/edition');p.add_argument('--retain-ivy',action='store_true');p.add_argument('--registry',default='leagues.py');o=p.parse_args()
 asof=dt.datetime.fromisoformat(o.asof).astimezone(ET); out=D(o.output);out.mkdir(parents=True,exist_ok=True); registry=make_registry(o.registry);by=collections.defaultdict(list)
 for t in registry:by[t['league']].append(t)
 for day, leagues in ROT:
  if o.day not in ('all',day):continue
  daypath=out/day;daypath.mkdir(exist_ok=True)
  for l in leagues:
   if l=='ivy' and o.retain_ivy: continue
   data=json.loads((D('feeds')/(l+'.json')).read_text()); assert data['season']==2027
   assert len(by[l])>=8
   for t in by[l]:
    t['games']=_games(data,t,asof);t['s'],t['detail']=stat(t['games'])
    assert len(t['games'])>=5
    t['feed_at']=data.get('live_at',data.get('fetched_at',''))
   choose(by[l])
  records=[]; imgs=[]; cache=[]
  for l in leagues:
   art=daypath/l;art.mkdir(exist_ok=True)
   if l=='ivy' and o.retain_ivy:
    import shutil
    canon={t['name']:t for t in by[l]}
    for r,web,svg in read_ivy(o.ivy,day):
     t=canon[r['school']]; prefix='ivy-'+t['team']
     wp=art/(prefix+'.webp'); shutil.copyfile(web,wp); shutil.copyfile(svg,art/(prefix+'.svg'));imgs.append(wp)
     records.append(dict(day=day,conference=l,team_key=t['team'],team=t['name'],asset=f'{l}/{prefix}.webp',editable=f'{l}/{prefix}.svg',headline=r['headline'],stat='Ivy beta',value='',supporting=r['alt_text'],alt=r['alt_text'],snapshot='2026-12-19 (Ivy beta)',team_last_final='',stat_source_url=r['source_url'],weekly_url=weekly(l),feed_timestamp='',game_ids='',frame='BETA',decor='BETA'))
    continue
   for j,t in enumerate(by[l]):
    base,svg,title,alt,frame,mark,detail=make(t,j,asof);sp=art/(base+'.svg');sp.write_text(svg);cache.append(sp);imgs.append(sp.with_suffix('.webp'))
    records.append(dict(day=day,conference=l,team_key=t['team'],team=t['name'],asset=f'{l}/{base}.webp',editable=f'{l}/{base}.svg',headline=title,stat=LABEL[t['metric']],value=format_hero(t['metric'],t['s'][t['metric']]),supporting=detail,alt=alt,snapshot=asof.isoformat(),team_last_final=t['games'][-1]['day'],stat_source_url=source(l),weekly_url=weekly(l),feed_timestamp=t['feed_at'],game_ids=';'.join(z['id'] for z in t['games']),frame=frame,decor=mark))
  with ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(render,cache))
  assert len(records)==len(imgs)==len({r['team_key'] for r in records})==sum(len(by[l]) for l in leagues)
  with (daypath/'manifest.csv').open('w',newline='') as f:
   w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
  for l in leagues:thumbnail(daypath/(l+'-preview.jpg'),[p for p in imgs if p.parent.name==l], 'BRICKSIT WEEKLY / '+by[l][0]['league_short'].upper())
  with zipfile.ZipFile(out/(day+'-BricksIt-graphics.zip'),'w',zipfile.ZIP_DEFLATED) as z:
   for f in sorted(daypath.rglob('*')):
    if f.is_file(): z.write(f,f.relative_to(daypath))
  with zipfile.ZipFile(out/(day+'-BricksIt-graphics.zip')) as z: assert z.testzip() is None and len(z.namelist())==len(imgs)*2+1+len(leagues)
  print(day,len(records),len(cache),flush=True)
 # Aggregate index for the publisher, never an auto-publish directive
 merged=[r for day,_ in ROT for r in (list(csv.DictReader((out/day/'manifest.csv').open())) if (out/day/'manifest.csv').is_file() else [])]
 if merged:
  with (out/'Team-art-manifest.csv').open('w',newline='') as f:
   w=csv.DictWriter(f,fieldnames=list(merged[0]));w.writeheader();w.writerows(merged)
  assert len(merged)==len({x['team_key'] for x in merged})
  print('Verified teams:',len(merged),flush=True)
if __name__=='__main__':main()
