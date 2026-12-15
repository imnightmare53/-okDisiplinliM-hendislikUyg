import sys, glob, json, numpy as np
sys.path.insert(0,'/home/claude/betikler')
import lash_oku as L
from PIL import Image, ImageDraw
BANT=[250,315,400,500,630,800,1000,1250,1600,2000]
def isle(path, r=8.0):
    im,_,px,py,xb,(top,bot,lef,rig)=L.oku(path)
    blue,other=L.renkler(im)
    blue[:top+2]=False;blue[bot-1:]=False;blue[:,:lef+2]=False;blue[:,rig-1:]=False
    y0,y1=np.polyval(py,0),np.polyval(py,1)
    a=lambda y:float((y0-y)/(y0-y1))
    P=L.daireler(blue,other,r,lef,int(np.polyval(px,2300)),top+2,bot-2,0.8,4.5)
    def yakin(x,tol):
        c=[p for p in P if abs(p[0]-x)<=tol]
        return min(c,key=lambda p:(abs(p[0]-x),-p[2])) if c else None
    off=[yakin(np.polyval(px,f)+2,6) for f in (1000,1250,1600,2000)]
    dx=float(np.median([p[0]-np.polyval(px,f) for p,f in zip(off,(1000,1250,1600,2000)) if p]))
    m1={};m2={}
    for f in BANT:
        x=np.polyval(px,f)+dx
        p=yakin(x,3.0); m1[f]=p
        xs,ys,S=L.halka_harita(blue,other,r,x,x+0.1,top+2,bot-2,0.5)
        i=int(np.argmax(S[:,0])); m2[f]=(x,ys[i],S[i,0])
    img=Image.fromarray(im.astype('uint8')); d=ImageDraw.Draw(img)
    for f in BANT:
        if m1[f]: x,y,_=m1[f]; d.line([(x-5,y),(x+5,y)],fill=(255,140,0),width=1)
        x,y,_=m2[f]; d.line([(x,y-5),(x,y+5)],fill=(0,190,0),width=1)
    res={f:((a(m1[f][1]) if m1[f] else None),a(m2[f][1]),(m1[f][2] if m1[f] else 0),m2[f][2]) for f in BANT}
    return res,dx,img
if __name__=='__main__':
    ks=[int(a) for a in sys.argv[1:]] or range(1,21)
    fs=sorted(glob.glob('/home/claude/pdf/img_lash/f8-*.png'))
    for k in ks:
        res,dx,img=isle(fs[k-1]); img.save(f'/home/claude/pdf/kontrol3_{k:02d}.png')
        json.dump({str(q):v for q,v in res.items()},open(f'/home/claude/pdf/l3_{k:02d}.json','w'))
        fark=[abs(v[0]-v[1]) for q,v in res.items() if v[0] is not None]
        bos=[q for q,v in res.items() if v[0] is None]
        print(k,'dx=%.1f'%dx,'maxfark=%.3f'%max(fark),'bos',bos,' '.join(f'{q}:{v[0]:.3f}' if v[0] is not None else f'{q}:--' for q,v in res.items()),flush=True)
