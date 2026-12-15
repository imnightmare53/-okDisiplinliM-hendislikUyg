import pymupdf, numpy as np, collections, sys, json
def ogeler(p):
    out=[]
    for d in p.get_drawings():
        if not d.get('fill'): continue
        r=d['rect']; fill=tuple(round(c,2) for c in d['fill'])
        kinds=''.join(it[0] for it in d['items'])
        out.append(dict(r=r,fill=fill,kinds=kinds,items=d['items']))
    return out
def cerceveler(og):
    blk=[o for o in og if o['fill']==(0.0,0.0,0.0)]
    H=[o['r'] for o in blk if o['r'].width>100 and o['r'].height<1.5]
    V=[o['r'] for o in blk if o['r'].height>80 and o['r'].width<1.5]
    fr=[]
    for a in H:
        for b in H:
            if b.y0<a.y0-60 and abs(a.x0-b.x0)<1 and abs(a.x1-b.x1)<1:
                fr.append((round(a.x0,1),round(a.x1,1),round((b.y0+b.y1)/2,2),round((a.y0+a.y1)/2,2)))
    fr=sorted(set(fr)); res=[]
    for x0,x1,yt,yb in fr:
        # tikler: eksenden aşağı/yukarı uzanan ince dikdörtgenler
        xt=[(o['r'].x0+o['r'].x1)/2 for o in blk if o['r'].width<1.2 and 1.2<o['r'].height<4.5 and abs(o['r'].y0-yb)<1.5 and x0-1<o['r'].x0<x1+1]
        xl=[(o['r'].x0+o['r'].x1)/2 for o in blk if o['r'].width<1.2 and 2.6<o['r'].height<4.5 and abs(o['r'].y0-yb)<1.5 and x0-1<o['r'].x0<x1+1]
        yl=[(o['r'].y0+o['r'].y1)/2 for o in blk if o['r'].height<1.2 and 2.6<o['r'].width<4.5 and abs(o['r'].x1-x0)<1.5 and yt-1<o['r'].y0<yb+1]
        res.append(dict(frame=(x0,x1,yt,yb),xmaj=sorted(set(round(v,2) for v in xl)),ymaj=sorted(set(round(v,2) for v in yl))))
    return res
if __name__=='__main__':
    doc=pymupdf.open(sys.argv[1]); p=doc[int(sys.argv[2])]
    og=ogeler(p)
    for c in cerceveler(og): print(c)

NOM=[63,80,100,125,160,200,250,315,400,500,630,800,1000,1250,1600,2000,2500,3150,4000,5000,6300]
def merkez(o):
    k=o['kinds']
    if k=='re' or set(k)=={'c'}:
        r=o['r']; return ((r.x0+r.x1)/2,(r.y0+r.y1)/2)
    pts=[]
    for it in o['items']:
        if it[0]=='l': pts.append((it[1].x,it[1].y))
    a=np.array(pts); return (a[:,0].mean(),a[:,1].mean())
def seriler(p,cal,tanim):
    """tanim: {ad:(fill,kinds,w,h)}; cal: frame,xmaj,ymaj"""
    og=ogeler(p); x0,x1,yt,yb=cal['frame']
    xm=cal['xmaj']; kx=np.polyfit(range(0,7000,1000),xm,1)
    if len(cal['ymaj'])==5: ky=np.polyfit([1,0.75,0.5,0.25,0],cal['ymaj'],1)
    else: ky=np.polyfit([1,0],[yt,yb],1)
    out={}
    for ad,(fill,kinds,w,h) in tanim.items():
        pts=[]
        for o in og:
            r=o['r']
            if o['fill']==fill and o['kinds']==kinds and abs(r.width-w)<0.25 and abs(r.height-h)<0.25 and x0-3<r.x0 and r.x1<x1+3 and yt-3<r.y0 and r.y1<yb+3:
                cx,cy=merkez(o)
                f=(cx-kx[1])/kx[0]; a=(cy-ky[1])/ky[0]
                pts.append((f,a))
        res={}
        for f,a in pts:
            n=min(NOM,key=lambda q:abs(np.log(q/f)))
            if abs(np.log(n/f))<0.06: res[n]=round(a,3)
        out[ad]=dict(sorted(res.items()))
    return out
