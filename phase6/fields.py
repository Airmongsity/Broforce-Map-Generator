"""Learn candidate preferences and short-range associations. Inference is NumPy only."""
from pathlib import Path
import json,sys,functools
from collections import Counter,defaultdict
import numpy as np
from scipy.ndimage import uniform_filter,distance_transform_cdt
P=Path(__file__).resolve().parent
TYPES=['Mook','MookDoor','Cage','CheckPoint','Crate','IndoorDoodad','OutdoorDoodad','TreeBackground','TreeBushBackground','Fence','AmmoCrate']
def clearance(mask,axis):
    # Count consecutive true tiles from this cell (inclusive).
    d=np.arange(mask.shape[axis],dtype=np.int32)
    d=d[:,None] if not axis else d[None,:]
    return d-np.maximum.accumulate(np.where(mask,-1,d),axis=axis)
def sides(mask):
    return np.minimum(24,clearance(mask,1)-1),np.minimum(24,clearance(mask[:,::-1],1)[:,::-1]-1)
def candidates(a,theme):
    f,b=a;h,w=f.shape
    air=np.isin(f,[0,56])
    climb=np.isin(f,[4,51,55,60,79])
    foot=air&np.roll(air,-1,0)
    foot[-1]=0
    support=~(air|climb)
    stand=foot&np.roll(support,1,0);stand[0]=0
    Y,X=np.nonzero(stand);n=len(X)
    features=[]
    def add(a):
        v=np.asarray(a);features.append(v[Y,X] if v.ndim==2 else v)
    add(np.full(n,theme=='Forest'))
    below=f[Y-1,X]
    for mat in ([12,13,35,36],[2,9],[1,7],[6,40,42,43],[30,65]):add(np.isin(below,mat))
    add(b!=0);add(np.roll(b,-1,0)!=0)
    add(np.minimum(clearance(air[::-1],0)[::-1],22))
    add(np.minimum(clearance(support,0)[Y-1,X],12))
    add(np.minimum(12,np.minimum(X,w-1-X)))
    add(np.minimum(16,Y));add((Y*10//h).clip(0,9))
    for m in [stand,foot|climb,b!=0]:
        left,right=sides(m)
        for v in (np.minimum(left,right),np.maximum(left,right),left+right):add(v)
    dist=distance_transform_cdt(~climb,metric='taxicab')
    add(np.where(dist==-1,20,np.minimum(dist,20)))
    add(np.logical_or(np.roll(climb,1,1),np.roll(climb,-1,1)))
    add(np.minimum(12,np.cumsum(support[::-1],axis=0)[::-1]))
    for m in [support,stand,b!=0]:
        for size in [(3,5),(9,11),(15,23)]:
            add(np.rint(uniform_filter(m.astype(np.float32),size=size,mode='constant')*100))
    return X,Y,np.stack(features,axis=1).astype(np.float32),stand
@functools.lru_cache(None)
def bundle():
    with np.load(P/'preference.npz',allow_pickle=False) as z:return {k:z[k] for k in z}
def estimate(X,z=None):
    if z is None:z=bundle()
    # Each tree is a flat array with self loops at its leaves.
    pos=np.broadcast_to(z['root'][:,None],(len(z['root']),len(X)))
    rows=np.arange(len(X))
    for depth in range(10):
        pos=np.where(X[rows,z['feature'][pos]]<=z['cut'][pos],z['lo'][pos],z['hi'][pos])
    values=z['prob'][pos].reshape(len(TYPES),-1,len(X)).mean(axis=1)
    return dict(zip(TYPES,values))
