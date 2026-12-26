"""Jungle only. Bounds in tile-centre coordinates. No dependencies on the renderer."""
import numpy as np
from scipy.ndimage import label,find_objects,binary_dilation
from math import ceil
# Endpoint bounds of measured sprites, padded for integer pixel rounding.
BOUNDS={(3,0):(8,10.5),(3,1):(7,6.5),(3,2):(7,7.5),
        (2,8):(7,6.6),(2,0):(5,7),(1,23):(1.1,7.7),(1,0):(5,7),(1,1):(4.5,7)}
LIMIT={3:.34,2:.21,1:.11}
HALF=(14.1875,8)
def reach(k,v,half=HALF):
    # For an actually visible pixel P, abs(P-camera)<=half. Include a pixel
    # guard plus half a cell because top[] uses tile indices, not edges.
    a=LIMIT[k]
    return tuple(ceil((m+.08+a*b)/(1-a)+.5) for m,b in zip(BOUNDS[k,v],half))
def margin(x,y,plates,half=HALF):
    # Worst case per axis over the projected tile, every visible camera, and
    # both a pinned panorama and any k between zero and the measured bound.
    def safe(u,v):
        x1=abs(x-u)+.5;y1=y-v
        def gap(limit,d,h):
            # Static export is exactly tile aligned. The moving view uses
            # measured k in [0.32,0.34], with a separate 0.08 tile guard.
            return min(limit-d,limit-.08-max(d*.66+.34*h,d*.68+.32*h))
        return min(gap(8,x1,half[0]),gap(10.5,y1+.5,half[1]),gap(5.5,-y1+.5,half[1]))
    return max((safe(u,v) for u,v in plates),default=-999.)
def extent(sky):
    return np.where(sky,np.arange(len(sky))[:,None],len(sky)).min(0)
def ceiling(top,k,v,x):
    w,h=reach(k,v)
    return int(top[max(0,x-w):x+w+1].min())-h
def candidates(a,route,seed):
    f,b=a;h,w=f.shape
    # Small enclosed openings at ladder joints can otherwise reveal moving
    # edges. Permit infill only when adjacent to a proposed decoration.
    air=np.isin(f,[0,4,51,55,56,60,79]);sky=air&(b==0)
    lab,_=label(sky);holes=np.zeros_like(sky)
    for j,(ry,rx) in enumerate(find_objects(lab),1):
        if 0<rx.start<rx.stop<w and 0<ry.start<ry.stop<h and (lab==j).sum()<=4:holes|=lab==j
    top=extent(sky&~holes)
    yy,xx=np.indices(f.shape)
    near=np.zeros_like(sky)
    for x,y in route:
        near[y:min(h,y+3),x]=True
    mask=(f==0)&(b==20)&(xx>1)&(xx<w-2)
    rng=np.random.default_rng([seed,822])
    best=[]
    indoor=bool(np.all(top==h))
    for x in range(6,w-6,3 if indoor else 1):
        for span in (0,3):
            offsets=[x] if not span else [x-span,x+span]
            anchors=[(u,ceiling(top,3,0,u)) for u in offsets]
            # choose a common height so overlaps cannot pull apart
            y=min(v for u,v in anchors)
            plates=[(u,y) for u in offsets]
            if y< -5:continue
            # In a completely buried map there is no skyline from which
            # to infer height. Search through the actual occupied depth.
            caps=(10,9,8,7) if not indoor else range(10,3-y,-3)
            for cap in caps:
                roof=y+cap
                if roof<3:continue
                if indoor:
                    plates=[(u,roof-7) for u in offsets]
                    if not near[max(0,roof-6):roof+1,x-span-4:x+span+5].any():continue
                carve=mask&(abs(xx-x)<=span+4)&(yy<=roof)&(yy>=roof-6)
                labels,n=label(carve)
                if not n:continue
                for z in range(1,n+1):
                    part=labels==z
                    if part.sum()<11:continue
                    ys,xs=np.where(part)
                    if max(xs)-min(xs)<5 or max(ys)==min(ys):continue
                    mid=(int(min(ys))+int(max(ys)))/2
                    u=(int(min(xs))+int(max(xs)))/2
                    radius=(max(xs)-min(xs))/2
                    # Tilt and taper the cavity in the available space.
                    curve=np.sin(.52*(xx-u)+rng.uniform(0,6.28))
                    shape=((xx-u)/(radius+.55))**2+((yy-mid-.48*curve)/((max(ys)-min(ys))/2+.7))**2
                    shape+=.08*np.sin(.72*xx-.91*yy)
                    if indoor:
                        shape+=.22*np.sin(.77*xx+.38*yy)+.24*np.cos(.62*yy-.47*xx)
                    part&=(shape<=1.22)
                    blob,n=label(part)
                    if not n:continue
                    part=blob==(1+np.bincount(blob.ravel())[1:].argmax())
                    ys,xs=np.where(part)
                    if len(xs)<11 or max(xs)-min(xs)<5 or max(ys)==min(ys):continue
                    cells=list(zip(xs.tolist(),ys.tolist()))
                    if min(margin(i,j,plates) for i,j in cells)<0:continue
                    score=len(cells)+1.5*(near&part).sum()+2*(max(ys)-min(ys))-2*span-abs(x-u)+rng.uniform(0,3)
                    if indoor and not np.any(near&part):continue
                    best.append((float(score),cells,plates))
    return sorted(best,key=lambda p:-p[0]),holes,top
def decorate(a,route,seed):
    options,holes,top=candidates(a,route,seed)
    result=a.copy();b=result[1];chosen=[];items=[]
    rng=np.random.default_rng([seed,443])
    for score,cells,plates in options:
        x=round(np.mean([i for i,j in cells]))
        if any(abs(x-e['x'])<25 for e in chosen):continue
        lo=min(j for i,j in cells);hi=max(j for i,j in cells)
        y=(lo+hi)//2;side=int(rng.choice([-1,1]))
        layers=[(3,0,u,v)for u,v in plates]
        # Preserve a broad area of negative space; use different silhouettes.
        mid=int(rng.choice([8,0]))
        detail=int(rng.choice([23,23,1,0]))
        for k,v,u,t in [(2,mid,x+side*4,y-(2 if mid==0 else 1)),(1,detail,x-side*(2 if detail==23 else 4),y-3)]:
            vtop=ceiling(top,k,v,u)
            t=min(t,vtop)
            if t>=lo-5: layers.append((k,v,u,t))
        if len(layers)==len(plates):continue
        part=np.zeros_like(b,bool)
        for i,j in cells:part[j,i]=True
        rim=binary_dilation(part)&(b==20)
        fill=np.zeros_like(holes)
        for k,v,u,t in layers:
            dx,dy=reach(k,v)
            fill[:max(0,t+dy),max(0,u-dx):u+dx+1]=True
            items.append(dict(type='CaveParallax'+str(k),x=u,y=t,variation=v))
        b[fill&holes]=20
        b[rim]=46;b[part]=0
        chosen.append(dict(x=x,y=y,cells=cells,plates=plates,layers=layers,score=round(score,1)))
        if len(chosen)>=2:break
    return result,items,chosen
