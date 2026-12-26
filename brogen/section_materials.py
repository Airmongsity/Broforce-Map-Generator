"""Whole-map material usage. Keep texture decisions out of the path solver."""
import numpy as np
from scipy.ndimage import distance_transform_cdt, maximum_filter1d, label, gaussian_filter
try:
    from .relief_metrics import EARTH, LADDERS
except ImportError:
    from relief_metrics import EARTH, LADDERS

def context(f,b):
    earth=np.isin(f,EARTH)
    above=np.maximum.accumulate(earth[::-1],axis=0)[::-1]
    back=np.isin(b,[15,20,47,62,75,76])
    return earth,back&above,back&~above

def fields(earth):
    y=np.arange(len(earth))[:,None]
    depth=maximum_filter1d(np.max((1+y)*earth,axis=0),9)-y
    thick=distance_transform_cdt(earth).clip(0,12)
    v=np.stack((depth[earth],thick[earth]),axis=1)
    return (v-v.mean(0))/v.std(0).clip(.1)

def measure(f,b):
    earth,inside,outside=context(f,b)
    if earth.sum()<100:return None
    grains=f[earth]
    dark=np.isin(grains,[12,35,48,66,67])
    cave=np.isin(grains,[35,66])
    # Depth does not explain lateral differences in geology. Estimate
    # what fraction of the unexplained variation is regional, retaining
    # neither a map of the residuals nor its absolute coordinates.
    v=fields(earth)
    target=dark-dark.mean()
    direction=np.linalg.solve(v.T@v+np.eye(2)*.02*len(v),v.T@target)
    residual=np.zeros(f.shape)
    residual[earth]=target-v@direction
    region=gaussian_filter(residual,(4,8))/gaussian_filter(earth.astype(float),(4,8)).clip(.05)
    spread=region[earth].std()
    brick=np.isin(b,[15,47,62,75])
    def part(w):
        return (w&brick).sum()/w.sum() if w.any() else -1.
    return [earth.mean(),inside.mean(),outside.mean(),dark.mean(),cave.mean(),
            *direction,part(inside),part(outside),spread]

def apply(a,theme,seed):
    from .placement import model
    rng=np.random.default_rng([seed,99281])
    f,b=a
    earth,inside,outside=context(f,b)
    examples=model('sections')[theme+'_strata']
    target=np.array([earth.mean(),inside.mean(),outside.mean()])
    error=(examples[:,:3]-target)/examples[:,:3].std(0).clip(.001)
    keep=np.argsort((error**2).sum(1),kind='stable')[:round(np.sqrt(len(examples)))]
    # Keep a coherent local palette instead of setting every cell to the mean.
    row=examples[rng.choice(keep)]
    dark,cave=row[3:5]
    if dark and earth.any():
        noise=np.random.default_rng([seed,34783]).normal(size=f.shape)
        region=gaussian_filter(noise,(4,8))[earth]
        values=fields(earth)@row[5:7]+row[9]*region/max(region.std(),1.e-6)
        y,x=np.nonzero(earth)
        # Smooth within the material only. A high-contrast depth field can
        # otherwise flip one isolated rock at each stair step.
        score=np.zeros_like(f,float)
        score[earth]=values
        values=gaussian_filter(score,1.1)[earth]/gaussian_filter(earth.astype(float),1.1)[earth]
        order=np.argsort(-values,kind='stable')
        def layer(q,material):
            if q>0:
                ok=order[:round(len(values)*float(q))]
                f[y[ok],x[ok]]=material
        layer(dark,35)
        layer(dark-cave,12)
    # Structural backings are chosen for entire connected wall panels.
    # Avoid splitting a facade into cells of alternating materials.
    for j,area in enumerate((inside,outside),7):
        p=row[j]
        if p<0:
            donors=examples[keep,j]
            p=donors[donors>=0].mean() if (donors>=0).any() else 0
        rooms,n=label(area&~np.isin(f,LADDERS))
        painted=np.r_[False,rng.random(n)<p][rooms]
        b[painted]=15
        # Carry the lower panel up to the rung that replaces a slab.
        rungs=area&np.isin(f,LADDERS)
        for y in np.flatnonzero(rungs.any(1)):
            near=np.roll(painted[y],1)|np.roll(painted[y],-1)
            if y:near|=b[y-1]==15
            b[y,rungs[y]&near]=15
