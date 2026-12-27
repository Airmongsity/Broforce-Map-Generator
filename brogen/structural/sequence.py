"""Retain a native-scale feature from the seed instead of stretching it across every site."""
from dataclasses import replace
import numpy as np
from .duration import compose

def plan(seed,theme,width,height,base,bounds=None):
    region=compose(seed,theme,width,height,base)
    if region is None:return
    from brogen.relief import section_prior
    y,h,where,crest,plateau,d=section_prior(theme,seed,4,base)
    cols=len(region.level)
    # For the short transition range let the duration model own all land.
    # Use four original observations exactly once when the surroundings also fit.
    if cols<=4 or not any(h+d):return region
    y=np.asarray(y,dtype=float);h=np.array(h);d=np.array(d)
    U=np.array(region.floors);B=np.array(region.low);Y=np.array(region.level)
    # Prefer similar contours and an existing built-up area. A high building
    # segment can also stand over a previously unoccupied depression.
    matches=[]
    for j in range(cols-3):
        end=j+4
        span=region.bounds[end]-region.bounds[j]
        scale=abs(np.log(span/100))
        delta=np.diff(Y[j:end])-np.diff(y)
        grade=np.mean(abs(delta))
        similarity=np.mean(np.abs(np.log1p(U[j:end])-np.log1p(h))+np.abs(np.log1p(B[j:end])-np.log1p(d)))
        impact=(np.minimum(U[j:end],h)+np.minimum(B[j:end],d)).sum()
        cost=scale*2+grade/11+similarity-impact/6
        matches.append((cost,j))
    _,j=min(matches)
    use=slice(j,j+4)
    # The seed provides the programme, the continuous landform provides
    # the absolute elevation. Local relief is blended at the native scale.
    bias=Y[use]-y
    Y[use]=np.rint((Y[use]+y+np.median(bias))*.5)
    U[use]=h;B[use]=d
    U=np.minimum(U,(height-16)//4);B=np.minimum(B,(height-14)//4)
    Y=np.maximum(np.minimum(Y,height-7-U*4),np.maximum(14,B*4+5))
    spans=region.span.copy()
    for k in range(j,j+4):
        if U[k]+B[k] and region.floors[k]+region.low[k]==0:
            spans[k]=int(np.median([s for s in region.span if s>7]or [12]))
    return replace(region,level=Y.tolist(),floors=U.tolist(),low=B.tolist(),span=spans)

def adaptive(seed,theme,width,height,base,bounds):
    # The legacy law was observed on windows of at most 100 columns. Trust
    # it locally. Don't stretch one continuous built-up state (single floor
    # or stacked) past its observation horizon; model its duration instead.
    # There is no restriction on how dense the sampled result may be.
    if width<=100:return
    from brogen.relief import section_prior
    h=section_prior(theme,seed,len(bounds)-1,base)[1]
    state=np.minimum(np.asarray(h),2)
    edges=np.r_[0,np.flatnonzero(np.diff(state))+1,len(state)]
    if any(state[l] and bounds[u]-bounds[l]>100 for l,u in zip(edges,edges[1:])):
        return plan(seed,theme,width,height,base,bounds)
