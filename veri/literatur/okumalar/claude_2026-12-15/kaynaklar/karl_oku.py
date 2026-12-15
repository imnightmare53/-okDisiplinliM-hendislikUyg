import numpy as np, sys
from PIL import Image, ImageDraw
FREQ=[100,125,160,200,250,315,400,500,630,800,1000,1250,1600,2000,2500,3150,4000]
def calib(g):
    col=g[:,int(g.shape[1]*0.5)]
    # yatay ızgara çizgileri: her koyu koşunun ortası
    def runs(prof,lo,hi,th=180):
        out=[];cur=[]
        for i in range(lo,hi):
            if prof[i]<th: cur.append(i)
            elif cur: out.append(np.mean(cur));cur=[]
        return out
    return runs
def maskeler(s=15):
    yy,xx=np.mgrid[-s:s+1,-s:s+1]
    kare=(abs(xx)<=s-2)&(abs(yy)<=s-2)
    kose=((abs(xx)>=s-6)&(abs(xx)<=s-3)&(abs(yy)>=s-6)&(abs(yy)<=s-3))
    # üçgen: tepe yukarıda, taban aşağıda; merkez = ağırlık merkezi civarı
    h=2*s-2; top=-s+2
    ucg=(yy>=top)&(yy<=s-2)&(abs(xx)<= (yy-top)/h*(s-1))
    altkose=(yy>=s-6)&(yy<=s-3)&(abs(xx)>=s-7)&(abs(xx)<=s-4)
    ustkose=(yy>=-s+3)&(yy<=-s+7)&(abs(xx)>=s-8)&(abs(xx)<=s-4)
    return kare,kose,ucg,altkose,ustkose
def ara(g,cx,y0,y1,tip,s=15):
    kare,kose,ucg,altkose,ustkose=maskeler(s)
    best=(-9,None)
    for y in range(y0+s,y1-s):
        w=g[y-s:y+s+1,cx-s:cx+s+1]
        if tip=='kare':
            d=w<100
            sc=d[kare].mean()+0.5*d[kose].mean()
        else:
            gr=(w>=95)&(w<=150)
            sc=gr[ucg].mean()+0.5*gr[altkose].mean()-0.7*(gr[ustkose].mean())
        if sc>best[0]: best=(sc,y)
    return best
