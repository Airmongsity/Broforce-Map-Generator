"""A duration model over joint above/below-ground activity and terrain change.
Class labels, dimensions and mission constraints are explicit. The empirical law
of widths, adjacency, relief and vertical occupancy comes from fit.py.
"""
from functools import lru_cache
from pathlib import Path
import numpy as np
from dataclasses import dataclass

THEMES=['Forest','Jungle','City','Desert','Hell','BurningJungle']
HERE=Path(__file__).resolve().parent
def states(u,d):
    return np.where(u>0,1+np.digitize(u,[0,2,4]),(d>0).astype(int))
def normalize(a):return a/a.sum()

@lru_cache(6)
def transitions(theme):
    ar=np.load(HERE/'intervals.npz')['edges'].astype(float)
    # Undirected symmetry is included at fit time. Edge weights keep long
    # campaigns and multiple levels in a group from swamping other groups.
    group=ar[:,1].astype(int)
    p=ar[:,-1]/np.bincount(group,weights=ar[:,-1])[group]
    sel=(ar[:,0]==THEMES.index(theme))&(ar[:,5]>=14)
    a=ar[sel];p=normalize(p[sel])
    prev=states(a[:,2],a[:,3]);nxt=states(a[:,6],a[:,7])
    w=a[:,5].astype(int)
    sums=np.zeros((6,1+w.max(),5))
    for j in range(6):
        # Smoothing by a small contribution from the theme marginal.
        q=normalize(p*((prev==j)+.07)) if j<5 else p
        np.add.at(sums[j],(w,nxt),q)
    return a,p,w,prev,nxt,sums

@lru_cache(96)
def endings(theme,width):
    *_,sums=transitions(theme)
    # Messages for the unfilled suffix. First and last parcels reserve
    # spawn / exit clearances. The interior has no fixed number of parcels.
    beta=np.zeros((width+1,6));beta[0]=1
    for r in range(20,width+1):
        q=np.arange(20 if r==width else 14,min(r+1,sums.shape[1]))
        q=q[(q!=r)|(q>=20)]
        beta[r]=(sums[:,q,:]*beta[r-q,:5]).sum(axis=(1,2))
    return beta

def path(theme,W,rng):
    a,p,w,prev,nxt,sums=transitions(theme)
    beta=endings(theme,W)
    edges=[];left=W;st=5
    while left:
        lengths=np.arange(20 if left==W else 14,min(left+1,sums.shape[1]))
        lengths=lengths[(lengths!=left)|(lengths>=20)]
        likelihood=(sums[st,lengths,:]*beta[left-lengths,:5]).ravel()
        if not likelihood.sum():return []
        j=int(rng.choice(len(likelihood),p=normalize(likelihood)))
        width=int(lengths[j//5]);key=j%5
        q=p*(w==width)*(nxt==key)
        if st!=5:q*=((prev==st)+.07)
        if edges:
            prior=edges[-1]
            q*=np.exp(-np.minimum(6,.32*abs(a[:,2]-prior[6])+.25*abs(a[:,3]-prior[7])+.04*abs(a[:,4]-prior[5])))
        edges.append(a[rng.choice(len(q),p=normalize(q))])
        left-=width;st=key
    return np.asarray(edges)

@dataclass
class Landscape:
    bounds:list
    level:list
    floors:list
    low:list
    center:list
    span:list
    focus:int
    shoulder:int
    plateau:float
    grades:np.ndarray
    abyss:np.ndarray
    h:int
    def footprint(self,j,left,right):
        width=min(right-left,self.span[j])
        x=self.bounds[j];X=self.bounds[j+1]
        mid=x+(X-x)*self.center[j]
        l=int(np.clip(round(mid-width/2),left,right-width))
        return l,l+width
    def terrain(self,tops,decks,rng):
        # Exposed land between fronts follows native-scale, correlated contour
        # changes. A dry district does not require a rectangular street pad.
        bends=[];clips=[]
        for j,((l,r,h),below,above) in enumerate(decks):
            a,b=self.bounds[j:j+2]
            if above or below:
                bends.extend([(l,h),(r-1,h)])
                clips.append((l,r,h))
            else:
                bends.extend([(a+int((b-a)*t),h+z)for t,z in zip((.18,.5,.82),self.grades[j])])
        x=np.arange(len(tops))
        q=np.interp(x,*zip(*bends))
        # Discrete terraces of uneven horizontal reach. A large difference
        # between streets is distributed over a hillside, not a vertical wall.
        left=0
        while left<len(x):
            right=min(len(x),left+int(rng.integers(3,9)))
            tops[left:right]=int(np.clip(round(np.median(q[left:right])),8,self.h-10))
            left=right
        for l,r,h in clips:tops[l:r]=h
        tops[:8]=self.level[0];tops[-8:]=self.level[-1]
    def note(self):
        return dict(widths=np.diff(self.bounds).tolist(),focus=self.focus,mode='native duration')

@lru_cache(128)
def compose(seed,theme,W,H,base):
    if W<=100 or not theme:return
    rng=np.random.default_rng([seed,61873])
    # Sample complete paths conditional on a mountain crossing and some
    # elevation change. No prohibition on adjacent towers or high density.
    candidates=[]
    for j in range(16):
        a=path(theme,W,rng);n=len(a)
        if n<3:continue
        widths=a[:,5].astype(int);centre=np.cumsum(widths)-widths*.5
        roof=np.minimum(a[:,6].astype(int),min(8,(H-16)//4))
        depth=np.minimum(a[:,7].astype(int),min(6,(H-14)//4))
        # Project grade changes into the available vertical budget as one
        # contour. Never clip every peak to the same absolute street height.
        scale=np.minimum(.72*np.diff(centre),max(7,H*.21))
        delta=np.clip(a[1:,15],-scale,scale)
        raw=np.r_[0,np.cumsum(delta)]
        half=raw-np.median(raw)
        lower=np.maximum(13,depth*4+5)
        upper=np.maximum(lower,H-8-roof*4)
        goal=max(10,min(H*.23,W*.105))
        spread=np.ptp(raw)
        yscale=min(1.8,max(.85,goal/max(1,spread)))
        while yscale>.04 and np.max(lower-half*yscale)>np.min(upper-half*yscale):
            yscale*=.9
        lo=np.max(lower-half*yscale);hi=np.min(upper-half*yscale)
        if lo>hi:continue
        origin=np.clip(base,lo,hi)
        levels=np.rint(half*yscale+origin).astype(int)
        # Joint opportunities: a near pair for a gallery, plus room for
        # a change in elevation somewhere along the map. Prefer, don't force.
        adjacent=(abs(np.diff(levels))<=10)
        if not adjacent.any():continue
        merit=.2+np.minimum(2,depth[1:]+depth[:-1])+.4*((roof[1:]>0)!=(roof[:-1]>0))
        focus=int(rng.choice(n-1,p=normalize(merit*adjacent)))
        shoulder=int(np.clip(np.quantile(abs(a[:,15]),.8)+np.max(abs(a[:,10:13])),7,min(30,H*.3)))
        score=(.14+min(1.,np.ptp(levels)/goal))*(.3+min(1.,np.count_nonzero(roof)/max(2,n*.28)))
        candidates.append((score,a,levels,roof,depth,focus,shoulder))
    if not candidates:return
    _,a,levels,roof,depth,focus,shoulder=candidates[rng.choice(len(candidates),p=normalize(np.array([q[0]for q in candidates])))]
    bounds=np.r_[0,np.cumsum(a[:,5])].astype(int).tolist()
    widths=np.minimum(np.maximum(np.rint(a[:,9]),7),22).astype(int)
    return Landscape(bounds,levels.tolist(),roof.tolist(),depth.tolist(),a[:,8].tolist(),widths.tolist(),
                     focus,shoulder,float(a[:,14].mean()),np.clip(np.rint(a[:,10:13]),-10,10).astype(int),a[:,13],H)

def unconditioned(seed,theme,W,H,base,bounds):
    return compose(seed,theme,W,H,base)
