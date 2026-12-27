"""Fit decorations to whole stretches of street, roof and ceiling.

Physical mounts come from the native prefabs. The support forest is learned
from human maps including empty runs. No target brightness or exposure quota.
"""
from functools import lru_cache
from pathlib import Path
import numpy as np
from .native import Space
from .canvas import resolve_weather
from .placement import predict

# (horizontal radius, height, distance of pivot above feet, foot radius)
SIGNS={8:(3,5,2,2),14:(3,5,2,2),13:(5,7,2,2),15:(4,7,2,3),
       **dict.fromkeys((19,20,34),(3,9,0,1)),
       **dict.fromkeys((36,37),(3,11,0,1)),
       **dict.fromkeys((18,22,23,24,25,35),(6,9,0,1))}
HANG={'City':15,'Desert':14}
SLOTS=('street','billboard','ceiling')

def sections(a,ceiling):
    # Use terrain before any props, both in training and at generation time.
    # Horizontal stretches with headroom are the sampling units.
    from .encounters import AIR,BRIDGE
    f,b=a
    solid=~np.isin(f,AIR)
    hard=solid&~np.isin(f,BRIDGE)
    clear=(f==0)
    if ceiling:
        valid=clear&(b!=0)&np.roll(hard,-1,0)&np.roll(clear,1,0)&np.roll(clear,2,0)
        valid[:2]=False;valid[-1]=False
    else:
        valid=clear&(b==0)&np.roll(hard,1,0)&np.roll(clear,-1,0)
        valid[0]=False;valid[-1]=False
    valid[:,[0,-1]]=False
    yy,edge=np.where(np.diff(valid.astype('i1'),axis=1,prepend=0,append=0))
    return list(zip(yy[::2].tolist(),edge[::2].tolist(),edge[1::2].tolist()))

def observe(a,spans,theme,night):
    from .encounters import AIR
    f,b=a;h,w=f.shape
    solid=~np.isin(f,AIR)
    sky=~np.maximum.accumulate(solid[::-1],axis=0)[::-1]
    room=(b!=0)&~solid
    # Thickness, headroom, facade and ground context on both sides. A bare
    # roof and an open street can look identical at the anchor itself.
    runs=[]
    for y,l,r in spans:
        u=np.arange(l,r)
        below=np.maximum(y-np.arange(1,9)[:,None],0)
        above=np.minimum(y+np.arange(0,10)[:,None],h-1)
        foot=solid[below,u]
        inner=room[below,u]
        base=f[max(0,y-1),l:r]
        side=slice(max(0,l-5),min(w,r+5))
        runs.append([r-l,y/h,sky[y,u].mean(),foot[:3].all(0).mean(),foot.mean(),
                     inner[1:3].all(0).mean(),inner.mean(),solid[above,u].mean(),
                     room[above,u].mean(),solid[below,side].mean(),room[below,side].mean(),
                     np.isin(base,[2,9,13,12,35]).mean(),np.median(base),
                     min(l,w-r),theme=='Desert',night])
    return np.asarray(runs,'f')

@lru_cache(None)
def forest():
    with np.load(Path(__file__).with_name('models')/'fixtures.npz',allow_pickle=False) as z:
        return dict(z)

def rates(slot,X):
    tree=forest()
    nodes=np.broadcast_to(tree[slot+'roots'],(len(X),len(tree[slot+'roots']))).copy()
    rows=np.arange(len(X))[:,None]
    for _ in range(int(tree['depth'])):
        col=tree[slot+'col'][nodes]
        left=X[rows,col]<=tree[slot+'cut'][nodes]
        nodes=np.where(col<0,nodes,np.where(left,tree[slot+'lo'][nodes],tree[slot+'hi'][nodes]))
    return tree[slot+'rate'][nodes].mean(1)

def is_night(site,d):
    weather=resolve_weather(site.t,d.get('environment'))
    return weather=='Night' or (site.t=='City' and weather=='NoChange')

def proposals(site,d,slot):
    spans=sections(site.grids[0],slot=='ceiling')
    if not spans:return
    X=observe(site.grids[0],spans,site.t,is_night(site,d))
    rng=np.random.default_rng([d['seed']&0xffffffff,d.get('edition',0)&0xffffffff,41053,SLOTS.index(slot)])
    for (y,l,r),(active,extra) in zip(spans,rates(slot,X)):
        if rng.random()<active:
            yield y,l,r,1+rng.poisson(extra/max(active,1e-6)),rng

def ceiling_box(theme,o):
    assert o['type']=='IndoorDoodad' and o['variation']==HANG[theme]
    return Space(0,0,1,0,'ceiling')

def preference(site,xx,yy,labels):
    ix=site.lookup[yy,xx]
    assert (ix>=0).all()
    tree,q=predict(site.t,site.X[ix])
    ids={name:i for i,name in enumerate(tree['labels'])}
    return q[:,[ids[name] for name in labels]].astype(float)+1.e-6

def locations(p,x,y,n,rng,spacing,placed):
    # Preserve the probability of an empty remainder. Renormalizing alone
    # would force the last light into a short gap when no good sites remain.
    available=np.ones(len(x))
    for u,w in placed:
        if abs(w-y)<=1:available*=spacing[np.minimum(abs(x-u),12)]
    for _ in range(n):
        if not len(x) or available.max()<rng.random():return
        weights=p*available
        if weights.sum()<=0:return
        u=int(rng.choice(x,p=weights/weights.sum()))
        placed.append((u,y))
        yield u
        available*=spacing[np.minimum(abs(x-u),12)]

def interior(site,d):
    if site.t not in HANG or not is_night(site,d):return
    v=HANG[site.t]
    valid=site.wall&site.empty&~site.taken
    valid&=np.roll(site.empty,1,0)&np.roll(site.empty,2,0)&np.roll(site.hard,-1,0)
    spacing=forest()['ceilingGap']
    placed=[]
    for y,l,r,n,rng in proposals(site,d,'ceiling'):
        x=np.flatnonzero(valid[y,l:r])+l
        if not len(x):continue
        p=preference(site,x,y,['IndoorDoodad#'+str(v)])[:,0]
        for u in locations(p,x,y,n,rng,spacing,placed):
            site.taken[y,u]=True
            site.out.append(dict(type='IndoorDoodad',variation=v,x=u,y=y,role='吊顶灯',
                                 layer='encounter',model='illumination',scenerySpan=[0,0,1]))

def fits_sign(site,y,x,v):
    radius,h,_,feet=SIGNS[v]
    l=x-radius;r=x+radius+1
    if l<1 or r>=site.w or y+h>site.h:return False
    rows=np.s_[y:y+h,l:r]
    if not site.hard[y-1,x-feet:x+feet+1].all():return False
    if not (site.empty[rows]&site.outside[rows]).all():return False
    # Lit panels stand on a narrow pedestal. The empty space to either
    # side of the feet can contain a crate or an actor on the same ledge.
    base=2 if SIGNS[v][2]==0 else 0
    return not (site.taken[y+base:y+h,l:r].any() or
                site.taken[y:y+base,x-feet:x+feet+1].any())

def signs(site,d):
    for y,l,r,n,rng in proposals(site,d,'billboard'):
        for _ in range(n):
            choices=[(x,v) for x in range(l,r) for v in SIGNS if fits_sign(site,y,x,v)]
            if not choices:break
            vs=list(SIGNS)
            xx,yy=np.array([(x,y+SIGNS[v][2])for x,v in choices]).T
            p=preference(site,xx,yy,['OutdoorDoodad#'+str(v)for v in vs])
            p=p[np.arange(len(choices)),[vs.index(v)for x,v in choices]]
            x,v=choices[rng.choice(len(choices),p=p/p.sum())]
            radius,h,rise,feet=SIGNS[v]
            base=2 if rise==0 else 0
            site.taken[y+base:y+h,x-radius:x+radius+1]=True
            site.taken[y:y+base,x-feet:x+feet+1]=True
            site.out.append(dict(type='OutdoorDoodad',variation=v,x=x,y=y+rise,role='广告牌',
                       layer='encounter',model='billboard',scenerySpan=[radius,radius,h],
                       sceneryRise=rise,sceneryFoot=[base,feet]))

class Street:
    """Draw one set of signs and street lamps, then sample other furniture.
    Never use the generic nearest-neighbor affinity to reproduce a lamp."""
    managed={'OutdoorDoodad#4'}

    def __init__(self,site,d,inventory):
        from .mission import envelope
        reserved,_=envelope(site.grids[0].shape,site.end,site.t)
        saved=[(x,y)for x,y in reserved if not site.taken[y,x]]
        for x,y in saved:site.taken[y,x]=True
        pending=len(site.out)
        signs(site,d)
        self.posts(site,d)
        for x,y in saved:site.taken[y,x]=False
        inventory['OutdoorDoodad']=max(0,inventory.get('OutdoorDoodad',0)-(len(site.out)-pending))
        self.previous=[]
        self.rng=np.random.default_rng([d['seed']&0xffffffff,d.get('edition',0)&0xffffffff,32117])

    def posts(self,site,d):
        # Product preference: use the same roadway footing as vehicles.
        # This is stricter than the physical mount. The human population
        # also contains terrace lamps. Billboards do not have this restriction.
        box=site.box['OutdoorDoodad#4']._replace(support='road')
        mask=np.zeros_like(site.empty)
        good=site.valid(box)
        mask[site.y[good],site.x[good]]=True
        placed=[]
        for y,l,r,count,rng in proposals(site,d,'street'):
            # The support classifier sees open road, covered road and roof
            # geometry. A two-column footprint must fit on the roadway.
            x=np.flatnonzero(mask[y,l:r])+l
            if not len(x):continue
            p=preference(site,x,y,['OutdoorDoodad#4'])[:,0]
            for u in locations(p,x,y,count,rng,forest()['streetGap'],placed):
                footprint=site.taken[y:y+box.height,u-box.left:u+box.right+1]
                if footprint.any():continue
                footprint[:]=True
                site.out.append(dict(type='OutdoorDoodad',variation=4,x=u,y=y,
                                role='路灯',layer='encounter',model='street',
                                scenerySpan=[box.left,box.right,box.height]))

    def accept(self,kind,v,x,y):
        if kind!='OutdoorDoodad' or v not in (7,17):return True
        gap=min((abs(x-u) for u,w in self.previous if abs(w-y)<=1),default=12)
        if self.rng.random()>=forest()['streetGap'][min(12,gap)]:return False
        self.previous.append((x,y))
        return True
