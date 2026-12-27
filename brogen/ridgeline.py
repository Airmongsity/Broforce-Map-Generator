"""Fit neighbouring storeys around a shared level, before excavation.

The model stores local relations measured from held-in maps. No absolute
coordinates, copied tiles, special cases by seed, level or author.
"""
from functools import lru_cache
from collections import Counter
import json
import numpy as np
from .placement import P
from . import bays

@lru_cache(None)
def library(theme):
    name='ridgeline-biomes.json' if theme in bays.BIOMES else 'ridgeline-support.json'
    groups=json.loads((P/'models'/name).read_text('utf8'))[theme]
    freq=Counter(row['author'] for row in groups)
    return [(row['author'],q,1/(np.sqrt(freq[row['author']])*len(row['links'])))
            for row in groups for q in row['links']]

from .canvas import size

def fit_pair(theme,seed,variant,decks,tops,bounds,gaps):
    rng=np.random.default_rng([seed,1793,variant])
    offers=[]
    for i,(one,two) in enumerate(zip(decks,decks[1:])):
        (a,b,h),_,A=one
        (c,d,k),_,B=two
        # An existing ravine has its own support and open bottom.
        if any(b<=u<v<=c for u,v,_ in gaps):continue
        if c-b>30 or c-b<2:continue
        paired=[(y,r,L) for l,r,y in A for L,R,Y in B if y==Y and L-r>=3]
        floor=max(h,k)
        hill=int(max(tops[b-2:c+2]))
        if hill>floor+15:continue
        # Avoid imposing an arcade on every open slope. A large completely
        # empty site may instead be used for a single hall by the other model.
        if not (A or B) and hill<=floor+2:continue
        anchor=min(paired,default=None)
        prior=(1.5+bool(A)+bool(B))*(12 if paired else 1)
        target=anchor[2]-anchor[1] if anchor else c-b
        if anchor:prior*=1+.1*min(len(A),len(B))
        for author,q,weight in library(theme):
            p,q2=q['ends']
            if p['soil'] and q2['soil']:continue
            if q['w']>27:continue
            # Fit width and vertical budget while retaining both banks of
            # the same sample. Mirror the entire relation together.
            span=round(.62*q['w']+.38*target)
            span=max(3,c-b-10,min(span,c-b+4))
            mid=(anchor[1]+anchor[2])/2 if anchor else (b+c)/2
            l=round(mid-span/2);r=l+span
            if l<a+6 or r>d-6 or l>b+6 or r<c-6:continue
            if l<bounds[i]+6 or r>bounds[i+2]-6:continue
            requested=q['under'] or max(p['down'][0],q2['down'][0]) or 5
            if anchor:requested=anchor[0]-floor
            z=max(floor+4,int(np.max(tops[l-2:r+2]))+3+q['double'],floor+requested)
            if z>min(size()[1]-11,size()[1]-7-q['over']) or z-min(h,k)>22:continue
            loss=abs(q['w']-target)*.14+abs((z-floor)-requested)*.24
            # The high plateau can act as one of the exits.
            contact=any(end['soil'] for end in q['ends'])
            if contact!=(hill>=floor+3):loss+=.74
            if (A and B) and q['over']:loss-=.5
            offers.append((weight*prior*np.exp(-loss),author,q,i,l,r,z,anchor))
    if not offers:return
    _,author,q,i,l,r,z,anchor=offers[bays.weighted(rng,np.array([x[0]for x in offers]))]
    ends=list(q['ends'])
    banks=[max(tops[a:b])-h for (a,b,h),_,_ in decks[i:i+2]]
    flip=(bool(rng.integers(2)) if banks[0]==banks[1] else
          (banks[0]-banks[1])*(ends[0]['soil']-ends[1]['soil'])<0)
    if flip:
        ends.reverse()
        q=dict(q,relief=q['relief'][::-1])
    return author,q,ends,i,l,r,z,anchor,rng

def stack_levels(start,z,delta,spacing):
    # Split the *rise*, not the floor count. Retain the sampled last
    # interval whenever there is vertical room left for another floor.
    total=z-start
    last=delta or spacing
    n=max(0,round((total-last)/spacing))
    n=min(n,total//3-1)
    if not n:return [z]
    rest=max(3*n,min(total-3,total-last))
    return [start+round(j*rest/n) for j in range(1,n+1)]+[z]

def plate(edge,side,width,left,right,z):
    if side<0:return (max(left,edge-width),edge,z)
    return (edge,min(right,edge+width),z)

def overlap(a,b):
    return min(a[1],b[1])-max(a[0],b[0])

def neighbour(prev,ideal,left,right):
    # Integer projection onto a landing that shares usable space with
    # its predecessor. The outer face is free to recede or cantilever.
    u,v,h=ideal
    w=max(6,min(21,v-u,right-left))
    lo=max(left,prev[0]+5-w);hi=min(right-w,prev[1]-5)
    if lo>hi:return
    x=max(lo,min(hi,u))
    return x,x+w,h

def wing(street,side,edge,z,end,ceiling,limits,old,rng):
    l,r,y=street
    left,right=limits
    up,inset,crown,_=end['up']
    down,offset,base,_=end['down']
    # The roof and the ground are connected by a chain of actual slab
    # intersections. Redistribute height instead of pushing up the bridge.
    spacing=int(np.clip(np.median(np.diff([y]+[x[2]for x in old])) if old else (down or up or 5),3,7))
    levels=stack_levels(y,z,down,spacing)
    w=max(6,round(.66*end['width']+.34*(r-l)))
    port=plate(edge,side,w,left,right,z)
    if port[1]-port[0]<6:return
    chain=[street]
    for j,k in enumerate(levels[:-1],1):
        alpha=(k-y)/(z-y)
        u=round(l+(port[0]-l)*alpha);v=round(r+(port[1]-r)*alpha)
        if j==len(levels)-1 and base:
            ref=plate(edge+side*offset,side,max(6,base),left,right,k)
            u=round((u+ref[0])/2);v=round((v+ref[1])/2)
        elif j<=len(old):
            u=round((u+old[j-1][0])/2);v=round((v+old[j-1][1])/2)
        q=neighbour(chain[-1],(u,v,k),left,right)
        if not q:return
        chain.append(q)
    prev=chain[-1]
    if side<0:port=(max(left,min(port[0],prev[1]-5)),edge,z)
    else:port=(edge,min(right,max(port[1],prev[0]+5)),z)
    if overlap(prev,port)<5:return
    chain.append(port)
    if ceiling or up:
        k=z+(ceiling or up)
        if k<=size()[1]-7:
            setback=0 if ceiling else inset
            top=plate(edge+side*setback,side,max(6,round(.68*(crown or w)+.32*w)),left,right,k)
            if ceiling:
                top=(min(top[0],edge-6),edge,k) if side==-1 else (edge,max(edge+6,top[1]),k)
            top=neighbour(port,top,left,right)
            if top:chain.append(top)
    return chain

def fit(seed,theme,tops,decks,joins,records,bounds,gaps,variant):
    trial=fit_pair(theme,seed,variant,decks,tops,bounds,gaps)
    if trial is None:return
    author,q,ends,i,l,r,z,anchor,rng=trial
    bank=author if author in bays.corpus()[theme] else 'auto'
    artist,data=bays.select(theme,bank,seed)
    ceiling=q['over']
    result=dict(author=author,windowAuthor=artist,site=i,span=[l,r,z-1],fronts=[],
                over=ceiling,lining=q['lining'],double=q['double'],sourceWidth=q['w'],
                initial=anchor,wings=[],variant=variant)
    wings=[]
    for side,edge,p,district in [(-1,l,ends[0],i),(1,r,ends[1],i+1)]:
        st,low,high=decks[district]
        lim=(max(7,bounds[i]+1),l) if side<0 else (r,min(len(tops)-7,bounds[i+2]-1))
        chain=wing(st,side,edge,z,p,ceiling,lim,high,rng)
        if not chain:return
        wings.append((district,side,edge,p,chain))
    # Resolve the cross-section below the shared floor as well. Preserve
    # existing hills and underground headroom. Exposed depressions may
    # continue down to a landing, but never consume a planned tunnel.
    _,b,h=decks[i][0];c,_,k=decks[i+1][0]
    if q['relief'] and c-b>=5 and max(tops[b:c])<=max(h,k)+2:
        vals=np.asarray(q['relief'],float).clip(-5,12)
        floor=min(h,k)
        depth=max([3]+[row[2]+4 for st,low,high in decks[i:i+2]for row in low if row[1]>=b-3 and row[0]<=c+3])
        if depth<floor and max(vals)>=2:
            bands=min(3,(c-b)//3)
            for part in np.array_split(np.arange(b,c),bands):
                t=(part.mean()-b+.5)/(c-b)
                cut=round(np.interp(t,[.16,.5,.84],vals))
                tops[part]=max(depth,min(z-4,round(h+(k-h)*t)-cut))
    result['valley']=[int(x)for x in tops[b:c]]
    for district,side,edge,p,chain in wings:
        street,low,high=decks[district]
        offset=sum(len(b)+len(c) for a,b,c in decks[:district])+len(low)
        js=[];rs=[]
        # A soil bearing projects a bank from the previous terrace. Its
        # surface is an upper approach, the lower street cuts through it.
        u,v,h=chain[1];x,X,y=street
        room=None
        if p['soil'] or np.max(tops[x:X])>y+2:
            size=max(3,min(v-u-3,p['width']))
            start=max(8,u-2) if side<0 else v-size
            stop=u+size if side<0 else min(len(tops)-8,v+2)
            for a,b,_ in gaps:
                if b<=u:start=max(b,start)
                if a>=v:stop=min(stop,a)
            if stop>start:
                tops[start:stop]=np.maximum(tops[start:stop],h)
                room=[start,stop,h]
        result['wings'].append(dict(landings=chain,soil=room))
        # Windows follow the exposed part of a wall. Never cut a window
        # through continuous earth. The stairs share its measured piers.
        for j,(prev,top) in enumerate(zip(chain,chain[1:])):
            m,n=max(prev[0],top[0]),min(prev[1],top[1])
            base=prev[2];height=top[2]-base-1
            sample=bays.measure(data,n-m,j+2<len(chain),rng)
            approach=p['drop'] if top[2]==z else p['rise'] if base==z else None
            backed=p['up'][3] if base==z else p['down'][3] if top[2]==z else sample[8]
            at=None
            if approach is not None and approach>=0:
                at=np.clip(edge+(side<0)*-1+side*approach-m,1,n-m-2)/(n-m-1)
            elif sample[9]>=0:at=sample[9]
            elif height>=5 or j+2<len(chain) or (variant and top[2]==z):
                at=.22 if side<0 else .78
            # A pair of adjacent mouths on the same bearing can remove
            # the only landing. Plan on the wall, never in a clear span.
            use=(n-m>=6 and not np.any(tops[m:n]>base) and
                 (top[2]==z or (base==z and backed<.91) or (height>=4 and backed<.7)))
            if use:
                support=p['below'] if top[2]==z else p['above'] if base==z else None
                if support and side<0:support=[support[0],1-support[1]]
                form,pos,loss=bays.divide(sample,n-m,height,at,False,support=support)
                # Inset edges follow a pier. At an unframed end the
                # opening runs to daylight throughout its clear height.
                endx=form['offset']+form['count']*form['width']+(form['count']-1)*form['post']
                form['edges']=[[a if form['offset'] else 0,b if endx<n-m else 0] for a,b in form['edges']]
                result['fronts'].append(dict(rect=(m,n,base,top[2]),form=form,
                                          support=support,stair=m+pos if pos else None))
                at=pos/(n-m-1) if pos else None
            stairs=[float(at)] if at is not None else []
            js.append((prev,top,stairs,[0,0],True,(float(backed),.5)))
            rs.append(dict(lo=prev,hi=top,source=None,group=district))
            if j+2<len(chain):rs[-1]['interior']=(district,j)
        joins[offset:offset+len(high)]=js
        records[offset:offset+len(high)]=rs
        high[:]=chain[1:]
    return result

def routes(w,s,t,span):
    """A full crossing at deck height, or strictly beneath the entire span."""
    l,r,y=span
    if not np.isin(w.a[0,y,l:r],[1,7,61,64,74]).all():
        return dict(upper=None,lower=None)
    up=w.solve(s,t,ban=lambda _,trail:any(l<=x<r and k!=y+1 for x,k in trail))
    down=w.solve(s,t,ban=lambda _,trail:any(l<=x<r and k>=y for x,k in trail))
    return dict(upper=up,lower=down)

def choose(seed,theme,draft):
    from motion import Walk
    for variant in range(4):
        trial=draft(seed,theme,architecture='ridge',variant=variant)
        if trial is None:continue
        a,s,t,d=trial
        info=d['architecture']
        span=info['span']
        w=Walk(a,grounded=True)
        paths=routes(w,s,t,span)
        if not all(paths.values()):continue
        live=w.search(s)[0]
        if any(not any((x,y) in live for x in range(l,r))
               for side in info['wings'] for l,r,y in side['landings'][1:-1]):continue
        d['crossing']=dict(span=span,old=None,upper=paths['upper']['cost'],lower=paths['lower']['cost'])
        return trial
