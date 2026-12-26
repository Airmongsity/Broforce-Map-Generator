"""Build one walkable volume for a section before committing terrain tiles.
All intervals are [l,r). Elevations denote feet, not the supporting slab.
"""
import itertools
import numpy as np
from scipy.ndimage import binary_opening, minimum_filter1d, maximum_filter1d
import openair

def spaces(seed,a,tops,decks,joins,gaps,focus,spawn,theme,*,platforms=(),fronts=None,relation=None):
    f,bg=a
    rng=np.random.default_rng([seed,72001])
    def pick(v):return v[int(rng.integers(len(v)))]
    def blank():return np.zeros_like(f,bool)
    yy,xx=np.indices(f.shape)
    feet,clear,void,slabs=blank(),blank(),blank(),blank()
    buried_feet=blank()
    legs=[];ladders=[];facades=[];links=[]
    # The minimum traversable strip and the potential excavation are
    # independent. Wide galleries may intersect behind two narrow landings.
    def lane(l,r,y,buried,slab=True):
        if r<=l:return
        feet[y,l:r]=True
        clear[y:y+2,l:r]=True
        void[y:y+3,l:r]=True
        if slab:slabs[y-1,l:r]=True
        if buried:
            legs.append(((l,y),(r-1,y)))
            buried_feet[y,l:r]=True
    def climb(x,y,z):
        feet[y:z+1,x]=True
        clear[y:z+2,x]=True
        void[y:z+1,x-1:x+2]=True
        ladders.append((x,y,z))
    for st,low,high in decks:
        if not low and not high:continue
        lane(*st,False)
        for d in high:lane(*d,False)
        for d in low:lane(*d,True)
    fronts=fronts or {}
    for m,n,y,z in fronts:
        clear[y:z-1,m:n]=True
        void[y:z-1,m:n]=True
    if relation:
        l,r,y=relation['span']
        lane(l,r,y+1,False)
        if relation['double']:slabs[y-1,l:r]=True
        if relation['over']:
            z=y+relation['over']
            lane(l,r,z+1,False)
            clear[y+1:z,l:r]=True
            void[y+1:z,l:r]=True
    for (l,r,y),(u,v,z),stairs,walls,above,panel in joins:
        m,n=max(l,u),min(r,v)
        at=None
        if stairs or not above or np.any(tops[m:n]>z):
            # Preserve measured off-centre positions, but avoid two
            # adjacent mouths eating both sides of a landing.
            desired=m+round(pick(stairs)*(n-m-1)) if stairs else int(rng.integers(m+1,n-1))
            prev=[x for x,b,t in ladders if t==y or b==z]
            def cost(x):
                return abs(desired-x)+sum(5 for p in prev if abs(x-p)==1)
            at=desired if (m,n,y,z) in fronts else min(range(m+1,n-1),key=cost)
            climb(at,y,z)
        if above:facades.append((m,n,y,z,walls,at,panel))
    # Test the swept passage only. An off-path slab inside the bounding
    # rectangle is often the roof of the lower branch, not a blocker.
    from brogen.placement import model
    tunnels=model('sections')[theme+'_passages']
    def feasible(r,u,y,z,moves):
        start=r
        for x,dest in moves:
            lo,hi=sorted((y,dest))
            if not (np.all(tops[start:x]>=y+3) and tops[x]>=hi+2):return False
            if slabs[y-1:y+2,start:x].any() or clear[y-1,start:x].any():return False
            if slabs[lo-1:hi+2,x].any() or clear[lo-1,x]:return False
            y=dest
            start=x+1
        return y==z and np.all(tops[start:u]>=y+3) and not (
            slabs[y-1:y+2,start:u].any() or clear[y-1,start:u].any())
    def turning_points(r,u,y,z):
        width=u-r
        if width>=8:
            w=tunnels[:,3]/(1+((tunnels[:,0]-width)/width)**2)**2
            _,offset,rate,_=tunnels[rng.choice(len(w),p=w/w.sum())]
            h=int(np.clip(min(y,z)+round(float(offset)),3,f.shape[0]-10))
            if h not in (y,z):
                # Place the middle landing using the observed change rate.
                size=int(np.clip(round(1/max(float(rate),1/width)),3,width-3))
                for x in rng.permutation(np.arange(r+1,u-size-1)).tolist():
                    turns=[(x,h),(x+size,z)]
                    if feasible(r,u,y,z,turns):return turns
        choices=[[(x,z)] for x in range(r,u) if feasible(r,u,y,z,[(x,z)])]
        return pick(choices) if choices else None
    for j,((_,left,_),(_,right,_)) in enumerate(itertools.pairwise(decks)):
        if j!=focus and rng.random()<.68:continue
        pairs=[]
        for (_,r,y),(u,_,z) in itertools.product(left,right):
            if u<=r or any(l<u and r<h for l,h,_ in gaps):continue
            turns=turning_points(r,u,y,z)
            if turns:pairs.append((abs(y-z)+rng.uniform(0,5)+.08*(u-r),r,u,y,z,turns))
        if not pairs:continue
        _,r,u,y,z,turns=min(pairs)
        start,current=r,y
        for mid,dest in turns:
            lane(start,mid,current,True)
            lo,hi=sorted((current,dest))
            lane(mid,mid+1,lo,False)
            clear[lo:hi+2,mid]=True
            if hi-lo>=3:
                climb(mid,lo,hi)
                legs.append(((mid,lo),(mid,hi)))
            start,current=mid+1,dest
        lane(start,u,z,True)
        links.append((r,u,y,z))
    rock=yy<tops
    # Depth-dependent banks, as in the early ridge generator. Keep two
    # bridge bearings and leave the channel open even at its narrow end.
    banks=blank()
    ravine=blank()
    for u,v,h in gaps:
        floor=int(min(tops[u:v]))
        depth=np.clip((h-yy)/max(1,h-floor),0,1)
        taper=rng.uniform(-.27,.18) if not floor else rng.uniform(.12,.32)
        bend=rng.uniform(-.28,.28)
        center=(u+v-1)/2+(v-u)*bend*np.sin(depth*np.pi)
        half=np.maximum(1.8,(v-u)*(.5-depth*taper))
        bottom=floor+(rng.uniform(-.4,.4)*(xx-center) if floor else 0)
        zone=(u-5<=xx)&(xx<v+5)&(yy<h-1)
        hole=(np.abs(xx-center)<half)&(yy>=bottom)
        ravine|=zone&hole
        rock[zone&hole]=False
        rock[zone&(xx>=u)&(xx<v)&~hole]=True
        banks[h-3:h-1,[u-1,v]]=True
    # Let a passage carry a shoulder across both landings. Preserve a
    # roof above the shared passage, not a separate box for each room.
    inherited=rock.copy()
    crown=maximum_filter1d(np.where(buried_feet,yy+5,0).max(0),5)
    rock|=(yy<crown)&(yy<tops+3)&(tops>0)
    raw=rock.copy()
    rock,cut=openair.relief(rock,void,clear,feet,legs,seed,'ridge')
    # Keep authored surface landings and the bridge sill. Underground
    # expansions can join adjacent rooms but may not eat a required floor.
    for (l,r,y),low,high in decks:
        if low or high:
            rock[y-2:y+3,l:r]=raw[y-2:y+3,l:r]
    for l,r,h in gaps:
        rock[h-3:h+3,l:r]=False
    rock[:,:7]=yy[:,:7]<spawn
    rock[:,-7:]=yy[:,-7:]<decks[-1][0][2]
    # The old hand-drawn sampler assumes isolated paths. Here two thin
    # floors can be only three blocks apart. Limit expansion to the
    # shared envelope, with room for a rock sill above and a bed below.
    floor=minimum_filter1d(np.where(feet,yy,len(f)).min(0),5)
    ceiling=np.maximum.accumulate(feet,axis=0)
    roof=raw&(yy>=tops-2)&(yy<tops)&ceiling
    if platforms:
        from brogen.buried import separate
        separate(platforms,floor,slabs,cut,ladders,links)
    under=np.maximum.accumulate(buried_feet,axis=0)
    cut=(cut&(yy>=floor)&~roof)|clear
    rock|=raw&((yy<floor)|(under&(yy<tops)))
    rock|=roof
    soil=binary_opening(rock&~cut,structure=np.ones((2,2)))
    soil|=(banks&~clear)
    soil|=roof&~cut
    soil[clear]=False
    soil[slabs]=False
    bed=binary_opening(soil,structure=np.ones((2,2)))
    soil|=slabs&raw&np.roll(bed,1,axis=0)
    f[soil]=13
    # A slab buried in continuous rock becomes natural floor. Projecting
    # floors remain structural, including those spanning a shared atrium.
    for y in np.flatnonzero(slabs.any(1)):
        for l,r in openair.spans(slabs[y]):
            f[y,l:r][~soil[y,l:r]]=pick([2,9,9])
    for l,r,h in gaps:f[h-1,l:r]=pick([1,7])
    if relation:
        l,r,y=relation['span']
        f[y-relation['double']:y+1,l:r]=pick([1,7])
        if relation['over'] and relation['lining']>.5:
            bg[y+1:y+relation['over'],l:r]=20
    # Back every buried crossing up to the first exposed ledge, even if
    # the street is a stone slab and there is no earth directly overhead.
    cover=np.maximum.accumulate(((soil|slabs)&raw)[::-1],axis=0)[::-1]
    bg[(openair.shadow(soil,rock)|(cover&inherited))&(f==0)]=20
    for l,r,y,z,walls,at,(share,centre) in facades:
        if (l,r,y,z) in fronts:
            bg[y:z-1,l:r]=20*fronts[l,r,y,z]
            continue
        width=round((r-l)*share)
        x0=int(np.clip(round(l+(r-l)*centre-width/2),l,r-width))
        # Leave a measured balcony open to daylight. Don't paint over a
        # continuous rock backing or let windows erase an indoor corridor.
        if width:bg[y:z-1,x0:x0+width]=20
        for side,x in enumerate((l,r-1)):
            if walls[side] and y not in (d[0][2] for d in decks):
                f[y:z-1,x]=2
    for x,y,z in ladders:
        f[y:z,x]=4
        edge=(bg[y:z-1,x-1]==20)|(bg[y:z-1,x+1]==20)
        bg[y:z-1,x][edge]=20
    # Avoid extending backdrop down an exterior cliff just because the
    # same x coordinate also meets earth at the very bottom of the map.
    exterior=ravine&~(void|slabs)
    return links,slabs,exterior
