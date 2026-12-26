"""A building bay consists of apertures, bearing strips and ordered doodads.

The training records are in local slab coordinates. Translate a whole set of
supports together and preserve the upright shared by consecutive storeys.
"""
from functools import lru_cache
from collections import Counter
import json
import numpy as np
from .placement import P

KINDS=('Scaffolding','ScaffoldingBackground')
# Palette characteristics measured with frame_wide and frame_depth.
# Keyed by theme. A wide panel occupies visual space even when its
# engine-side support component has only a single grid anchor.
WIDE_SLOTS={t:(3,4,5) for t in ('Jungle','Forest','BurningJungle','Desert','Hell')}
WIDE_SLOTS['City']=(7,)
BEHIND_WALL={'City':frozenset({7})}

def pitch(v):
    # Normal posts use a single slot and Unity's shared flip counter.
    # A sequence stores the real 2×2 anchors, from bottom to top.
    return 2 if isinstance(v,list) else 1

def fit_diagonals(seq,height,mirror):
    if height%2:return None
    if height==2 and len(seq)==1:
        return [7-seq[0] if mirror and seq[0] in (3,4) else seq[0]]
    # Preserve the user's triangular bracing preference. Repeat a period
    # only if the author actually demonstrated both directions in order.
    if len(seq)<2 or set(seq)!={3,4} or any(a==b for a,b in zip(seq,seq[1:])):return None
    return [seq[(i+int(mirror))%2] for i in range(height//2)]

@lru_cache(None)
def pool(theme,wide=False):
    filename='truss-wide.json' if wide else 'truss-stacks.json'
    groups=json.loads((P/'models'/filename).read_text('utf8'))[theme]
    freq=Counter(author for author,_,_ in groups)
    samples=[];desc=[];wt=[]
    for author,width,rows in groups:
        for trace in rows:
            layer=trace[0][1]
            w,h,b,built,posts=layer
            desc.append([w,h,b,built,len(posts),len(trace)-1])
            samples.append((author,trace,100*len(rows)/width))
            wt.append(1/(len(rows)*freq[author]**(1 if wide else .5)))
    return samples,np.array(desc).T,np.array(wt)

def sites(a,decks):
    f,b=a
    for district,(base,low,high) in enumerate(decks):
        chain=sorted(low+[base]+high,key=lambda p:p[2])
        for j,((l,r,y),(u,v,z)) in enumerate(zip(chain,chain[1:])):
            m=max(l,u);n=min(r,v);top=z-1
            if n-m<4 or not 2<=top-y<=12:continue
            xs=np.arange(m,n)
            ok=np.isin(f[y-1,m:n],[2,6,9,12,13,35])&np.isin(f[top,m:n],[2,6,9,12,13,35])
            ok&=(f[y:top,m:n]==0).all(0)
            if not ok.any():continue
            mass=(b[y:top,m:n]!=0).mean(0)
            built=np.isin(f[top,m:n],[2,6,9]).mean()
            yield (district,j),dict(l=m,r=n,y=y,z=top,w=n-m,x=xs[ok].tolist(),
                                    cover=mass,built=built,basement=z<=base[2])

def align(floors,trace,mirror,hidden_slots):
    """One variable per source axis, shared across all affected floors.

    Preserve the order of the axes up to reflection. A common usable
    abscissa must exist before committing any post of a multi-floor set.
    """
    axes={}
    origin=0
    for n,((shift,layer),floor) in enumerate(zip(trace,floors)):
        origin+=shift
        w,_,_,_,posts=layer
        for u,k,v,dark in posts:
            width=pitch(v)
            if width==2:
                v=fit_diagonals(v,floor['z']-floor['y'],mirror)
                if v is None:return
            target=floor['l']+((w-width-u if mirror else u)/(w-width))*(floor['w']-width)
            axes.setdefault(origin+u,[]).append((n,target,u,k,v,dark))
    prev={-10:(0,[])}
    for key in sorted(axes,reverse=mirror):
        parts=axes[key]
        valid=set.intersection(*(set(floors[n]['x']) for n,*_ in parts))
        options={}
        for x in sorted(valid):
            fits=[q for last,q in prev.items() if x-last>=2]
            if not fits:continue
            loss,track=min(fits,key=lambda q:q[0])
            for n,target,u,k,v,dark in parts:
                s=floors[n]
                if pitch(v)==2 and x+1 not in s['x']:break
                offset=x-s['l']
                cover=s['cover'][offset] if pitch(v)==1 else s['cover'][offset:offset+2].mean()
                if cover and pitch(v)==2 and hidden_slots.intersection(v):break
                cost=abs(x-target)+2.4*abs(dark-cover)
                if cost>max(4,s['w']*.48):break
                loss+=cost
            else:
                options[x]=(loss,track+[(x,parts)])
        if not options:return
        prev=options
    loss,track=min(prev.values(),key=lambda q:q[0])
    layers=[[] for s in floors]
    for x,parts in track:
        for n,_,u,k,v,dark in parts:layers[n].append((u,x,k,v,dark))
    return loss/sum(map(len,layers)),layers

def proposals(candidates,theme,seed,brief,wide):
    samples,(w,h,cover,built,count,paired),weight=pool(theme,wide)
    rng=np.random.default_rng([seed,16027+int(wide)])
    preference=np.array([4. if name==brief.get('author') else 1. for name,*_ in samples])
    options=[]
    for key,site in candidates.items():
        i,j=key
        keys=[]
        while (i,j+len(keys)) in candidates:keys.append((i,j+len(keys)))
        height=site['z']-site['y']
        deviation=1.8*abs(np.log(w/site['w']))+.48*abs(h-height)
        deviation+=2*abs(cover-site['cover'].mean())+1.8*abs(built-site['built'])
        prob=weight*preference*np.exp(-deviation)*np.sqrt(count)
        prob[count>len(site['x'])]=0
        # Sample separately by depth. A rare connected assembly should
        # compete on its fit, not vanish among hundreds of single floors.
        for depth in range(1,min(len(keys),int(paired.max())+1)+1):
            floors=[candidates[k] for k in keys[:depth]]
            p=prob*(paired==depth-1)
            if wide:
                # Incompatible sizes and unavailable diagonal sequences
                # cannot compete with feasible observations in the draw.
                for idx in p.nonzero()[0]:
                    if any(not fit_diagonals(v,s['z']-s['y'],False)
                           for s,(_,layer) in zip(floors,samples[idx][1])
                           for _,_,v,_ in layer[4] if pitch(v)==2):
                        p[idx]=0
            size=min(14 if depth==1 else 9,int((p>0).sum()))
            if not size:continue
            for rank,index in enumerate(rng.choice(len(samples),size=size,replace=False,p=p/p.sum())):
                name,trace,rate=samples[index]
                for mirror in (False,True):
                    fit=align(floors,trace,mirror,BEHIND_WALL.get(theme,frozenset()))
                    if fit is None:continue
                    loss,assignments=fit
                    layers=list(zip(keys,assignments))
                    errors=[deviation[index]]
                    for s,(_,layer) in zip(floors[1:],trace[1:]):
                        width,ht,wall,mass,_=layer
                        errors.append(1.8*abs(np.log(width/s['w']))+.48*abs(ht-(s['z']-s['y']))
                                      +2*abs(wall-s['cover'].mean())+1.8*abs(mass-s['built']))
                    area=sum(pitch(v) for row in assignments for _,_,_,v,_ in row)
                    score=loss+.24*sum(errors)/depth+.21*rank-.6*np.log(area/depth)
                    score-=1.15*np.log(depth)
                    # Measure only the aperture at the proposed post.
                    # A bright window elsewhere in the room buys nothing.
                    light=[1-s['cover'][x+dx-s['l']] for s,row in zip(floors,assignments)
                           for _,x,_,v,_ in row for dx in range(pitch(v))]
                    score-=1.45*sum(light)/len(light)+.55*np.log(height/3)
                    if 'site' in brief and i in (brief['site'],brief['site']+1):score-=.85
                    options.append((score+rng.gumbel()*.38,name,layers,rate))
    return options

def project(a,decks,tops,theme,seed,brief,reserved):
    candidates=dict(sites(a,decks))
    if not candidates:return []
    options=[q for wide in (False,True) for q in proposals(candidates,theme,seed,brief,wide)]
    # The winning example supplies a prevalence per 100 columns. Never
    # split an assembly to fit this soft target; keep remote streets free.
    if not options:return []
    # A new sample from the same author or a second possible address
    # should not buy a second independent draw of the map's style.
    rng=np.random.default_rng([seed,16029])
    author_cost={name:-rng.gumbel()*.5 for name in sorted({q[1] for q in options})}
    options.sort(key=lambda q:q[0]+author_cost[q[1]])
    goal=max(1,round(options[0][3]))
    occupied=set();assemblies=[]
    f,b=a
    for _,author,layers,rate in options:
        if any(key[0] in occupied for key,_ in layers):continue
        assembly=dict(author=author,stack=layers[0][0][0],members=[],rate=round(rate,2),theme=theme)
        for key,group in layers:
            site=candidates[key]
            l,r,y,z=map(int,(site['l'],site['r'],site['y'],site['z']))
            for _,x,k,v,dark in group:
                if pitch(v)==2 and BEHIND_WALL.get(theme,frozenset()).intersection(v):
                    reserved[y:z,x:x+2]=True
                # A narrow exposed pier may be carried by the open truss
                # itself. Continuous indoor lining and ladders keep priority.
                gap=pitch(v)==1 and not site['basement'] and tops[x]<=y and dark<.25
                if gap and x>l and x<r-1 and not f[y:z,x-1:x+2].any():
                    if not b[y:z,x-1].any() and not b[y:z,x+1].any():
                        b[y:z,x]=0
                        reserved[y:z,x]=True
                # Background slot 1 has a fixed diagonal. Slots 0 and 2
                # alternate within a contiguous run in the game.
                if k==1 and v==1:v=0
                assembly['members'].append([x,y,z,k,v])
        assemblies.append(assembly)
        occupied.add(assembly['stack'])
        if sum(len(set(m[1]for m in g['members'])) for g in assemblies)>=goal:break
    return assemblies

def objects(groups):
    # Interleaving two columns would change the shared flip counter.
    return [dict(type=KINDS[k],x=x,y=j,variation=v if size==1 else v[(j-y)//2],
                 scenerySpan=[0,size-1,size],role='层间桁架')
            for g in groups for x,y,z,k,v in g['members'] for size in (pitch(v),) for j in range(y,z,size)]

def verify(a,groups,units):
    if not groups:return
    expected=objects(groups)
    actual=[u for u in units if u['type'] in KINDS]
    fields=('x','y','type','variation')
    assert [[o[k] for k in fields] for o in actual]==[[o[k] for k in fields] for o in expected]
    marks=[i for i,u in enumerate(units) if u['type'] in KINDS]
    assert marks==list(range(marks[0],marks[0]+len(marks)))
    from battle import cells
    footprints=[p for u in expected for p in cells(u)]
    assert all(cells(u)==cells(v) for u,v in zip(actual,expected))
    tiles=set(footprints)
    assert len(tiles)==len(footprints)
    f=a[0]
    for g in groups:
        for x,y,z,k,v in g['members']:
            size=pitch(v)
            assert 0<=x<=f.shape[1]-size and 1<=y<z<len(f) and z-y>=2
            if size==2:
                assert k==1 and len(v)*2==z-y and fit_diagonals(v,z-y,False)==v
                if 'theme' in g:
                    assert set(v)<=set(WIDE_SLOTS[g['theme']])
                    if BEHIND_WALL.get(g['theme'],frozenset()).intersection(v):
                        assert not a[1,y:z,x:x+size].any()
            assert not f[y:z,x:x+size].any() and not (k==1 and v==1)
            assert not np.isin(f[[y-1,z],x:x+size],[0,4,51,55,56,60,79]).any()
    for u in units:
        if u['type'] not in KINDS:assert tiles.isdisjoint(map(tuple,cells(u))),u
