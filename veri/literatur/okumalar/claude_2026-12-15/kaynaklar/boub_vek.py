import pymupdf, numpy as np, collections
BANT=[100,125,160,200,250,315,400,500,630,800,1000,1250]
def egriler(p,box):
    x0,y0,x1,y1=box; C=collections.defaultdict(list)
    for d in p.get_drawings():
        if d['type']!='s': continue
        col=tuple(round(x,2) for x in (d.get('color') or ())); w=round(d['width'],2)
        for it in d['items']:
            if it[0]=='l':
                a,b=it[1],it[2]
                if x0<=min(a.x,b.x) and max(a.x,b.x)<=x1 and y0<=min(a.y,b.y) and max(a.y,b.y)<=y1:
                    C[(col,w)].append((a.x,a.y,b.x,b.y))
            elif it[0]=='c':
                pts=[it[1],it[2],it[3],it[4]]
                for u,v in zip(pts,pts[1:]):
                    if x0<=min(u.x,v.x) and max(u.x,v.x)<=x1 and y0<=min(u.y,v.y) and max(u.y,v.y)<=y1:
                        C[(col,w)].append((u.x,u.y,v.x,v.y))
    return C
def oku(segs,xf,yf,f,tol=0.6):
    X=xf(f); ys=[]
    for ax,ay,bx,by in segs:
        lo,hi=min(ax,bx),max(ax,bx)
        if lo-1e-6<=X<=hi+1e-6 and hi-lo>1e-6:
            t=(X-ax)/(bx-ax); ys.append(ay+t*(by-ay))
    if not ys:
        # en yakın uç noktalar arası (kesikli çizgi boşluğu)
        P=sorted([(ax,ay) for ax,ay,_,_ in segs]+[(bx,by) for _,_,bx,by in segs])
        L=[q for q in P if q[0]<X]; R=[q for q in P if q[0]>X]
        if L and R and R[0][0]-L[-1][0]<tol*8:
            (xa,ya),(xb,yb)=L[-1],R[0]; ys=[ya+(X-xa)/(xb-xa)*(yb-ya)]
    if not ys: return None
    return yf(np.median(ys)), (max(ys)-min(ys))
