"""JuiceBox Bi-Daily episode art (Matthew, Nov 30 2026): a morning paper on cream newsprint.

    python -m mac.bidaily_art "Who Picks Up the Tab" 2026-11-30

The crew are ink engravings; Matthew is the one real color photo, taped on like a Polaroid. No "AI" labels
(Matthew: "will be obvious"). Writes templates/static/podcast/bi-daily/<date>-square.jpg (1500 px cover,
the Bluesky video still), -story.jpg (1080x1920) and -plate.jpg (1920x1080, YouTube hold plate and thumbnail).
"""
from __future__ import annotations

import sys
from datetime import date as _date
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .config import ROOT

STATIC = ROOT / "templates" / "static"
A = str(STATIC / "art" / "tops") + "/"
F = str(STATIC / "fonts") + "/"
PHOTO = STATIC / "podcast" / "bi-daily" / "matthew.png"
OUT = STATIC / "podcast" / "bi-daily"

CREAM=(243,236,221); INK=(38,32,28); ORANGE=(232,116,42); RULE=(90,78,66)
def font(n,s): return ImageFont.truetype(F+n,s)
def paper(w,h):
    rng=np.random.default_rng(7); n=rng.normal(0,4,(h,w,1))
    base=np.array(CREAM,float)[None,None,:]+n
    # gentle vignette
    yy,xx=np.mgrid[0:h,0:w]; d=((xx-w/2)/(w/2))**2+((yy-h/2)/(h/2))**2
    base-= (d[...,None]*10)
    return Image.fromarray(np.clip(base,0,255).astype('uint8'))
def engrave(name,size):
    im=Image.open(A+name+'.webp').convert('L').resize((size,size),Image.LANCZOS)
    im=ImageOps.autocontrast(im,cutoff=2).filter(ImageFilter.UnsharpMask(2,120))
    g=np.array(im,float)/255
    per=max(4,size//70)
    yy,xx=np.mgrid[0:size,0:size]
    # diagonal line screen: ink where the line is thicker than brightness allows
    phase=((xx+yy)%per)/per
    ink=np.abs(phase-0.5)*2 > g*0.95+0.05
    out=np.where(ink[...,None],np.array(INK),np.array(CREAM)).astype('uint8')
    o=Image.fromarray(out)
    m=Image.new('L',(size,size),0); ImageDraw.Draw(m).ellipse((0,0,size-1,size-1),fill=255)
    return o,m
def fit(d,text,fname,maxw,start):
    s=start
    while s>10:
        f=font(fname,s)
        if d.textlength(text,font=f)<=maxw: return f
        s-=2
    return font(fname,s)
def ctext(d,x,y,t,f,fill=INK):
    w=d.textlength(t,font=f); d.text((x-w/2,y),t,font=f,fill=fill)
def stamp(W,txt1,txt2,size):
    s=Image.new('RGBA',(size,size),(0,0,0,0)); d=ImageDraw.Draw(s)
    r=size//10
    d.rounded_rectangle((size*0.08,size*0.2,size*0.92,size*0.8),radius=r,fill=ORANGE+(255,))
    d.rounded_rectangle((size*0.12,size*0.25,size*0.88,size*0.75),radius=r*0.7,outline=CREAM+(255,),width=max(2,size//60))
    f1=font('AbrilFatface-Regular.ttf',int(size*0.24)); f2=font('OldStandard-Bold.ttf',int(size*0.085))
    ctext(d,size/2,size*0.28,txt1,f1,CREAM); ctext(d,size/2,size*0.58,txt2,f2,CREAM)
    return s.rotate(-8,resample=Image.BICUBIC,expand=False)
def polaroid(pw,caption,sub,angle=4):
    ph=Image.open(PHOTO).convert('RGB')
    w,h=ph.size; c=ph.crop((0,int(h*0.02),w,int(h*0.02)+int(w*1.1)))
    c=c.resize((pw,int(pw*1.1)),Image.LANCZOS).filter(ImageFilter.UnsharpMask(1.5,60))
    b=int(pw*0.06); bot=int(pw*0.20)
    card=Image.new('RGBA',(pw+2*b,c.size[1]+b+bot),(252,250,245,255)); card.paste(c,(b,b))
    d=ImageDraw.Draw(card)
    f1=font('OldStandard-Bold.ttf',int(pw*0.085)); f2=font('OldStandard-Italic.ttf',int(pw*0.06))
    ctext(d,card.size[0]/2,c.size[1]+b+bot*0.28,caption,f1); ctext(d,card.size[0]/2,c.size[1]+b+bot*0.52,sub,f2,RULE)
    # tape
    t=Image.new('RGBA',(int(pw*0.36),int(pw*0.11)),(236,226,196,200)); t=t.rotate(-angle-6,expand=True,resample=Image.BICUBIC)
    card=card.rotate(angle,expand=True,resample=Image.BICUBIC)
    sh=Image.new('RGBA',(card.size[0]+60,card.size[1]+60),(0,0,0,0)); a=card.split()[3].point(lambda v:90 if v>0 else 0)
    blk=Image.new('RGBA',card.size,(30,20,10,0)); blk.putalpha(a); sh.paste(blk,(38,44),blk); sh=sh.filter(ImageFilter.GaussianBlur(14))
    sh.alpha_composite(card,(10,10)); sh.alpha_composite(t,(int(sh.size[0]/2-t.size[0]/2),0))
    return sh
CAST=[('leslie','LESLIE PHYLLIS'),('brett','BRETT BUSBERGER'),('merv','MERV CRUTCH'),('shark','EDWIN SINCLAIR')]
def portraits(img,d,cx,cy,big,small,gap,label_f):
    order=[CAST[0],CAST[1],CAST[2],CAST[3]]
    sizes=[small,big,small,small]
    total=sum(sizes)+gap*3; x=cx-total/2
    for (n,lab),sz in zip(order,sizes):
        o,m=engrave(n,sz); y=cy-sz/2 + (0 if sz==big else (big-sz)/2*0.0)
        y=cy+ (big-sz)/2 - big/2
        img.paste(o,(int(x),int(y)),m)
        d.ellipse((x-3,y-3,x+sz+3,y+sz+3),outline=INK,width=max(2,sz//90))
        ctext(d,x+sz/2,y+sz+sz*0.07,lab,label_f)
        x+=sz+gap
def rules(d,x0,x1,y,th):
    d.rectangle((x0,y,x1,y+th*3),fill=INK); d.rectangle((x0,y+th*5,x1,y+th*6),fill=INK)
def square(head,date,out,W=3000):
    img=paper(W,W); d=ImageDraw.Draw(img); m=W*0.06; u=W/1000
    small=font('OldStandard-Bold.ttf',int(22*u))
    d.text((m,m),'MON · WED · FRI',font=small,fill=INK)
    t='CLEVELAND, OHIO'; d.text((W-m-d.textlength(t,font=small),m),t,font=small,fill=INK)
    ctext(d,W/2,m,date.upper(),small)
    d.rectangle((m,m+34*u,W-m,m+36*u),fill=INK)
    ctext(d,W/2,m+52*u,'The',font('OldStandard-Italic.ttf',int(44*u)))
    mf=fit(d,'JuiceBox Bi-Daily','AbrilFatface-Regular.ttf',W-2*m,int(150*u))
    ctext(d,W/2,m+92*u,'JuiceBox Bi-Daily',mf)
    ry=m+92*u+mf.size*1.42; rules(d,m,W-m,ry,2*u)
    tag='News, Cleveland and the world, three mornings a week · with A Few Minutes with Matthew'
    ctext(d,W/2,ry+16*u,tag,fit(d,tag,'OldStandard-Italic.ttf',W-2*m,int(24*u)))
    hf=fit(d,head.upper(),'OldStandard-Bold.ttf',W-2*m,int(110*u))
    ctext(d,W/2,ry+62*u,head.upper(),hf)
    py=ry+62*u+hf.size*1.35+150*u
    portraits(img,d,m+300*u,py,int(210*u),int(120*u),int(10*u),font('OldStandard-Bold.ttf',int(13*u)))
    p=polaroid(int(215*u),'MATTHEW HAGAN','',4)
    img.paste(p,(int(W-m-p.size[0]+25*u),int(py-150*u)),p)
    d.rectangle((m,W-m-42*u,W-m,W-m-40*u),fill=INK)
    ctext(d,W/2,W-m-28*u,'hardwoodbricks.com  ·  Keep it mid. Keep it real.',font('OldStandard-Italic.ttf',int(26*u)))
    s=stamp(W,'7 AM','MON · WED · FRI',int(210*u)); img.paste(s,(int(m+20*u),int(W*0.705)),s)
    img.save(out,quality=92)
def story(head,date,out,W=1080,H=1920):
    img=paper(W,H); d=ImageDraw.Draw(img); m=W*0.07; u=W/1000
    small=font('OldStandard-Bold.ttf',int(24*u))
    y=H*0.08
    ctext(d,W/2,y,'MON · WED · FRI  ·  '+date.upper(),small); y+=48*u
    d.rectangle((m,y,W-m,y+2*u),fill=INK); y+=24*u
    ctext(d,W/2,y,'The',font('OldStandard-Italic.ttf',int(52*u))); y+=70*u
    for line in ['JuiceBox','Bi-Daily']:
        f=font('AbrilFatface-Regular.ttf',int(175*u)); ctext(d,W/2,y,line,f); y+=f.size*1.08
    rules(d,m,W-m,y+55*u,2*u); y+=105*u
    words=head.upper().split(); lines=[]; cur=''
    hf=font('OldStandard-Bold.ttf',int(110*u))
    for w_ in words:
        t=(cur+' '+w_).strip()
        if d.textlength(t,font=hf)>W-2*m: lines.append(cur); cur=w_
        else: cur=t
    lines.append(cur)
    for l in lines: ctext(d,W/2,y,l,hf); y+=hf.size*1.1
    y+=40*u
    portraits(img,d,W/2,y+110*u,int(230*u),int(140*u),int(20*u),font('OldStandard-Bold.ttf',int(16*u)))
    p=polaroid(int(300*u),'MATTHEW HAGAN','',-4)
    img.paste(p,(int(W-m-p.size[0]+30*u),int(y+250*u)),p)
    s=stamp(W,'7 AM','MON · WED · FRI',int(280*u)); img.paste(s,(int(m),int(y+420*u)),s)
    img.save(out,quality=92)
def thumb(head,date,out,W=1280,H=720):
    img=paper(W,H); d=ImageDraw.Draw(img); m=W*0.045; u=W/1000
    bs=int(H*0.62); bx=int(W-m-H*0.79); by=int(H*0.08)
    o,mk=engrave('brett',bs); img.paste(o,(bx,by),mk)
    d.ellipse((bx-3,by-3,bx+bs+3,by+bs+3),outline=INK,width=4)
    p=polaroid(int(H*0.36),'MATTHEW','',5)
    img.paste(p,(int(W-p.size[0]+10*u),int(H-p.size[1]+30*u)),p)
    left=W-2*m-H*0.78-30*u
    small=font('OldStandard-Bold.ttf',int(22*u))
    d.text((m,m),'THE JUICEBOX',font=small,fill=INK)
    mf=fit(d,'Bi-Daily','AbrilFatface-Regular.ttf',left,int(170*u)); d.text((m,m+24*u),'Bi-Daily',font=mf,fill=INK)
    y=m+24*u+mf.size*1.2; rules(d,m,m+left,y+14*u,2*u); y+=48*u
    room=H-m-60*u-y
    for sz in range(int(92*u),20,-2):
        hf=font('OldStandard-Bold.ttf',sz); words=head.upper().split(); lines=[]; cur=''
        for w_ in words:
            t=(cur+' '+w_).strip()
            if d.textlength(t,font=hf)>left-150*u and cur: lines.append(cur); cur=w_
            else: cur=t
        lines.append(cur)
        if len(lines)*sz*1.05<=room: break
    for l in lines: d.text((m,y),l,font=hf,fill=INK); y+=hf.size*1.05
    d.text((m,H-m-26*u),date.upper()+'  ·  WITH BRETT BUSBERGER',font=small,fill=RULE)
    s=stamp(W,'7 AM','MON·WED·FRI',int(170*u)); img.paste(s,(int(W-m-170*u),int(m-50*u)),s)
    img.save(out,quality=92)


def make(head: str, day: str) -> dict[str, str]:
    d = _date.fromisoformat(day)
    when = d.strftime("%A, %b. ") + str(d.day) + d.strftime(", %Y")
    when = when.replace("May., ", "May ")
    OUT.mkdir(parents=True, exist_ok=True)
    sq, st, pl = OUT / f"{day}-square.jpg", OUT / f"{day}-story.jpg", OUT / f"{day}-plate.jpg"
    square(head, when, str(sq), W=1500)
    story(head, when, str(st))
    thumb(head, when, str(pl), W=1920, H=1080)
    rel = lambda p: str(p.relative_to(ROOT / "templates"))  # noqa: E731
    return {"cover": rel(sq), "story": rel(st), "plate": rel(pl)}


if __name__ == "__main__":
    print(make(sys.argv[1], sys.argv[2]))
