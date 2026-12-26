"""Bottom-left tile coordinates. These features describe geometry only, not damage."""
import numpy as np
from scipy.ndimage import maximum_filter
def offset(src,dx,dy,fill=False):
    h,w=src.shape
    out=np.full_like(src,fill)
    if abs(dx)<w and abs(dy)<h:
        out[max(-dy,0):min(h,h-dy),max(-dx,0):min(w,w-dx)]=src[max(dy,0):min(h,h+dy),max(dx,0):min(w,w+dx)]
    return out
def strip(src,l,r,b=0,t=0):
    return np.logical_and.reduce([offset(src,x,y) for x in range(l,r+1) for y in range(b,t+1)])
def extent(m,d,n=18):
    val=np.zeros_like(m,dtype=np.int16)
    for i in range(n):val=offset((1+val)*m,d,0)
    return val
def sites(mask):
    return [(int(x),int(y)) for y,x in zip(*np.where(mask))]
def near(mask,radius,h=0):
    return maximum_filter(mask,size=(2*h+1,2*radius+1),mode='constant',cval=0)
class Space:
    def __init__(self,grid):
        self.f,self.b=f,b=grid
        self.h,self.w=f.shape
        self.lad=lad=np.isin(f,[4,51,55,60,79])
        self.zero=z=np.isin(f,[0,56])
        self.clear=air=z|lad
        self.floor=deck=offset(~air,0,-1)
        self.room=room=strip(air,0,0,0,1)
        self.stand=stand=deck&room
        self.wall=wall=strip(b!=0,0,0,0,1)
        self.gate=stand&strip(z,-1,1,0,1)&strip(wall,-1,1)
        self.mouth=mouth=(lad&~offset(lad,0,-1))|(offset(lad,0,-1)&~lad)
        self.edge=lip=stand&(offset(~deck,-1,0)|offset(~deck,1,0))
        self.shaft=shaft=mouth|lip
        self.l,self.r=extent(air,-1),extent(air,1)
        self.l1,self.r1=extent(offset(air,0,1),-1),extent(offset(air,0,1),1)
        self.lf,self.rf=extent(stand,-1),extent(stand,1)
        self.lw,self.rw=extent(wall&room,-1),extent(wall&room,1)
        self.ceiling=ceiling=~offset(air,0,3)
        self.sight={};self.flank={}
        for d,length in [(-1,self.l),(1,self.r)]:
            self.sight[d]=sum((length>=i)&offset(shaft,d*i,0) for i in range(1,13))
            self.flank[d]=sum((length>=i)&offset(mouth,d*i,0) for i in range(1,11))
    def features(self,points):
        flag=lambda tag: self.mask([(x,y) for k,x,y,v in points if k==tag])
        gate=flag('MookDoor')
        # Cage uses upper row as anchor.
        cage=offset(flag('Cage'),0,1)
        unit=flag('Mook')
        return dict(indoors=self.wall,roof3=self.ceiling,lip=self.edge,ladder2=near(self.mouth,2),
            ladder3=near(self.mouth,3),ladder5=near(self.mouth,5),step3=near(self.shaft,3),
            gapLeft=offset(~self.floor,-1,0),gapRight=offset(~self.floor,1,0),
            end=(np.minimum(self.lf,self.rf)<=1),narrow=(self.lf+self.rf<=5),
            line8=np.maximum(self.l,self.r)>=8,farL=self.l>=7,farR=self.r>=7,
            clearL=self.l1>=6,clearR=self.r1>=6,back2=self.r<=2,
            ledgeL=self.sight[-1]>0,ledgeR=self.sight[1]>0,
            ladL=self.flank[-1]>0,ladR=self.flank[1]>0,
            halfwall=np.minimum(self.lw,self.rw)<=1,
            otherTier=near(offset(gate,0,-5),5,2)|near(offset(gate,0,5),5,2),
            rescue=near(cage,6,1),rescued=near(cage,8,6),
            left3=near(offset(unit,-2,0),1),right3=near(offset(unit,2,0),1),
            solo=~(near(offset(unit,-3,0),2)|near(offset(unit,3,0),2)),
            edge2=(np.minimum(self.l,self.r)<2),
            backingL=self.l<=2,top=strip(self.clear,0,0,2,5))
    def mask(self,pts):
        out=np.zeros_like(self.clear)
        for x,y in pts:
            if 0<=x<self.w and 0<=y<self.h:out[y,x]=True
        return out
