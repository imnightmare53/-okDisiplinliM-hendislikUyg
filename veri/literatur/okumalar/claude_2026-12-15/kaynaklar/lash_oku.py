import numpy as np, sys, json
from PIL import Image, ImageDraw
BANTLAR=[63,80,100,125,160,200,250,315,400,500,630,800,1000,1250,1600,2000,2500,3150,4000,5000,6300]
def kalibre(blk):
    H,W=blk.shape
    rows=np.where(blk.sum(1)>W*0.5)[0]; cols=np.where(blk.sum(0)>H*0.5)[0]
    top,bot=rows.min(),rows.max(); lef,rig=cols.min(),cols.max()
    def ticks(prof,lo,hi):
        c=[j for j in range(lo,hi) if prof[j]>=5]
        g=[];cur=[]
        for j in c:
            if cur and j-cur[-1]>2: g.append(np.mean(cur));cur=[]
            cur.append(j)
        if cur: g.append(np.mean(cur))
        return g
    cand=ticks(blk[top+3:top+12].sum(0),lef+5,rig-5)+ticks(blk[bot-11:bot-2].sum(0),lef+5,rig-5)
    best=None
    for sp in np.arange(100,140,0.1):
        exp=[rig-k*sp for k in range(1,7)]
        m=[min(cand,key=lambda c:abs(c-e)) for e in exp]
        err=sum(min(abs(c-e),4) for c,e in zip(m,exp))
        if best is None or err<best[0]: best=(err,sp,m,exp)
    err,sp,m,exp=best
    pts=[(7000-1000*k,mm) for k,(mm,e) in enumerate(zip(m,exp),1) if abs(mm-e)<2.5]
    assert len(pts)>=4,(pts,err)
    px=np.polyfit([a for a,_ in pts],[b for _,b in pts],1)
    lt=ticks(blk[:,lef+2:lef+11].sum(1),top+5,bot-5)
    ypts=[(1.0,top+0.5),(0.0,bot+0.5)]
    for k,v in [(1,0.75),(2,0.5),(3,0.25)]:
        e=top+(bot-top)*k/4
        c=[t for t in lt if abs(t-e)<4]
        if c: ypts.append((v,c[0]))
    py=np.polyfit([a for a,_ in ypts],[b for _,b in ypts],1)
    return px,py,(top,bot,lef,rig)
def oku(path):
    im=np.asarray(Image.open(path).convert('RGB')).astype(int)
    R,G,B=im[...,0],im[...,1],im[...,2]
    blk=(R<80)&(G<80)&(B<80)
    px,py,(top,bot,lef,rig)=kalibre(blk)
    blue=(B>140)&(R<110)&(G<110)&(B-R>60)
    blue[:top+2]=False;blue[bot-1:]=False;blue[:,:lef+2]=False;blue[:,rig-1:]=False
    xb={f:np.polyval(px,f) for f in BANTLAR if np.polyval(px,f)>lef+3}
    return im,blue,px,py,xb,(top,bot,lef,rig)

ANG=np.linspace(0,2*np.pi,48,endpoint=False)
def halka_skor(blue,x,y,r):
    H,W=blue.shape
    xs=np.clip(np.round(x+r*np.cos(ANG)).astype(int),0,W-1); ys=np.clip(np.round(y+r*np.sin(ANG)).astype(int),0,H-1)
    # 1px tolerans: halkanın içi/dışı
    s=0
    for d in (-1,0,1):
        xs2=np.clip(np.round(x+(r+d)*np.cos(ANG)).astype(int),0,W-1); ys2=np.clip(np.round(y+(r+d)*np.sin(ANG)).astype(int),0,H-1)
        s=np.maximum(s,blue[ys2,xs2])
    return s.mean()
def yaricap(blue,xb,py):
    best=[]
    for f in (2500,3150,4000,5000,6300):
        if f not in xb: continue
        x=xb[f]; sc=[]
        for r in np.arange(5,13,0.5):
            m=max((halka_skor(blue,x,y,r),y) for y in range(int(np.polyval(py,1))+5,int(np.polyval(py,0))-5))
            sc.append((m[0],r))
        best.append(max(sc)[1])
    return float(np.median(best))

def renkler(im):
    R,G,B=im[...,0],im[...,1],im[...,2]
    blue=(B>140)&(R<110)&(G<110)&(B-R>60)
    other=((G>120)&(R<120)&(B<120))|((R>150)&(G<100)&(B<100))|((R>150)&(B>150)&(G<100))|((R<80)&(G<80)&(B<80))
    return blue,other
def ciz(H,W,x0,y0,x1,y1,pts,r,tr,tl):
    yy,xx=np.mgrid[y0:y1,x0:x1]
    m=np.zeros(yy.shape,bool)
    for i,(cx,cy) in enumerate(pts):
        d=np.hypot(xx-cx,yy-cy); m|=np.abs(d-r)<=tr
        if i+1<len(pts):
            ax,ay=pts[i+1]; vx,vy=ax-cx,ay-cy; L2=vx*vx+vy*vy+1e-9
            t=np.clip(((xx-cx)*vx+(yy-cy)*vy)/L2,0,1)
            dd=np.hypot(xx-(cx+t*vx),yy-(cy+t*vy))
            m|=(dd<=tl)&(d>r+tr)  # çizgi halkanın içinden geçmez (çizim öyle değil ama güvenli)
    return m
def yontem_A(blue,other,xb,r=8.0,tr=1.3,tl=1.6,top=0,bot=None):
    H,W=blue.shape
    fs=sorted(xb); xs=[xb[f] for f in fs]
    # başlangıç: sütundaki mavi piksellerin medyanı
    ys=[]
    for x in xs:
        c=np.where(blue[:,int(round(x))-1:int(round(x))+2].any(1))[0]
        ys.append(float(np.median(c)) if len(c) else (top+bot)/2)
    ys=np.array(ys)
    for sweep in range(4):
        for i in range(len(fs)):
            lo=max(0,i-1); hi=min(len(fs)-1,i+1)
            x0=int(max(0,xs[lo]-r-3)); x1=int(min(W,xs[hi]+r+4))
            def skor(yc):
                yv=ys.copy(); yv[i]=yc
                pts=list(zip(xs[lo:hi+1],yv[lo:hi+1]))
                y0=int(max(0,min(yv[lo:hi+1])-r-4)); y1=int(min(H,max(yv[lo:hi+1])+r+5))
                m=ciz(H,W,x0,y0,x1,y1,pts,r,tr,tl)
                b=blue[y0:y1,x0:x1]; o=other[y0:y1,x0:x1]
                return (m&b).sum()-1.0*(m&~b&~o).sum()
            cand=np.arange(ys[i]-25,ys[i]+25.5,1.0)
            cand=cand[(cand>top)&(cand<bot)]
            sc=[skor(c) for c in cand]
            ys[i]=cand[int(np.argmax(sc))]
        # ince ayar 0.25 px
    for i in range(len(fs)):
        pass
    return dict(zip(fs,ys))
def yontem_B(blue,other,xb,r=8.0,top=0,bot=None):
    H,W=blue.shape; out={}
    for f,x in xb.items():
        best=(-1,None)
        for y in np.arange(top+3,bot-3,0.5):
            xs_=np.round(x+r*np.cos(ANG)).astype(int); ys_=np.round(y+r*np.sin(ANG)).astype(int)
            ok=(xs_>=0)&(xs_<W)&(ys_>=0)&(ys_<H)
            hit=np.zeros(len(ANG)); occ=np.zeros(len(ANG))
            for d in (-1,0,1):
                xs2=np.clip(np.round(x+(r+d)*np.cos(ANG)).astype(int),0,W-1); ys2=np.clip(np.round(y+(r+d)*np.sin(ANG)).astype(int),0,H-1)
                hit=np.maximum(hit,blue[ys2,xs2]); occ=np.maximum(occ,other[ys2,xs2])
            n=(1-occ*(1-hit)).sum()
            s=hit.sum()/max(n,8)
            if s>best[0]: best=(s,y)
        out[f]=best[1]
    return out

def halka_harita(blue,other,r=8.0,x0=0,x1=None,y0=0,y1=None,step=1.0):
    H,W=blue.shape
    x1=x1 or W; y1=y1 or H
    xs=np.arange(x0,x1,step); ys=np.arange(y0,y1,step)
    S=np.zeros((len(ys),len(xs)))
    ca,sa=np.cos(ANG),np.sin(ANG)
    for d in (-1,0,1):
        pass
    for j,x in enumerate(xs):
        for dd in (0,):
            pass
        X=np.clip(np.round(x+r*ca).astype(int),0,W-1)
        Xi=np.clip(np.round(x+(r-1)*ca).astype(int),0,W-1); Xo=np.clip(np.round(x+(r+1)*ca).astype(int),0,W-1)
        for i,y in enumerate(ys):
            Y=np.clip(np.round(y+r*sa).astype(int),0,H-1); Yi=np.clip(np.round(y+(r-1)*sa).astype(int),0,H-1); Yo=np.clip(np.round(y+(r+1)*sa).astype(int),0,H-1)
            hit=blue[Y,X]|blue[Yi,Xi]|blue[Yo,Xo]; occ=other[Y,X]|other[Yi,Xi]|other[Yo,Xo]
            n=(~(occ&~hit)).sum()
            S[i,j]=hit.sum()/max(n,10)
    return xs,ys,S
def daireler(blue,other,r,x0,x1,y0,y1,esik=0.8,mind=4.0):
    xs,ys,S=halka_harita(blue,other,r,x0,x1,y0,y1,0.5)
    pts=[]
    order=np.argsort(S,axis=None)[::-1]
    for idx in order:
        i,j=np.unravel_index(idx,S.shape)
        if S[i,j]<esik: break
        x,y=xs[j],ys[i]
        if all((x-a)**2+(y-b)**2>=mind**2 for a,b,_ in pts): pts.append((x,y,S[i,j]))
    return sorted(pts)
