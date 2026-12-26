"""Terrain priors estimated from the visible cross-sections of one theme.
Use aggregate relief, relative floor changes and transitions, never raw tiles.
"""
import numpy as np
import json
from functools import lru_cache
from .placement import model,P

@lru_cache(None)
def floors(theme):
    table=json.loads((P/'models/floors.json').read_text('utf8'))[theme]
    return [(r['i'],p,len(r['pairs'])) for r in table for p in r['pairs']]

def profile(theme,seed,*,occupancy=False):
    """A family-weighted bootstrap of two compatible sections, mirrored together."""
    table=model('relief');v=table[theme];wt=table[theme+'_weight']
    rng=np.random.default_rng([seed,8654])
    idx=rng.choice(len(v),p=wt/wt.sum())
    a=v[idx]
    # Range and number of stacked floors covary. Only combine similar relief.
    dist=np.mean(((v[:,:6]-a[:6])/np.maximum(v[:,:6].std(0),1.e-5))**2,axis=1)
    keep=np.argsort(dist,kind='stable')[:max(6,round(np.sqrt(len(v))))]
    other=rng.choice(keep,p=wt[keep]/wt[keep].sum())
    b=v[other]
    mix=rng.uniform(.55,.95)
    z=a*mix+b*(1-mix)
    if occupancy:
        data=model('sections')
        if not np.array_equal(table[theme+'_family'],data[theme+'_family']):
            raise ValueError('Retrain sections with the current relief data')
        density=data[theme]
        z=np.r_[z,(density[idx]*mix+density[other]*(1-mix)).ravel()]
    if rng.integers(2):
        z[6:]=z[6:].reshape(-1,4)[:,::-1].ravel()
    return z

def hillside(theme,seed,z):
    """A mountain request constrains terrain, not the number of buildings.
    Borrow relative elevation offsets from a compatible hill in this theme.
    Leave already in-range terrain alone. Avoid using a perfectly flat
    underlying road or a 100-block climb for every 'mountain' seed.
    """
    if 8<=z[5]<=32:return z
    table=model('relief')
    options=table[theme]
    ids=np.flatnonzero((options[:,5]>=8)&(options[:,5]<=32))
    if not len(ids):return z
    # Similar relief above street level, varying altitude of the street.
    v=options[:,[1,2,3,4]]
    dist=np.mean(((v[ids]-z[[1,2,3,4]])/v.std(0).clip(.001))**2,axis=1)
    prob=table[theme+'_weight'][ids]/(1+dist)**2
    rng=np.random.default_rng([seed,2759])
    other=options[rng.choice(ids,p=prob/prob.sum())]
    z=z.copy()
    mix=rng.uniform(.55,.95)
    flip=1 if rng.integers(2) else -1
    for k in (6,14):
        z[k:k+4]=z[k:k+4]*(1-mix)+other[k:k+4][::flip]*mix
    return z

def section_prior(theme,seed,n,base):
    from .canvas import size
    _,height=size()
    z=profile(theme,seed,occupancy=True)
    z=hillside(theme,seed,z)
    pos=np.linspace(0,3,n)
    sample=lambda x:np.interp(pos,np.arange(4),x)
    # The vertical budget is set by the requested height. Leave ground for a
    # buried crossing, plus clearance for the highest visible stack.
    levels=sample(z[6:10])
    stacks=sample(z[10:14])
    peaks=sample(z[14:18])
    # A narrow tower in an interior quarter should not vanish just
    # because two neighbouring quarters share one building site.
    exposed=z[22:26] if n==4 else (np.array([z[22],max(z[23:25]),z[25]]) if n==3 else sample(z[22:26]))
    buried=sample(z[26:30])
    spacing=np.median([p[3] for _,p,_ in floors(theme)])
    levels=np.clip(np.rint(levels+base),14,round(height*.6)).astype(int)
    # A single bridge can be forty blocks high. Only measured landings
    # and connected runs are evidence for adding more floors.
    stories=np.clip(np.rint(np.maximum(stacks,exposed)),0,8).astype(int)
    depth=np.clip(np.rint(buried),0,6).astype(int)
    levels=np.maximum(14,np.minimum(levels,height-7-np.minimum(height-21,stories*spacing))).astype(int)
    weight=peaks+buried*spacing
    focus=int(np.argmax(weight[:-1]+weight[1:]))
    if not weight.any():focus=int(seed%(n-1))
    if not depth.any() and stories.any():
        # No placement evidence for the requested underpass. Prefer a
        # crossing between the edge of a building and an open approach.
        edges=np.flatnonzero((stories[:-1]>0)!=(stories[1:]>0))
        if len(edges):
            focus=int(edges[np.argmax((weight[:-1]+weight[1:])[edges])])
    return levels.tolist(),stories.tolist(),focus,int(np.clip(round(peaks.max()),0,29)),float(z[1]),depth.tolist()

def proposal_seed(seed,kind,theme,base):
    from .canvas import size
    return _proposal_seed(seed,kind,theme,base,size())

@lru_cache(maxsize=128)
def _proposal_seed(seed,kind,theme,base,dimensions):
    """Fixed proposal distribution for legacy outdoor samplers only.
    Score unmodified proposals before any placement, export or render.
    """
    from engine import generate
    from .relief_metrics import observe
    seed=seed&0xffffffff
    rng=np.random.default_rng([seed,2392])
    candidates=[seed,*map(int,rng.integers(0,2**31-1,size=5))]
    target=profile(theme,seed)[:6]
    spread=np.std(model('relief')[theme][:,:6],0).clip(.001)
    scores=[]
    for j,s in enumerate(candidates):
        a,_=generate(s,kind,base)
        sample,_=observe(a[0])
        if sample:
            diff=(np.array(sample[0][:6])-target)/spread
            scores.append((float(diff@diff),j,s))
    return min(scores)[2] if scores else seed
