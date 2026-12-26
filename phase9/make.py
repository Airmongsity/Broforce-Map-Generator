"""Export full local maps without touching the existing Phase 8 workbench."""
from layout import *
from engine import file_for
import argparse

def supports(a,units,seed):
    # Background only. A candidate must span two actual surfaces with no
    # intervening ladder or object. Prefer the ends of exposed floor runs.
    f,b=a
    rng=np.random.default_rng([seed&0xffffffff,351])
    locked={c for o in units for c in cells(o)}|{(q['x'],q['y']) for q in units}
    opt=[];taken=set();posts=[]
    for x,y in sites(np.isin(f,[2,9,6])&offset(f==0,0,-1)):
        if x<2 or x>=f.shape[1]-2:continue
        j=y-1
        while j>0 and f[j,x]==0:j-=1
        h=y-j-1
        if not 3<=h<=13 or int(f[j,x]) in AIR:continue
        ps=[(x,z) for z in range(j+1,y)]
        if any(q in locked for q in ps):continue
        if np.count_nonzero(f[j+1:y,x-1:x+2])>h*.55:continue
        nearEnd=(0 in f[y,x-2:x+3])
        opt.append((float(rng.uniform())+.4*nearEnd-.02*h,ps))
    for score,ps in sorted(opt,reverse=True):
        if score<.44 or any(q in taken for q in ps):continue
        for x,y in ps:
            taken.update((x+t,y) for t in range(-4,5))
            posts.append(dict(type='ScaffoldingBackground',x=x,y=y,variation=0,role='层间背景支柱'))
    return posts

def excavation(plan):
    legs=plan.get('legs')
    return [legs[0][0]]+[b for a,b in legs] if legs else None

def create(seed,points=None,theme='Jungle',edition=0,section=generate_section,*,landscape=None,mode='standard',progress=None):
    requested=free(seed) if points is None else points
    a,p=section(seed,requested,theme=landscape or theme) if section is generate_section else section(seed,requested)
    p['source']='automatic' if points is None else 'sketch'
    if progress:
        progress(plain(dict(overview(seed,'underground',a,p),waypoints=p['waypoints'],legs=excavation(p))))
    start,end=p['start'],p['goal']
    w=p['walk']
    it=iter(w['points'])
    assert all(any(u==q for u in it)for q in p['waypoints'])
    orig=find_paths(a,start,end)
    assert 'intact' in {r['profile']for r in orig}
    items,stats=populate(a,p,[dict(w,profile='rifle'),*orig],seed,theme,mode=mode)
    # No sky parallax behind a sealed mass.
    items=[o for o in items if not o['type'].startswith('Parallax')]
    d=dict(a=a,p=p,paths=[*orig,w],items=items,seed=seed,theme=theme,stats=stats,mode=mode,kind='underground',edition=edition)
    if mode=='scenery':
        block=screen(d,items)
        d.update(current=items,b=block,walks=find_paths(block,start,end))
        verify(d,items)
        return d,items,dict(events=[],changed=[],single=True)
    crew=Director(d,edition).run()
    block=screen(d,crew)
    d.update(current=plain(crew),b=block,walks=find_paths(block,start,end))
    verify(d,d['current'])
    units,m=arrange(d)
    verify(d,units)
    assert replay(block,start,end,w) and all(replay(block,start,end,r)for r in d['walks'])
    assert any(r['profile']=='intact'for r in d['walks'])
    return d,units,m
