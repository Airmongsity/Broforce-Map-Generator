"""Geometry-only observations used by both inference and training."""
from collections import defaultdict
import numpy as np
from scipy.ndimage import median_filter

LADDERS=(4,51,55,60,79)
EARTH=(12,13,35,36,48,50,59,66,67,70,77)
MASONRY=(2,5,6,8,9,39,54,57,65,68,73,78,82,83)
def spans(m):
    return np.flatnonzero(np.diff(np.r_[False,m,False])).reshape(-1,2).tolist()

def observe(f, *, sections=None, panels=None, frames=None):
    solid=~np.isin(f,(0,56,*LADDERS));lad=np.isin(f,LADDERS)
    deck=np.isin(f,MASONRY)
    soil=np.isin(f,EARTH)
    h,w=f.shape
    yy=np.arange(h)[:,None]+1
    ground=np.max(soil*yy,axis=0)
    # A basement can remove every soil cell under a street. Extend a
    # neighboring earth lip along a contiguous slab before measuring height.
    # Never propagate up a staircase or across an unsupported gap.
    natural=ground.copy()
    ledge=deck|lad|np.isin(f,[1,7,61,64,74])
    for y in np.flatnonzero(deck.any(1)):
        for l,r in spans(ledge[y]):
            if r-l<4:continue
            banks=[natural[x]for x in (l-1,r) if 0<=x<w and natural[x]>0]
            if any(abs(int(z)-int(y+1))<=1 for z in banks):
                ground[l:r]=np.maximum(ground[l:r],y+1)
    # Wide, two-cell-clear platforms. A column of brick by itself is a wall.
    usable=(lad|deck)[:-2]&~solid[1:-1]&~solid[2:]
    strips=[];tops=np.zeros(w,int)
    for y in np.flatnonzero(usable.any(1)):
        for l,r in spans(usable[y]):
            if r-l<5 or solid[y,l:r].sum()<4:continue
            if r-l<=30:strips.append((int(y),l,r))
            tops[l:r]=int(y)+1
    pairs=[];stacks=np.zeros(w,int);links=defaultdict(int)
    for j,(y,l,r) in enumerate(strips):
        for z,a,b in strips[j+1:]:
            if z-y>10:break
            if z-y<3:continue
            u,v=max(l,a),min(r,b)
            if v-u<4:continue
            inside=solid[y+1:z,u:v]
            if (~inside.any(0)).sum()<.62*(v-u):continue
            stairs=[(x-u)/(v-u-1) for x in range(u,v) if lad[y+1:z+1,x].sum()>=z-y-1]
            edge=[int(0<=x<w and solid[y+1:z,x].mean()>.7)for x in [u-1,v]]
            pairs.append([r-l,a-l,b-r,z-y,stairs,edge])
            if frames is not None:
                frames.append(((l,r,int(y)),(a,b,int(z)),float(np.mean(ground[u:v]>y+2))))
            if panels is not None:
                background,geometry=panels
                covered=(background[y+1:z,u:v]!=0).mean(0)>=.5
                # Fraction and relative centre of the largest connected panel.
                i,k=max(spans(covered),key=lambda q:q[1]-q[0],default=(0,0))
                geometry.append([(k-i)/(v-u),(k+i)/(2*(v-u))])
            if (ground[u:v]<=y+2).mean()>=.5:
                k=links[y,l,r]+1
                links[z,a,b]=max(links[z,a,b],k)
                stacks[u:v]=np.maximum(stacks[u:v],k)
    # Avoid interpreting an absent floor as a cliff or a skyscraper.
    x=np.flatnonzero(ground)
    if len(x)<min(30,w*.4) or w<50:return None,pairs
    lo,hi=int(x.min()),int(x.max()+1)
    if hi-lo<50:return None,pairs
    x=np.arange(lo,hi)
    floor=median_filter(np.interp(x,np.flatnonzero(ground),ground[ground>0]),size=5)
    sky=(np.maximum(ground,tops)[x]<h-2)
    if sky.mean()<.6:return None,pairs
    profiles=[]
    for start in np.unique(np.linspace(0,max(0,len(x)-100),max(1,round(len(x)/100)),dtype=int)):
        idx=x[start:start+100];y=floor[start:start+100]
        if (ground[idx]>0).mean()<.5:continue
        diff=y[12:]-y[:-12]
        match=(ground[idx[12:]]>0)&(ground[idx[:-12]]>0)
        if not match.any():continue
        # Contiguous platforms and visible level transitions are two independent proxies.
        heights=np.maximum(tops[idx]-y,0)
        metrics=[np.abs(diff[match]).mean(),(diff[match]==0).mean(),
                 heights.max(),stacks[idx].max(),(stacks[idx]>=2).mean(),
                 np.percentile(y,90)-np.percentile(y,10)]
        levels=[];floors=[];peaks=[];roof=[]
        for jj in np.array_split(np.arange(len(y)),4):
            levels.append(np.percentile(y[jj],35))
            floors.append(stacks[idx[jj]].max())
            # The strict overlap detector misses staggered towers, two-storey
            # atriums and structures built over a continuous long street.
            roof.append(np.percentile(heights[jj],85))
            peaks.append(np.percentile(y[jj],92)-levels[-1])
        profiles.append([*metrics,*(np.array(levels)-np.median(levels)),*floors,*peaks,*roof])
        if sections is not None:
            sections.append(occupancy(solid,soil,deck,lad,idx,y))
    return profiles or None,pairs

def occupancy(solid,soil,deck,lad,idx,street):
    """Measure overlapping *landings*, not the distance to an isolated roof.
    Keep the same crop, quarter order and family weight as observe().
    """
    from scipy.ndimage import minimum_filter1d,maximum_filter1d
    def wide(m):
        return maximum_filter1d(minimum_filter1d(m,5,axis=1),5,axis=1)
    clear=~solid[1:-1]&~solid[2:]
    floor=wide((deck|lad)[:-2]&clear)[:,idx]
    tunnel=wide((deck|lad|soil)[:-2]&clear)[:,idx]
    delta=1+np.arange(len(clear))[:,None]-street
    # Ladders contribute only within a run with load-bearing cells.
    bearing=maximum_filter1d(solid[:-2],5,axis=1)[:,idx]
    outside=floor&bearing&(delta>=2)
    inside=tunnel&bearing&(delta<=-3)&np.maximum.accumulate(solid[::-1],axis=0)[::-1][2:,idx]
    def count(m):
        # Adjacent rungs in the same shaft must not count as storeys.
        return (m&~np.vstack([np.zeros_like(m[:1]),m[:-1]])).sum(0)
    high,low=count(outside),count(inside)
    groups=np.array_split(np.arange(len(idx)),4)
    return np.array([[np.percentile(c[g],85) for g in groups] for c in (high,low)])
