"""Project author/biome room measurements onto a street and its upper landings.

Positions are half-open. A brief is decided before excavation, object placement
or path selection. No target tiles, example coordinates or campaign ids here.
"""
from functools import lru_cache
import json
import numpy as np
from .placement import P
BIOMES=('Jungle','Forest','BurningJungle')

@lru_cache(None)
def corpus():
    groups=json.loads((P/'models'/'bays.json').read_text('utf8'))
    extension=P/'models'/'bays-biomes.json'
    if extension.is_file():
        extra=json.loads(extension.read_text('utf8'))
        groups.update({t:extra[t] for t in BIOMES})
    return groups

def weighted(rng,mass):
    return int(rng.choice(len(mass),p=mass/mass.sum()))

def select(theme,author,seed):
    pool=corpus()[theme]
    author,_,intent=author.partition('/')
    if intent not in ('','row','taper'):raise ValueError(intent)
    if author=='auto':
        names=sorted(k for k,v in pool.items() if k and len(v)>=3 and sum(t[0] for t in v)>1.5)
        support=np.array([sum(t[0] for t in pool[k]) for k in names])
        author=names[weighted(np.random.default_rng([seed,12874]),np.sqrt(support))]
    if author not in pool:raise ValueError(f'No {theme} exterior rooms for {author}')
    data=np.array(pool[author],float)
    if intent=='row':data=data[data[:,3]>=2]
    if intent=='taper':data=data[data[:,15:25].max(1)>=1.5]
    if not len(data):raise ValueError(f'No {intent} observations for {author} in {theme}')
    return author,data

def measure(data,w,upper,rng):
    # Choose a mode before smoothing. A rhythm of slits and a single large
    # arch have little in common even when they span the same number of tiles.
    weight=data[:,0]*np.exp(-1.35*abs(np.log(data[:,1]/w)))
    weight*=np.where((data[:,25]>0)==upper,2.,1.)
    # This experiment explicitly requests a prominent, daylit interior.
    weight*=np.sqrt(data[:,2])*np.minimum(3,data[:,3])
    ref=data[weighted(rng,weight)]
    delta=abs(data-ref)
    near=np.exp(-delta[:,1]/8-delta[:,2]/2-delta[:,4]/2-delta[:,5]/3
                -delta[:,3]-delta[:,6]-.5*delta[:,15:25].sum(1))
    fit=.6*ref+.4*np.average(data,axis=0,weights=weight*near)
    fit[9]=ref[9]
    fit[25:]=ref[25:]
    return fit

def divide(style,w,h,stair,entry,*,support=None):
    # Integer fit. The landing can be a different width from all observations.
    _,width,_,count,span,pier,sill,lintel,mass,_,_,left,right=style[:13]
    target=max(1,count*w/width)
    lo,hi=int(left>=.5),int(right>=.5)
    def plans():
        for n in range(1,1+w//3):
            for gap in (range(1,1+(w-2*n-lo-hi)//(n-1)) if n>1 else [0]):
                rest=w-gap*(n-1)
                for cell in range(2,1+(rest-lo-hi)//n):
                    edge=rest-n*cell
                    full=w-n*cell
                    if support and support[0] and not full:continue
                    loss=(abs(n-target)+.63*abs(cell-span)+.21*abs(edge-(left+right)*w/width)
                          +3*abs(1-cell*n/w-mass)+(.56*abs(gap-pier) if n>1 else 0))
                    if count>=1.7 and n==1:loss+=2
                    # Fit the edge widths AND stair together. A stair inside
                    # a clear opening would split the visible span.
                    for start in range(lo,edge-hi+1):
                        shape=loss+.28*abs(start-edge*(left+.25)/(left+right+.5))
                        if support:
                            # First moment of the complement of the apertures.
                            # The two ends retain the bearing roles of one sample.
                            centre=start+(n*cell+(n-1)*gap)/2
                            moment=(w*w/2-n*cell*centre)/max(full,1)
                            shape+=.66*abs(full-support[0]*w)
                            if full:shape+=.25*abs(moment-support[1]*w)
                        if stair is None:
                            yield shape,n,cell,gap,start,None
                            continue
                        for at in range(1,w-1):
                            if entry and at>=w//3:continue
                            if start<=at<w-edge+start and (at-start)%(cell+gap)<cell:continue
                            yield shape+abs(at/(w-1)-stair),n,cell,gap,start,at
    loss,n,cell,gap,start,at=min(plans())
    bottom=min(h-2,round(sill));top=h-min(h-bottom-2,round(lintel))
    taper=style[15:25].reshape(5,2)
    sections=[]
    for y in range(bottom,top):
        a,b=[round(np.interp((y-bottom)*4/(top-bottom-1),np.arange(5),side)*cell/max(2,span)) for side in taper.T]
        a=min(cell-2,a);b=min(cell-2-a,b)
        sections.append([int(a),int(b)])
    return dict(count=n,width=cell,post=gap,base=bottom,offset=start,edges=sections),at,loss

def mask(front):
    l,r,y,z=front['rect']
    design=front['form']
    a=np.ones((z-y-1,r-l),bool)
    for k in range(design['count']):
        left=design['offset']+k*(design['width']+design['post'])
        for v,(u,w) in enumerate(design['edges'],design['base']):
            a[v,left+u:left+design['width']-w]=False
    return a

def arrange(seed,theme,author,tops,decks,joins,records,bounds,gaps,entry=False):
    from .canvas import size
    limit=size()[1]-7
    request=author
    author,data=select(theme,author,seed)
    rng=np.random.default_rng([seed,86124])
    # One landmark per experiment. Do not dig a shaft through a mountain
    # just to expose a facade. Give preference to an existing building.
    sites=[]
    for i,((l,r,y),low,high) in enumerate(decks):
        if r-l<8 or np.any(tops[l:r]>y):continue
        if high and high[-1][2]>=limit:continue
        if high and any(np.any(tops[u:v]>z) for u,v,z in high):continue
        sites.append((i,(r-l)*(2 if high else 1)))
    if not sites:return dict(author=author,reason='no exterior street',fronts=[])
    i=sites[weighted(rng,np.array([v for _,v in sites],float))][0]
    street,low,high=decks[i]
    l,r,y=street
    offset=sum(len(b)+len(c) for a,b,c in decks[:i])+len(low)
    left=max(7,bounds[i]+1);right=min(len(tops)-7,bounds[i+1]-1)
    for a,b,_ in gaps:
        if b<=l:left=max(left,b)
        if a>=r:right=min(right,a)
    old=high.copy()
    fit=measure(data,r-l,bool(old[1:]),rng)
    height=min(round(fit[2]),limit-y-1-3*max(0,len(old)-1))
    # An old overhang may be the only connection over a divide. Keep its
    # span and elevation if it meets a deck in a neighbouring district.
    locked={z for j,(_,_,stack) in enumerate(decks) if j!=i
            for u,v,z in stack for x,X,k in old if k==z and max(u-X,x-v)<=25}
    if old and old[0][2] in locked:height=old[0][2]-y-1
    z=y+height+1
    a=max(left,l-min(4,round(fit[13])));b=min(right,r+min(4,round(fit[14])))
    if old:a=min(a,old[0][0]);b=max(b,old[0][1])
    while a<l and tops[a]>=z:a+=1
    while b>r and tops[b-1]>=z:b-=1
    proposal=[(a,b,z)]
    for u,v,k in old[1:]:
        new=max(proposal[-1][2]+3,k)
        if new!=k and k in locked:
            return dict(author=author,reason='aligned crossing',fronts=[])
        proposal.append((u,v,new))
    # Decode a measured second-tier setback/overhang only where the old
    # plan has no further floors. The second slab needs its own landing.
    if fit[25] and len(proposal)==1 and z+1+fit[27]<=limit:
        u=max(left,l+round(fit[26]*(r-l)))
        v=min(right,u+min(22,round(fit[25]*(r-l))))
        if min(b,v)-max(a,u)>=6 and np.all(tops[u:v]<=z):
            proposal.append((u,v,z+1+int(fit[27])))
    # A new building and any reflowed floors share the same join table as
    # the basement. No later pass that cuts holes in a finished tower.
    fronts=[]
    prev=street
    for j,top in enumerate(proposal):
        q=offset+j
        if j<len(old):
            _,_,stairs,walls,_,panel=joins[q]
        else:
            joins.insert(q,None);records.insert(q,dict(source=None))
            stairs,walls,panel=[.5],[0,0],(1.,.5)
        if j==0 or (j==1 and fit[28] and min(prev[1],top[1])-max(prev[0],top[0])>=6
                    and np.all(tops[prev[0]:prev[1]]<=prev[2])):
            m,n=max(prev[0],top[0]),min(prev[1],top[1])
            dy=top[2]-prev[2]-1
            sample=fit if not j else measure(data,n-m,False,rng)
            early=entry and j==0
            stair=None
            if sample[9]>=0:stair=sample[9]
            elif j<len(old) and stairs:stair=float(stairs[0])
            elif dy>=5 or early:stair=.5
            form,at,loss=divide(sample,n-m,dy,stair,early)
            front=dict(rect=(m,n,prev[2],top[2]),form=form,stair=m+at if at else None,loss=round(float(loss),4))
            fronts.append(front)
            stairs=[at/(n-m-1)] if at else []
            walls=[0,0]
        joins[q]=(prev,top,stairs,walls,True,panel)
        records[q].update(lo=prev,hi=top)
        if j<len(proposal)-1:records[q]['interior']=(i,j)
        prev=top
    high[:]=proposal
    return dict(author=author,request=request,site=i,prior=old,landings=proposal,fronts=fronts,entry=entry,
                support=len(data),families=round(sum(row[0] for row in corpus()[theme][author])))

def witness(lab,rect,upper):
    l,r,y,z=rect
    h=z if upper else y
    # Approach, traverse, depart in order. A roof detour followed by a
    # down-and-back trip to a single landing does not traverse the storey.
    u=l+(r-l)//3;v=r-(r-l)//3
    def approach(k,trail):return any(x>=u for x,j in trail)
    def depart(k,trail):return any(x<v for x,j in trail)
    def across(k,trail):
        return any(not l<=x<r or j<h or j>h+2 or (not upper and j>=z) for x,j in trail)
    w=lab.w
    a=w.search(lab.s,ban=approach)[0];b=w.search(lab.t,True,ban=depart)[0]
    best=None
    for i in range(l,u):
        if (i,h) not in a or (i,h) not in w.stand:continue
        costs=w.search((i,h),ban=across)[0]
        for j in range(v,r):
            if (j,h) not in b or (j,h) not in costs or (j,h) not in w.stand:continue
            candidate=a[i,h]+costs[j,h]+b[j,h],(i,h),(j,h)
            if best is None or candidate<best:best=candidate
    if best is None:return None
    cost,p,q=best
    points=[list(lab.s)]
    for start,end,ban in [(lab.s,p,approach),(p,q,across),(q,lab.t,depart)]:
        points.extend(w.solve(start,end,ban=ban)['points'][1:])
    return dict(points=points,stops=[p,q],cost=round(cost,2))

def rank(draft):
    from types import SimpleNamespace
    from motion import Walk
    a,s,t,d=draft
    front=d['architecture']['fronts'][0]
    lab=SimpleNamespace(w=Walk(a),s=s,t=t)
    reach=lab.w.search(s)[0]
    missing=sum(not any((x,band['hi'][2]) in reach for x in range(*band['hi'][:2]))
                for band in d['bands'] if band.get('interior'))
    options=sum(witness(lab,front['rect'],up) is not None for up in [False,True])
    return (t in reach,-missing,options,-front['loss'])
