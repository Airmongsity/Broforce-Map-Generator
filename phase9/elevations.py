"""Fit measured, adjacent pairs of storeys to the same stroke as the pathfinder.

Slabs are half-open horizontal intervals with *feet* heights. A jointly
sampled triple fixes the shared landing, setbacks, floor spacing, wall
openings and ladder positions. No world tiles or absolute locations are
stored in the measurements.
"""
import numpy as np
from functools import lru_cache
from brogen.frames import library
from brogen.relief import floors
from brogen.placement import model
from brogen import bays

@lru_cache(None)
def samples(theme,up):
    w,l,r,h,i,si,v,m,n,k,j,sj,rev,under,wt=library(theme,up)
    # Discard incompatible fragments and room measurements that require
    # space outside this kind of side-scrolling district.
    good=(w>=5)&(w<=20)&(v>=5)&(v<=20)&(v+n-m>=5)&(v+n-m<=20)
    return np.stack([w,l,r,h,i,m,n,k,j,rev,under,wt],axis=1)[good]

def design(f,b,ground,clear,horizontal,core,shafts,protected,points,profile,theme,seed):
    from openair import spans
    rng=np.random.default_rng([seed & 0xffffffff,52751])
    H,W=f.shape
    transitions=floors(theme)
    walls=model('sections')[theme+'_panels']
    _,style=bays.select(theme,'auto',seed & 0xffffffff)
    landings=np.zeros_like(clear)
    for x,y in points:
        landings[y-1:y+1,x]=True
    built=np.zeros_like(clear)
    # A route is free to cross a room. A vertical stroke cuts a shaft in
    # its floor; a horizontal one must not lose headroom to a new project.
    sweep=clear&~core
    sites=[]
    for z in np.flatnonzero(horizontal.any(1)):
        for l,r in spans(horizontal[z]):
            if r-l<3:continue
            span=(l,r,int(z))
            free=~ground[z-1,l:r]
            priority=free.sum()+min(8,r-l)+rng.uniform(0,6)
            sites.append((priority,span))
    chosen=[]
    # A landing spanning two neighbouring blocks may hold two building
    # fronts. Let the primary fits compete first, then consider uncovered
    # ends over air. Their available width comes from the fits themselves.
    sites.sort(reverse=True)
    sites.extend([(-1,q) for _,q in sites if q[1]-q[0]>=17])
    for priority,(lo,hi,y) in sites:
        if priority<0:
            free=~built[y-1,lo:hi]&~ground[y-1,lo:hi]
            wings=spans(free)
            if not wings:continue
            a,c=max(wings,key=lambda q:q[1]-q[0])
            if c-a<9:continue
            lo,hi=lo+a,lo+c
        if built[y-1,lo:hi].mean()>.44:continue
        district=min(3,(lo+hi)*2//W)
        height=float(profile[22+district])
        basement=float(profile[26+district])
        # A return overhead and an underpass can be two floors in the
        # same building. Prefer a triple touching both instead of hanging
        # a new single-storey cap from each stroke.
        candidates=[]
        for up in (False,True):
            bank=samples(theme,up)
            if not len(bank):continue
            w,l,r,h,i,m,n,k,j,rev,under,wt=bank.T
            overlap=ground[y-1,lo:hi].mean()
            target=np.clip(hi-lo,7,15)
            weights=wt*np.exp(-.30*abs(w-target)-1.4*abs(under-overlap*(not up)))
            count=min(24,len(bank))
            for idx in rng.choice(len(bank),count,p=weights/weights.sum()):
                w,l,r,h,i,m,n,k,j,rev=map(int,bank[idx,:10])
                a=int(rng.integers(min(lo,hi-w),max(lo,hi-w)+1))
                c=a+w
                s=1 if up else -1
                decks=[(a,c,y),(a+l,c+r,y+s*h),(a+l+m,c+r+n,y+s*(h+k))]
                if min(x for x,_,_ in decks)<1 or max(x for _,x,_ in decks)>W-1:continue
                if min(z for _,_,z in decks)<4 or max(z for _,_,z in decks)>H-4:continue
                if not up:decks.reverse()
                tiers=[i,j] if up else [j,i]
                ok=True
                shared=0
                for a,c,z in decks:
                    if c-a<5 or c-a>21:ok=False;break
                    if sweep[z-1,a:c].sum()>1 or protected[z-1,a:c].any():ok=False;break
                    head=np.s_[z:z+2,a:c]
                    if built[z-1,a:c].any() or core[head].any() or (f[head]==2).any():ok=False;break
                    if z!=y:shared+=int(horizontal[z,a:c].sum())
                if not ok:continue
                submerged=0
                for (a,c,z),(u,v,t) in zip(decks,decks[1:]):
                    l,r=max(a,u),min(c,v)
                    area=np.s_[z:t-1,l:r]
                    if r-l<4 or built[area].any() or core[area].any() or (f[area]==2).any():ok=False;break
                    submerged+=float(ground[area].mean())
                if not ok:continue
                a,c,z=decks[0]
                support=(f[z-3:z,a:c]>0).any(0).mean()
                masonry=1.-submerged/2
                # Weight by shared landings and the amount of bearing. The
                # sampled district influences placement without requiring a
                # minimum number of structures, floors or enemies.
                score=(min(2,shared*.27)+2.5*support+.35*min(height,4)*masonry
                       +.38*min(basement,4)*submerged-.65*submerged
                       +rng.gumbel()*.42)
                candidates.append((score,decks,tiers,rev))
        if not candidates:continue
        score,decks,tiers,rev=max(candidates,key=lambda p:p[0])
        if score<1.55:continue
        chosen.append([list(q) for q in decks])
        for a,c,z in decks:
            # An open shaft is never capped, including the floor at its
            # upper end. Preserve the approach from either direction.
            f[z:z+2,a:c]=0
            f[z-1,a:c][~sweep[z-1,a:c]]=2
            built[z-1,a:c]=True
        for (a,c,z),(u,v,t),idx in zip(decks,decks[1:],tiers):
            l,r=max(a,u),min(c,v)
            _,(_,_,_,_,lad,edges),_=transitions[idx]
            cover,centre=map(float,walls[idx])
            if rev:
                edges=edges[::-1];lad=[1-q for q in lad];centre=1-centre
            area=np.s_[z:t-1,l:r]
            f[area]=0
            built[area]=True
            inside=ground[area].mean()>.45
            panel=b[area]
            if inside:panel[:]=20
            else:
                # A shared facade style is reused, not the same cut-out.
                # Narrow spans use the directly observed panel instead.
                panel[:]=0
                width=r-l
                if width>=7 and t-z>=4:
                    fit=bays.measure(style,width,True,rng)
                    form,_,_=bays.divide(fit,width,t-z-1,None,False,support=(cover,centre))
                    panel[bays.mask(dict(rect=(l,r,z,t),form=form))]=20
                else:
                    n=max(2,round(width*cover))
                    x=max(0,min(width-n,round(centre*width-.5*n)))
                    panel[:,x:x+n]=20
            for x,edge in zip((l,r-1),edges):
                if edge and not (clear[z:t-1,x]|protected[z:t-1,x]).any():f[z:t-1,x]=2
            if lad or inside:
                x=l+round((r-l-1)*(float(rng.choice(lad)) if lad else rng.random()))
                places=[u for u in range(l+1,r-1) if not protected[z:t,u].any()
                        and not landings[z:t,u].any()
                        and not shafts[z-1:t+1,u-1:u+2].any()
                        and not f[z:t-1,u].any() and f[z-1,u] and f[t-1,u]
                        and not f[t:t+2,u].any() and not (f[z:t,u-1:u+2]==4).any()]
                if places:
                    x=min(places,key=lambda i:abs(x-i))
                    f[z:t,x]=4
                    b[z:t,x]=20
    return chosen,built
