"""One pre-placement geometry decision for section, surface and subterranean plans.
The caller owns its path and mission checks. A remix never calls this entry point.
"""
from collections import OrderedDict
from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
from functools import lru_cache
import hashlib, os
from threading import RLock
import numpy as np
from scipy.ndimage import distance_transform_cdt, binary_dilation, binary_fill_holes, label
from .structural import common

_current=ContextVar('structure_engine',default=None)
_lock=RLock()
_cache=OrderedDict()
def enabled():
    return _current.get() not in (None,'off')

def current_engine():
    return _current.get()
@lru_cache(maxsize=4)
def _select(pref):
    if pref=='off':return 'off'
    if pref not in ('auto','cuda','cpu'):raise ValueError('Unknown BROGEN_STRUCTURE mode')
    if pref!='cpu':
        try:
            import torch
            if torch.cuda.is_available():return 'cuda'
        except (ImportError,OSError):
            if pref=='cuda':raise
        if pref=='cuda':raise RuntimeError('CUDA is not available')
    try:
        import onnxruntime
    except (ImportError,OSError):
        if pref=='cpu':raise
        return 'off'
    return 'cpu'

@contextmanager
def session(engine=None):
    """Do not install a model globally on the workbench request threads."""
    if engine is None and _current.get() is not None:
        yield _current.get()
        return
    import section11
    from .structural.sequence import adaptive
    pref=engine or os.environ.get('BROGEN_STRUCTURE','auto')
    with _lock:mode=_select(pref)
    token=_current.set(mode)
    try:
        with ExitStack() as ctx:
            if mode!='off':
                ctx.enter_context(section11.district_planning(adaptive))
                ctx.enter_context(section11.material_planning(mountain,include_structure=True))
            yield mode
    finally:_current.reset(token)

def _mask(a,s,t,info,seed,kind,p):
    from .trusses import pitch
    f,b=a;H,W=f.shape
    links=np.isin(f,[4,51,55,60,79,1,7,61,64,74])
    built=np.isin(f,[9,2,4])|((b>0)&(f==0))
    keep=distance_transform_cdt(~links,metric='taxicab')<=1 if links.any() else np.zeros_like(links)
    architecture=info.get('architecture',{})
    for group in architecture.get('trusses',[]):
        for x,y,z,_,slot in group['members']:keep[y-1:z+1,x:x+pitch(slot)]=True
    # A planned facade includes its windows and open ends. Sections record
    # the panel directly. Drawn routes record the two landings that bound it.
    panels=[front['rect'] for front in architecture.get('fronts',())]
    for decks in p.get('fittedDecks',()):
        panels.extend((max(l,u),min(r,v),y,z)
                      for (l,r,y),(u,v,z) in zip(decks,decks[1:]))
    if kind!='underground':
        # Older surface plans have no panel records. A complete ring of
        # backing also identifies a framed opening. Only mark the original
        # sky cells as known, leaving the exterior and both planes untouched.
        facade=binary_fill_holes((b!=0)&np.isin(f,[0,4]))
        for l,r,y,z in panels:
            facade[y:z-1,l:r]=True
        keep|=facade&(f==0)&(b==0)
    keep|=~np.isin(f,[0,2,9,13,12,35])
    keep[:2]=True;keep[-3:]=True
    if kind=='section':
        keep[:,:s[0]+3]=True;keep[:,t[0]-6:]=True
    else:
        keep[:,:2]=True;keep[:,-2:]=True
        if '_fixed'in p:
            preserve=np.asarray(p['_fixed'],bool)
            if preserve.shape!=f.shape:raise ValueError('Incorrect geometry constraint dimensions')
            keep|=preserve
        for x,y in (s,t):
            keep[max(y-2,0):min(y+6,H),max(x-4,0):min(x+5,W)]=True
        # Protect swept body cells and the terrain used by the movement proof,
        # regardless of the direction the user drew the path.
        travel=np.zeros_like(keep)
        for route in [*p.get('routes',()),p.get('walk')]:
            if not route:continue
            pts=route.get('points',[]) if isinstance(route,dict) else route
            for x,y in pts:
                if 0<=x<W and 0<=y<H:travel[y,x]=True
        if travel.any():keep|=distance_transform_cdt(~travel,metric='taxicab')<=1
        if kind=='underground':
            built|=(f==0)
        elif not built.any():
            built=travel
    if not built.any():return np.zeros_like(keep)
    width=np.random.default_rng([seed&0xffffffff,143]).integers(3,7)
    return (distance_transform_cdt(~built,metric='taxicab')<=width)&~keep

def _inputs(a,m,theme,kind):
    H,W=m.shape
    h=(H+3)//4*4;w=(W+3)//4*4
    y,x=np.mgrid[:h,:w]
    f,b=a
    roles=common.LUT[f,b]
    cast=np.zeros((h,w),np.uint8);cast[:H,:W]=roles
    hole=np.zeros_like(cast,bool);hole[:H,:W]=m
    scene=cast,(x<W)&(y<H),hole,np.abs((x+.5)/W-.5),(y+.5)/H-.5,common.TH.index(theme)
    allowed=np.ones((1,h,w,8),bool)
    field=allowed[0,:H,:W];field[m,6:]=False
    air=(f==0)|(f==4)
    interior=(b!=0)&air
    ledge=(~air)&np.roll(interior,-1,axis=0)
    ledge[-1]=False
    field[ledge&m,:3]=False
    field[interior&m,3:]=False
    # Keep a lined passage open and backed throughout sampling. Its material
    # may change (roles 1 and 2), but sky (0) would puncture the panel.
    # In caves all open space is lined before the depth pass adds windows.
    lined=m if kind=='underground' else interior&m
    field[lined,0]=False
    return scene,allowed,roles

def _evaluate(a,m,theme,kind,key,mode):
    from .themes import base as base_theme
    if _current.get()=='cuda':
        from .structural import accelerated as impl
    else:
        from .structural import cpu as impl
    scene,allowed,roles=_inputs(a,m,theme,kind)
    z,_,spans=impl.render(impl.get_net(),[scene],[scene[0]],[scene[0]],key,mode,allowed=allowed)
    H,W=m.shape
    token=z[0,:H,:W]
    assert not np.any(np.isin(token[m],[6,7]))
    if kind=='section':
        candidate=common.decode(token,a,~m,base_theme(theme))
    else:
        # A change between two structural roles is required before assigning
        # new materials. Preserve old palette, openings and both existing layers.
        changed=m&(roles!=token)
        candidate=common.decode(token,a,~changed,base_theme(theme))
        if kind=='underground':
            void=(candidate[0]==0)&changed
            candidate[1,void]=20
    desc=dict(method=mode,nSpans=len(spans[0]),mask=int(m.sum()),
              foreground=int((a[0]!=candidate[0]).sum()),back=int((a[1]!=candidate[1]).sum()),
              geometry=int((np.isin(roles,[3,4,5,7])!=np.isin(token,[3,4,5,7])).sum()))
    assert np.array_equal(candidate[:,~m],a[:,~m])
    return candidate,desc

def _predict(a,m,theme,kind,key,mode):
    # Cache only a pure model prediction. Every use still verifies its own
    # mission, landings, paths and roster. The two arrays never escape by reference.
    signature=hashlib.sha256(a.tobytes()+m.tobytes()).digest()
    ident=(_current.get(),theme,kind,a.shape,signature,key,mode)
    with _lock:
        hit=_cache.get(ident)
        if hit is None:
            hit=_evaluate(a,m,theme,kind,key,mode)
            _cache[ident]=hit
            if len(_cache)>24:_cache.popitem(last=False)
        else:_cache.move_to_end(ident)
        return hit[0].copy(),hit[1].copy()

def _connected_edits(before,after):
    """Treat every proposed contiguous cut as one action.

    It must start from an existing space and leave its host connected.
    The complement gives the same test for adding a contiguous structure.
    An existing island or a deliberately small ledge needs no connection
    to the ground. Component identity, not size, decides each operation.
    """
    groups,n=label(before&~after)
    use=np.zeros(n+1,bool)
    use[np.unique(groups[binary_dilation(~before)])]=True
    use[0]=False
    parts,count=label(before&~use[groups])
    lo=np.full(n+1,count+1,int)
    hi=np.zeros(n+1,int)
    for p,q in ((groups[:-1],parts[1:]),(groups[1:],parts[:-1]),
                (groups[:,:-1],parts[:,1:]),(groups[:,1:],parts[:,:-1])):
        edge=(p!=0)&(q!=0)
        np.minimum.at(lo,p[edge],q[edge])
        np.maximum.at(hi,p[edge],q[edge])
    use&=lo==hi
    return use[groups],int(use.sum()),n

def select_regions(a,proposal,meta,*,underground=False):
    from pathfinder import AIR,collision_rows
    rock=~np.isin(collision_rows(a),list(AIR))
    wanted=~np.isin(collision_rows(proposal),list(AIR))
    cut,used,total=_connected_edits(rock,wanted)
    selected=cut
    if not underground:
        rest=rock&~cut
        fill,_,_=_connected_edits(~rest,~(wanted|rest))
        selected=cut|fill
    grid=np.where((rock==wanted)|selected,proposal,a)
    info=dict(meta,openings=used,proposedOpenings=total,proposedGeometry=int((rock!=wanted).sum()),
              foreground=int((grid[0]!=a[0]).sum()),back=int((grid[1]!=a[1]).sum()),
              geometry=int(selected.sum()))
    return grid,info

def propose(a,p,seed,theme,kind,*,attempt=0):
    if not enabled():return a,None
    key=(seed+1000003*attempt)&0xffffffff
    m=_mask(a,p['start'],p['goal'],{},key,kind,p)
    if not m.any():return a,dict(state='original',reason='no editable region')
    value,desc=_predict(a,m,theme,kind,key,'coupled')
    if kind!='underground':
        value,desc=select_regions(a,value,desc)
    if not (desc['foreground'] or desc['back']):
        return a,dict(state='original',reason='same roles')
    return value,dict(state='neural',backend=_current.get(),**desc)

def mountain(a,s,t,theme,seed,attempt,info):
    from motion import Walk
    from .ridgeline import routes
    seed=(seed+1000003*attempt)&0xffffffff
    m=_mask(a,s,t,info,seed,'section',{})
    if not m.any():return a,dict(state='no space')
    arch=info.get('architecture',{});span=arch.get('span')
    rows=[]
    for i,mode in enumerate(('coupled','detail','paired')):
        key=(seed+173163*i)&0xffffffff
        candidate,desc=_predict(a,m,theme,'section',key,mode)
        rows.append(desc)
        walk=Walk(candidate,grounded=True)
        if not walk.solve(s,t):
            desc['rejected']='ends';continue
        if span:
            if not all(routes(walk,s,t,span).values()):
                desc['rejected']='span';continue
            live=walk.search(s)[0]
            if any(not any((x,y) in live for x in range(l,r))
                   for wing in arch['wings'] for l,r,y in wing['landings'][1:-1]):
                desc['rejected']='entrance';continue
        return candidate,dict(state='neural',proposals=rows,backend=_current.get())
    return a,dict(state='original',proposals=rows)
