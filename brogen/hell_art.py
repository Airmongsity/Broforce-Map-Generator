"""Structural decoration of a finished Hell section. No training maps at runtime."""
from functools import lru_cache
from pathlib import Path
import json
import numpy as np
from .native import Space
from .encounters import AIR,BRIDGE,validate
from scipy.ndimage import minimum_filter1d

MODEL=Path(__file__).with_name("models")/"hell-art.json"
# Measured visible extent in the native atlas, excluding additive halos.
# Affordance and probability are fitted separately in phase11/hell_fit.py.
# Slot 8 raises GeneratePole.Awake in an isolated native job.
SIZE={3:(1,2),4:(1,1),5:(1,1),6:(3,3),7:(3,3),
      14:(1,2),15:(1,2),16:(1,2),17:(1,2),18:(1,2)}
LIGHTS=range(14,19)
FLOOR_LIGHTS=range(14,18)

@lru_cache(None)
def model():
    return json.loads(MODEL.read_text('utf8'))

def envelope(v):
    w,h=SIZE[v]
    ceiling=model()['direction'][str(v)]<0
    return Space(w//2,w//2,h,h-1 if ceiling else 0,'ceiling' if ceiling else 'floor')

def surfaces(a):
    """Segment identity, exposed end, open sky, backing and headroom."""
    f,b=a
    sky=~np.maximum.accumulate((f!=0)[::-1],axis=0)[::-1]
    result={}
    for sign in (-1,1):
        solid=~np.isin(f,AIR if sign<0 else AIR+BRIDGE)
        ok=(f==0)&np.roll(solid,sign,axis=0)&(np.roll(f,-sign,axis=0)==0)
        ok[[0,-1]]=False
        end=~minimum_filter1d(ok,3,axis=1,mode='constant')
        high=np.roll(f,-2*sign,axis=0)==0
        if sign>0:high[-2:]=False
        else:high[:2]=False
        ctx=(b!=0).astype(int)+2*end+4*sky+8*high
        seg=np.cumsum(~ok,axis=1)
        result[sign]=(ok,ctx,seg)
    return result

def signature(a,faces):
    f,b=a
    ok,ctx,_=faces[1]
    n=max(1,int(ok.sum()))
    # Fractions independent of empty border/sky height.
    return np.array([(b[ok]!=0).sum()/n,((ctx[ok]&4)>0).sum()/n,
                     ((ctx[ok]&2)>0).sum()/n,faces[-1][0].sum()/n,
                     (f==0).all(axis=0).mean(),(f[:4]==0).all(0).mean(),
                     np.isin(f,[12,13,35,48,50]).mean()],float)

def choose(a,faces,seed):
    """Bootstrap a whole palette. Keep weather stable when recasting a grid."""
    profiles=model()['profiles']
    x=np.array([r['features'] for r in profiles])
    dist=(((x-signature(a,faces))/np.maximum(x.std(0),.05))**2).sum(1)
    index=np.argsort(dist,kind='stable')[:round(len(x)**.5)]
    rng=np.random.default_rng([seed&0xffffffff,907100])
    pool=[profiles[i] for i in index]
    design=profiles[int(rng.choice(index))]
    # The night references depend on lit silhouettes in the void. The
    # mountain planner has no such backdrop, keep these studies out of
    # automatic weather selection. Still learn their architecture.
    skies=[r for r in pool if r['environment']['weatherType']!='Night']
    weather=design if design in skies else (skies[int(rng.integers(len(skies)))] if skies else None)
    # Keep a coherent palette of standing lights. Calibrate total usage
    # with similar maps so a room full of one object isn't tiled everywhere.
    rates={}
    for vs in (FLOOR_LIGHTS,(18,),(3,),(4,5),(6,7)):
        keys=[str(v) for v in vs]
        q=np.array([[row['rates'][k]for k in keys]for row in pool])
        ref=np.array([design['rates'][k]for k in keys])
        average=q.mean(axis=0)
        if ref.sum():
            shares=ref/ref.sum()
        elif average.sum():
            shares=q[rng.choice(len(q),p=q.sum(1)/q.sum())]
            shares=shares/shares.sum()
        else:shares=average
        # Shrink the local mean towards the artist's per-support frequency.
        # A median here silently erases almost every suspended fixture.
        rates_all=np.array([sum(row['rates'][k]for k in keys) for row in profiles])
        amount=(q.sum()+rates_all.mean())/(len(pool)+1)
        if not shares.sum() and rates_all.sum():
            shares=np.array([sum(row['rates'][k]for row in profiles) for k in keys])
            shares/=shares.sum()
        rates.update(zip(keys,shares*amount))
    chains=np.mean([r['chains'] for r in pool]+[design['chains']],axis=0)
    return dict(design,rates=rates,chains=chains,environment=weather['environment'] if weather else {},
                skySource=weather['source'] if weather else None)

def chain_box(v,drop):
    # The pivot is the lower end of a variable-length chain. Type 2
    # reaches above that pivot and protrudes through a one-tile ceiling.
    if v not in (1,2,3,4) or not (2<=drop<=10):raise ValueError('unsupported hanging object')
    return Space(0,0,drop,0,'ceiling')

def suspend(site,a,level,rng,faces,out):
    trials=[]
    for v in range(1,5):
        mean=level['chains'][v]*faces[-1][0].sum()
        trials.extend([v]*int(mean+rng.random()))
    rng.shuffle(trials)
    for v in trials:
        bins=[]
        # Normalize by eligible sites per depth. Short drops would
        # otherwise get many more draws solely because more of them fit.
        for depth,row in enumerate(model()['drops'][v]):
            if depth<2 or not sum(row):continue
            valid=site.valid(chain_box(v,depth))
            y,x=site.y[valid],site.x[valid]
            if not len(y):continue
            live=site.empty[y-1,x]&~site.taken[y-1,x]
            for q in out:
                if q['type']=='HangingDoodads' or q['variation'] in LIGHTS:
                    live&=(np.abs(x-q['x'])>=2)|(np.abs(y-q['y'])>=2)
            for backed,weight in enumerate(row):
                if not weight:continue
                idx=np.flatnonzero(live&((a[1,y,x]!=0)==backed))
                if len(idx):bins.append((weight,x[idx],y[idx],depth))
        if not bins:continue
        p=np.array([q[0]for q in bins])
        _,xx,yy,depth=bins[rng.choice(len(p),p=p/p.sum())]
        j=rng.integers(len(xx))
        u,w=int(xx[j]),int(yy[j])
        site.taken[w:w+depth,u]=True
        out.append(dict(type='HangingDoodads',variation=v,x=u,y=w,role='可变长度悬饰',
                        layer='encounter',model='hell-art',drop=depth))

def relation(f,sign,y,l,r):
    """Two supports facing the same empty span, with or without a break."""
    if f[y,l:r+1].any():return None
    return int(np.isin(f[y-sign,l:r+1],AIR).any())

def finish(d,units,versions,site):
    """Only the intersection of all versions is buildable. Never edit a grid."""
    if site.t!='Hell' or d['theme']!='Hell':raise ValueError('expected Hell')
    grids=[a for _,a in versions]
    for a in grids:
        site.empty&=a[0]==0
        site.solid&=~np.isin(a[0],AIR)
        site.hard&=~np.isin(a[0],AIR+BRIDGE)
    a=grids[0]
    faces=surfaces(a)
    level=choose(a,faces,d['seed'])
    rng=np.random.default_rng([d['seed']&0xffffffff,d.get('edition',0)&0xffffffff,819078])
    data=model()
    marks=[]
    # Map-specific rates per available support, aggregated over similar views.
    for v in SIZE:
        direction=data['direction'][str(v)]
        ok,ctx,seg=faces[direction]
        box=envelope(v)
        valid=site.valid(box)&ok[site.y,site.x]
        if not np.any(valid):continue
        ids=np.flatnonzero(valid)
        x=site.x[ids];y=site.y[ids]
        effect=np.array(data['lift'][str(v)])[ctx]
        count=level['rates'][str(v)]*effect[ok].sum()
        n=int(np.floor(count+rng.random()))
        if n:marks.append([v,n,box,x,y,effect[y,x].copy(),seg[y,x]])
    order=[i for i,m in enumerate(marks) for _ in range(m[1])]
    rng.shuffle(order)
    out=[]
    for i in order:
        v,n,box,x,y,p,seg=marks[i]
        good=site.valid(box)
        legal=np.zeros_like(site.empty)
        legal[site.y[good],site.x[good]]=True
        weights=p*legal[y,x]
        nearest=np.full(len(x),13)
        joint=np.ones_like(weights)
        for item in out:
            u,w,old=item['x'],item['y'],item['variation']
            gap=np.abs(x-u)
            if v in LIGHTS and old in LIGHTS:
                weights[(gap<3)&(np.abs(y-w)<2)]=0
            if v in LIGHTS and old in LIGHTS and (v==18)==(old==18):
                for j in np.flatnonzero((y==w)&(gap<nearest)&(gap>0)&(weights>0)):
                    left,right=sorted((u,int(x[j])))
                    kind=relation(a[0],data['direction'][str(v)],w,left,right)
                    if kind is None:continue
                    nearest[j]=gap[j]
                    joint[j]=data['repeat'][kind][gap[j]] if old==v else data['switch']
                continue
            if v!=old:continue
            direction=data['direction'][str(v)]
            group=faces[direction][2][w,u]
            same=(seg==group)&(y==w)&(gap<=12)
            weights[same]*=np.asarray(data['gaps'][str(v)])[gap[same]]
        weights*=joint
        # Draw a related pair as a group some of the time. Continuous
        # surfaces and gaps compete with their own learned distance curves.
        if v in LIGHTS and np.any((nearest<=12)&(weights>0)) and rng.random()<data['runChance']:
            weights[nearest>12]=0
        if not weights.any():continue
        j=rng.choice(len(x),p=weights/weights.sum())
        u,w=int(x[j]),int(y[j])
        site.taken[w-box.rise:w-box.rise+box.height,u-box.left:u+box.right+1]=True
        out.append(dict(type='HellDecoration',variation=v,x=u,y=w,role='地狱建筑装饰',
                        layer='encounter',model='hell-art'))
    suspend(site,a,level,rng,faces,out)
    objects=units+out
    state=dict(d,current=objects,environment=level['environment'],
               finish_info=dict(source=level['source'],skySource=level['skySource'],
                                style=data['artist'],environment=level['environment']))
    for a in grids:validate(dict(state,a=a),objects)
    return state,objects
