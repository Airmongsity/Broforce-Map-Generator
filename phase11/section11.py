"""Seeded hill sections. Occupied and open volumes share the same storeys."""
from field import *
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from scipy.ndimage import distance_transform_cdt
from openair import spans

_material_planner = ContextVar('section_material_planner', default=None)
_district_planner = ContextVar('section_district_planner', default=None)

@contextmanager
def district_planning(planner):
    """Supply street intervals before sizing any stack or joining any floors."""
    token = _district_planner.set(planner)
    try:
        yield
    finally:
        _district_planner.reset(token)

@contextmanager
def material_planning(planner, *, include_structure=False):
    """Scope an experimental material decision to one preview/export request."""
    token = _material_planner.set((planner,include_structure))
    try:
        yield
    finally:
        _material_planner.reset(token)

@lru_cache(None)
def learned():
    return [(r['i'],p,len(r['pairs']))for r in read(HOME/'transitions.json')for p in r['pairs']]

def section(seed,layout=None,*,architecture=None,framed=False):
    from functools import partial
    if architecture=='truss':
        architecture,framed='ridge',True
    draft=partial(_draft,framed=framed)
    if architecture=='ridge':
        from brogen.ridgeline import choose
        proposal=choose(seed,layout,draft)
        if proposal is not None:return proposal
        a,s,t,info=section(seed,layout,architecture='auto',framed=framed)
        info['architecture']['fallback']='single'
        return a,s,t,info
    def decode(access=()):
        normal=draft(seed,layout,access,architecture=architecture)
        brief=normal[3].get('architecture')
        if not brief or not brief['fronts']:return normal
        from brogen.bays import rank
        # Competing complete designs at one site, ranked before staffing.
        # The original sample wins ties. An exploratory stair remains an option.
        first=rank(normal)
        if first[2]==2:return normal
        second=draft(seed,layout,access,architecture=architecture,entry=True)
        if rank(second)>first:return second
        return normal
    original=decode()
    if not layout or max(original[3]['above'])<2:return original
    # A source pair can describe two unrelated platforms in open sky.
    # Only reconsider the transition into a whole inaccessible upper
    # section. An unoccupied roof, window, or accessible jump stays free.
    def access(draft):
        a,s,t,info=draft
        live=Walk(a,grounded=True).search(s)[0]
        missing=[]
        for band in info['bands']:
            if not band.get('interior'):continue
            l,r,y=band['hi']
            if not any((x,y) in live for x in range(l,r)):missing.append(band['interior'])
        return t in live,missing
    _,missing=access(original)
    if not missing:return original
    # Re-decode using the same random stream and requested storeys. Only
    # condition disconnected floor pairs on observed ladder transitions.
    alternate=decode(missing)
    ok,left=access(alternate)
    preserved={tuple(b['interior']) for b in alternate[3]['bands'] if b.get('interior')}
    if ok and len(left)<len(missing) and set(missing)<=preserved and len(alternate[3]['bands'])>=len(original[3]['bands']):
        alternate[3]['resampled']=missing
        return alternate
    return original

def _draft(seed,layout,access=(),*,architecture=None,entry=False,variant=0,framed=False):
    from brogen.canvas import size
    W,H=size()
    from brogen.relief import floors,section_prior
    from brogen.placement import model
    transitions=floors(layout) if layout else learned()
    panels=model('sections')[layout+'_panels'] if layout else None
    if layout and len(panels)!=len(transitions):raise ValueError('Retrain sections with current floors')
    rng=np.random.default_rng([seed,1197])
    ri=lambda lo,hi:int(rng.integers(lo,hi+1))
    choice=lambda a:a[ri(0,len(a)-1)]
    records=[]
    def next_floor(span,up,limits,require_access):
        # Infer the next interval given a partially observed section.
        # Mirror with equal probability, condition on fit and overlap.
        l,r,y=span; bag=[];weights=[]
        for index,(i,(w,da,db,h,stairs,closed),n) in enumerate(transitions):
            if not up:w,da,db=w+db-da,-da,-db
            for rev in (False,True):
                a,b=(l-db,r-da)if rev else(l+da,r+db)
                if a<limits[0] or b>limits[1] or not 6<=b-a<=22:continue
                if min(b,r)-max(a,l)<5 or not 3<=y+(h if up else -h)<=H-7:continue
                wt=math.exp(-abs(w-(r-l))*.48)/n**.65
                bag.append(((a,b,y+(h if up else -h)),[1-x if rev else x for x in stairs],closed[::-1]if rev else closed,i,index,rev))
                weights.append(wt)
        if not bag:return None
        if require_access:
            preferred=np.array([bool(row[1]) for row in bag])
            if preferred.any():weights=np.asarray(weights)*preferred
        return bag[int(rng.choice(len(bag),p=np.array(weights)/sum(weights)))]
    # Retain the landscape as a single scalar field. Several exposed and
    # buried floors may intersect the same shoulder.
    boundaries=[0];n=max(3,min(W//24,round(ri(3,4)*W/100)))
    # Edge districts need 10 clear columns by spawn/goal, up to four
    # at the other edge and at least six for a floor pair.
    for j in range(1,n):boundaries.append(max(20,min(W-20,round(W*j/n)+ri(-4,4))))
    boundaries.append(W)
    crest=ri(0,n-1);rise=ri(5,12)
    base=round(ri(17,26)*H/60)
    level=[int(np.clip(base+rise-ri(4,9)*abs(k-crest)+ri(-4,4),14,36))for k in range(n)]
    depth=[min(ri(1,4),(y-5)//4)for y in level]
    vertical=[ri(0,4) for j in level]
    vertical[ri(0,n-1)]=ri(3,5)
    focus=ri(0,n-2)
    plateau=0.
    planner=_district_planner.get()
    district=planner(seed,layout,W,H,base,boundaries) if planner and layout else None
    if district is not None:
        boundaries=district.bounds
        level,vertical,depth=district.level,district.floors,list(district.low)
        focus,shoulder,plateau=district.focus,district.shoulder,district.plateau
        n=len(level)
    elif layout:
        level,vertical,focus,shoulder,plateau,depth=section_prior(layout,seed,n,base)
        depth=[min(k,(y-5)//4)for k,y in zip(depth,level)]
    # The mountain preset requests one buried crossing. The remaining
    # districts need not have an underground counterpart.
    for j in (focus,focus+1):depth[j]=max(depth[j],1 if layout else 2)
    a=np.zeros((2,H,W),np.uint8);f,bg=a
    decks=[];joins=[];tops=np.zeros(W,int);gaps=[]
    for i,(x,X) in enumerate(itertools.pairwise(boundaries)):
        y=level[i]
        left=x+(10 if i==0 else ri(1,4));right=X-(10 if i==n-1 else ri(1,4))
        if district is not None:
            l,r=district.footprint(i,left,right)
        else:
            w=min(ri(9,19),right-left)
            l=ri(left,right-w);r=l+w
        street=(l,r,y);low=[];high=[]
        for up,count,lst in [(False,depth[i],low),(True,vertical[i],high)]:
            cur=street
            for _ in range(count):
                bounds=(max(3,x+1),min(W-3,X-1))
                slot=(i,len(lst))
                value=next_floor(cur,up,bounds,up and slot in access)
                if not value:break
                dest,stairs,walls,idx,index,rev=value
                lowdeck,upper=(cur,dest)if up else(dest,cur)
                records.append(dict(lo=lowdeck,hi=upper,source=idx))
                if layout and up and len(lst)+1<count:records[-1]['interior']=slot
                joint=(lowdeck,upper,stairs,walls,up)
                if layout:
                    share,centre=map(float,panels[index])
                    joint+=((share,1-centre if rev else centre),)
                joins.append(joint)
                lst.append(dest);cur=dest
        decks.append((street,low,high))
        tops[x:X]=y
    if layout:
        from brogen.frames import weave
        platforms=weave(seed,layout,decks,joins,records,boundaries,access)
    # Weather the divides. Leave gaps in the rock and bridge both banks
    # only when the lower gallery does not occupy the same cross-section.
    if district is not None:district.terrain(tops,decks,rng)
    for j,c in enumerate(boundaries[1:-1]):
        h=level[j];k=level[j+1]
        l=decks[j][0][1];r=decks[j+1][0][0]
        chance=.65*(1-plateau)
        if district is not None:
            chance=max(district.abyss[j:j+2])
            h,k=int(tops[l-1]),int(tops[r])
        if r-l>=8 and j!=focus and abs(h-k)<6 and rng.random()<chance:
            width=min(ri(6,16),r-l)
            u=ri(l,r-width);v=u+width
            floor=max(0,min(h,k)-ri(11,20)) if rng.random()<.57 else 0
            tops[u:v]=floor;tops[l:u]=h;tops[v:r]=k
            if floor and not layout:
                for q in range(2,width-2,3):
                    tops[u+q:u+q+2]=floor+ri(1,3)
            gaps.append((u,v,min(h,k)))
        elif district is None:
            cuts=sorted(set([l,r]+[ri(l,r)for _ in range(ri(1,4))]))
            for left,right in itertools.pairwise(cuts):
                if r-l>=7 and j!=focus and ri(0,2)==0 and (not layout or rng.random()>plateau):
                    tops[left:right]=min(h,k)-ri(2,6)
                else:tops[left:right]=round(h+(k-h)*((left+right)/2-l)/(r-l))
    # Grow a single divide through adjacent storeys, not a pile on each roof.
    # Asymmetric stepped shoulders, with daylight over selected crests.
    rng=np.random.default_rng([seed,1331])
    origin=boundaries[focus+1]+ri(-8,8)
    peak=min(H-11,max(level[focus:focus+2])+ri(7,19))
    if layout:peak=min(H-11,max(level[focus:focus+2])+shoulder)
    left,right=ri(9,29),ri(11,27)
    x=max(10,origin-left)
    while x<min(W-10,origin+right):
        v=min(x+ri(3,8),W-10,origin+right)
        t=(x+v)*.5-origin
        height=peak-round((abs(t)/(left if t<0 else right))**1.5*23)+ri(-1,1)
        tops[x:v]=np.maximum(tops[x:v],height)
        x=v
    for l,r,y in gaps:
        tops[l:r]=np.minimum(tops[l:r],y-5)
        tops[l-1]=tops[r]=y
    # Put the drop into the first occupied level outside the spawn.
    # Only use a clear edge, away from any basement or ladder.
    delta=choice([-3,-2,2,3,4])
    if decks[0][0][0]>=10 and min(t[0]for t in [decks[0][0]]+decks[0][1])>=9:
        tops[:8]=level[0]+delta
    if min(t[0]for t in [decks[0][0]]+decks[0][1]+decks[0][2])<8:tops[:8]=level[0]
    spawn=int(tops[4])
    # A shallow shoulder can be entered at the street, rather than
    # carrying earth on a thin unsupported roof.
    for street,lo,hi in decks:
        for l,r,y in [street]+hi:
            vals=tops[l:r]
            vals[(vals>y)&(vals<y+4)]=y
    brief=relation=None
    reserved=np.zeros_like(bg,bool)
    if layout:
        from excavation import spaces
        fronts={}
        if architecture:
            from brogen.bays import arrange,mask
            if architecture=='ridge':
                from brogen.ridgeline import fit
                brief=relation=fit(seed,layout,tops,decks,joins,records,boundaries,gaps,variant)
                if brief is None:return
                l,r,y=brief['span']
                reserved[y:y+max(3,brief['over']),l:r]=True
            else:
                brief=arrange(seed,layout,architecture,tops,decks,joins,records,boundaries,gaps,entry)
            for front in brief['fronts']:
                l,r,y,z=front['rect']
                fronts[l,r,y,z]=mask(front)
                reserved[y:z-1,l:r]=True
            vertical=[len(high) for _,_,high in decks]
        links,slabs,exterior=spaces(seed,a,tops,decks,joins,gaps,focus,spawn,layout,platforms=platforms,fronts=fronts,relation=relation)
        if framed:
            from brogen.trusses import project
            brief['trusses']=project(a,decks,tops,layout,seed,brief,reserved)
    else:
        for x,h in enumerate(tops):f[:h,x]=13
        for l,r,h in gaps:
            f[h-1,l:r]=choice([1,7])
        planes={}
        for st,low,high in decks:
            for l,r,y in [st]+low+high:
                planes[l,r,y]=choice([2,9,9])
                f[y:y+3,l:r]=0
                bg[y:y+3,l:r]=np.where(tops[l:r]>=y+4,20,0)
        # A 3-tile floor interval has only two empty tiles. Finish excavation
        # before writing ANY slab, including the street over a shallow basement.
        for (l,r,y),material in planes.items():
            f[y-1,l:r]=material
        for (l,r,y),(u,v,z),stairs,walls,above in joins:
            m,n=max(l,u),min(r,v)
            lo,hi=(m,n) if above else (l,r)
            if above:lo,hi=l,r
            f[y:z-1,lo:hi]=0
            bg[y:z-1,m:n]=20
            if not above:
                bg[y:z-1,lo:hi]=20
                # Back the exposed lip of a turn underneath its upper edge.
                for x in range(lo,hi):
                    if tops[x]<z:f[z-1,x]=planes[u,v,z]
            if above:
                for j,t in enumerate((m,n-1)):
                    if walls[j] and not (y in level):f[y:z-1,t]=2
                    elif not walls[j] and n-m>=7 and rng.random()<.48:bg[y:z-1,t]=0
            if stairs or not above or rng.random()<.55 or np.any(tops[m:n]>z):
                at=m+round(choice(stairs)*(n-m-1)) if stairs else ri(m,n-1)
                at=max(m+1,min(n-2,at))
                f[y:z,at]=4
                bg[y:z-1,at]=20
        # Lateral galleries join nearby excavations at different heights.
        links=[]
        for j in range(len(decks)-1):
            if j!=focus and rng.random()<.68:continue
            left,right=decks[j][1],decks[j+1][1]
            if not left or not right:continue
            candidates=[]
            for (l,r,y),(u,v,z) in itertools.product(left,right):
                if u-r<1 or min(tops[r:u])<max(y,z)+3:continue
                if np.any((f[min(y,z)-1:max(y,z)+3,r:u]!=13)):continue
                candidates.append((abs(y-z)+rng.uniform(0,5)+.08*(u-r),r,u,y,z))
            if not candidates:continue
            _,r,u,y,z=min(candidates)
            mid=ri(r,u-1)
            for x in range(r,u):
                h=y if x<=mid else z
                height=3+int(u-r>8 and r+2<=x<u-2)
                f[h-1,x]=choice([2,9]) if x in (r,u-1) else 13
                f[h:h+height,x]=0;bg[h:h+height,x]=20
            if y!=z:
                a0,a1=sorted((y,z));f[a0:a1+2,mid]=0;bg[a0:a1+2,mid]=20
                f[a0-1,mid]=2
                if a1-a0>=3:f[a0:a1+1,mid]=4
            links.append((r,u,y,z))
    # Where a gallery side meets a lower terrace, carry the adjacent floor
    # into daylight. These windows give the overburden usable edges.
    for i,(street,low,high) in enumerate(decks):
        for l,r,y in [street]+high:
            for x,step in [(l,-1),(r-1,1)]:
                reach=[]
                for col in range(x+step,x+step*14,step):
                    if not 6<=col<=W-7 or f[y-1,col] in (1,7,4):break
                    if not np.any(f[y:y+2,col]):
                        if reach and (y==street[2] or rng.random()<.61):
                            for q in reach:
                                f[y:y+3,q]=0
                                bg[y:y+3,q]=20
                        break
                    if not np.isin(f[y:y+3,col],[0,13]).all() or not f[y-1,col]:break
                    reach.append(col)
    # Thin unsupported caps and residual pillars.
    from scipy.ndimage import label
    lab,num=label(f==13)
    for k in range(1,num+1):
        ys,xs=np.where(lab==k)
        if min(ys)>0 and (len(ys)<13 or len(set(xs))==1):
            f[ys,xs]=np.where(slabs[ys,xs],2,0) if layout else 0
    # Any newly opened hill has an interior lining, receding at entrances.
    soil=f==13
    roof=np.maximum.accumulate(soil[::-1],axis=0)[::-1]
    if layout:
        # Open at the bottom of a fault. A projecting lip cannot cast
        # a strip of interior lining all the way down to the void.
        bed=np.maximum.accumulate(soil|slabs,axis=0)
        # Recompute cover after windows and unsupported soil have been
        # removed. A street slab over a basement also closes its ceiling.
        under_street=slabs&(np.arange(len(f))[:,None]<tops)
        roof|=np.maximum.accumulate(under_street[::-1],axis=0)[::-1]
        roof&=bed&~exterior
        bg[~bed|exterior]=0
    bg[roof&~reserved&(np.isin(f,[0,4]) if layout else (f==0))]=20
    # Open air behind protruding deck ends should stay open. Retain only
    # contiguous backing between actual surfaces, not fragments of old rooms.
    back=bg==20
    for x in range(W):
        for y,z in spans(back[:,x] & np.isin(f[:,x],[0,4])):
            if not y or z>=H or not f[y-1,x] or not f[z,x]:
                if not roof[y:z,x].any():bg[y:z,x][~reserved[y:z,x]]=0
    for y in range(2,H-4):
        for l,r in spans((bg[y]==20)&(f[y]==0)):
            if r-l<=2 and 0<l and r<W and not np.any(f[y,l-1:r+1]) and not roof[y,l:r].any():
                bg[y,l:r][~reserved[y,l:r]]=0
        for l,r in spans((bg[y]==0)&(f[y]==0)):
            if r-l==1 and l>0 and r<W and not reserved[y,l] and bg[y,l-1]==bg[y,r]==20:bg[y,l]=20
    # Where a pair of floors look across a valley, extend just one of them
    # over the drop. Do not fill the lower level to manufacture support.
    crossings=[]
    for y in range(10,H-12):
        for l,r in spans((f[y]==0)&(f[y+1]==0)&(bg[y]==0)):
            if not (6<=r-l<=25 and 10<l<r<W-7):continue
            if not np.isin(f[y,[l-1,r]],[2,9,13]).all():continue
            if np.any(f[y+1:y+4,l-1:r+1]) or np.any(f[y-3:y,l:r]):continue
            if np.any(bg[y+1:y+3,l:r]) or np.any(f[y-5:y,l:r]==4):continue
            if not f[y,l-2] or not f[y,r+1]:continue
            crossings.append((r-l+rng.random()*10,l,r,y))
    if crossings and not gaps and not layout:
        _,l,r,y=max(crossings)
        f[y,l:r]=choice([1,7]);gaps.append((l,r,y+1))
    for x,y in [(4,spawn),(W-5,level[-1])]:
        f[y-1,x-2:x+3]=13;f[y:y+3,x-2:x+3]=0
    bg[~np.isin(f,[0,4])]=0
    if layout:
        from contour import seams
        from brogen.section_materials import apply
        seams(a)
        apply(a,layout,seed)
    else:
        mass=distance_transform_cdt(f==13)
        f[mass>1]=35;f[mass>2]=12
    s,t=(4,spawn),(W-5,level[-1])
    result=dict(bands=records,galleries=links,ravines=gaps)
    if district is not None:result['districts']=district.note()
    if brief:result['architecture']=brief
    if layout:result.update(theme=layout,street=level,above=vertical,below=depth,shoulder=shoulder)
    if layout and relation is None:
        from skyways import connect
        result['crossing']=connect(a,decks,s,t,layout,seed)
    return a,s,t,result

def assemble(seed,theme='Jungle',attempt=0,*,mode='standard',edition=0,layout=None,architecture=None):
    a,s,t,info=section((seed&0xffffffff)+attempt*1000003,layout,architecture=architecture)
    policy = _material_planner.get()
    if policy is not None:
        planner,include_structure = policy
        args = (info,) if include_structure else ()
        a,decision = planner(a,s,t,layout or theme,seed,attempt,*args)
        info = dict(info,materials=decision)
    found=local.find_paths(a,s,t)
    intact=next((p for p in found if p['profile']=='intact'),None)
    if not intact:return None
    p=dict(start=s,goal=t,routes=[dict(name='自由行走',points=intact['points'])],sketch=[s,t],
           finish=dict(gaps=[]),section=info,attempt=attempt)
    if info.get('architecture',{}).get('span'):
        p['pairedSpan']=info['architecture']['span']
    if info.get('architecture',{}).get('trusses'):
        p['trusses']=info['architecture']['trusses']
    return staff(a,p,found,seed,theme,mode,edition,layout)

def staff(a,p,found,seed,theme,mode,edition,layout,*,variant=0,kind='section',protect=None):
    s,t=p['start'],p['goal']
    neutral=layout=='Hell' or mode=='scenery'
    placement=[dict(protect,profile='rifle'),*found] if protect else found
    # A route after destruction is extra swept space for solid props. It
    # cannot substitute for a route on the intact terrain.
    material_route=(p.get('section') or {}).get('materials',{}).get('after')
    if material_route:
        placement=[*placement, material_route]
    if p.get('pairedSpan'):
        from brogen.ridgeline import routes
        # Every occupied tile of the actual approaches matters to cages,
        # boxes and supplies. Keep combat units eligible on both paths.
        branches=routes(Walk(a,grounded=True),s,t,p['pairedSpan'])
        placement=[*placement,*[route for route in branches.values() if route]]
    items,stats=local.populate(a,p,placement,seed,theme,variant=variant,mode='scenery' if neutral else mode,draft_art=layout is None)
    if kind=='underground':items=[o for o in items if not o['type'].startswith('Parallax')]
    d=dict(a=a,p=p,paths=found,protected=protect,items=items,seed=seed,theme=theme,stats=stats,mode=mode,
        kind=kind,level=local.template(a,theme),edition=edition)
    if neutral:
        b=screen(d,items,a)
        d.update(current=items,b=b,walks=local.find_paths(b,s,t))
        return d,items
    crew=local.Director(d,edition).run()
    b=screen(d,crew,a)
    d.update(current=local.plain(crew),b=b,walks=local.find_paths(b,s,t))
    o,_=local.arrange(d)
    local.verify(d,o)
    return d,local.plain(o)
def produce(seed,theme='Jungle',*,mode='standard',edition=0,layout=None,architecture=None):
    for retry in range(6):
        result=assemble(seed,theme,retry,mode=mode,edition=edition,layout=layout,architecture=architecture)
        if result:return result
    raise ValueError('No intact baseline at '+str(seed))
