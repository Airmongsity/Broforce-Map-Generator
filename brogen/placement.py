"""Conditional point/mark model for native Broforce objects. Inference needs NumPy/SciPy."""
from pathlib import Path
import json
from functools import lru_cache
import numpy as np
from scipy.ndimage import distance_transform_edt,uniform_filter,maximum_filter
P=Path(__file__).resolve().parent
ENV=tuple(json.loads((P/'themes.json').read_text('utf8')))
ANCHORS=('SpawnPoint','PureEvil','CheckPoint','Cage','AmmoCrate','Crate','MookDoor','WallOfGuns')
ART=('IndoorDoodad','OutdoorDoodad','BackgroundWindowStone','HangingDoodads','HellDecoration','PureEvilDecor')
def channel(k,v,t):
    if k=='Mook' and t!='Hell':return 'soldier'
    if k=='HellEnemy' and t=='Hell':return 'demon' if v<12 else 'chief'
    if k=='Miniboss' and t!='Hell':return 'chief'
    if k in ART:return t
    if k=='Zipline':return 'wire'
    return None

def runs(mask,axis):
    i=np.arange(mask.shape[axis],dtype=np.int32)
    i=i[:,None] if axis==0 else i[None,:]
    return i-np.maximum.accumulate(np.where(mask,-1,i),axis=axis)

def features(a,theme,anchors,x,y):
    """Identical observations at occupied, unoccupied and proposed cells."""
    f,b=a;h,w=f.shape
    free=np.isin(f,(0,56))
    ladder=np.isin(f,(4,51,55,60,79))
    stand=free&~np.roll(free|ladder,1,axis=0);stand[0]=False
    X=[x/w,y/h,np.minimum(x,w-1-x),np.minimum(y,h-1-y)]
    for t in ENV:X.append(np.full(len(x),float(theme==t)))
    X.append(f[np.maximum(y-1,0),x])
    X.append(b[y,x])
    for m in (free,stand,b!=0):
        for axis in (0,1):
            for flip in (False,True):
                dist=np.flip(runs(np.flip(m,axis),axis),axis) if flip else runs(m,axis)
                X.append(np.minimum(32,dist[y,x]))
        for s in (5,13):X.append(uniform_filter(m.astype('f'),size=s,mode='constant')[y,x])
    # No enemy or target decoration is in its own input.
    X.append(np.minimum(40,distance_transform_edt(~ladder)[y,x]) if ladder.any() else np.full(len(x),40))
    for k in ANCHORS:
        m=np.zeros_like(free)
        for kind,v,u,j in anchors:
            if kind==k and 0<=u<w and 0<=j<h:m[j,u]=True
        X.append(np.minimum(40,distance_transform_edt(~m)[y,x]) if m.any() else np.full(len(x),40))
    return np.column_stack(X).astype('f')

def proba(tree,X):
    # The exported forest contains only split thresholds and leaf histograms.
    answer=np.zeros((len(X),len(tree['prior'])),dtype='f')
    for root in tree['roots']:
        ix=np.full(len(X),root,dtype=np.int32)
        for _ in range(int(tree['depth'])):
            col=tree['feature'][ix]
            nxt=np.where(X[np.arange(len(ix)),col]<=tree['threshold'][ix],tree['left'][ix],tree['right'][ix])
            ix=np.where(col<0,ix,nxt)
        answer+=tree['value'][ix]
    return answer/len(tree['roots'])

@lru_cache(None)
def model(name):
    with np.load(P/'models'/(name+'.npz'),allow_pickle=False) as f:return dict(f)

def predict(name,X):
    t=model(name)
    q=proba(t,X)
    return t,q[:,1:]/np.maximum(.005,q[:,0:1])

def signature(a,theme):
    f,b=a
    free=np.isin(f,[0,56])
    solid=~np.isin(f,[0,4,51,55,56,60,79])
    land=free & np.roll(solid,1,axis=0);land[0]=False
    return [*map(float,(t==theme for t in ENV)),float(solid.mean()),float((b!=0).mean()),
            float(np.mean(b[land]!=0)) if land.any() else 0.,float(land.mean()),
            float(np.mean(free.all(axis=0))),float(np.log1p(land.sum()))]
