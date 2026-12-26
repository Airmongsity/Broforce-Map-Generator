"""Plan a section from ordered waypoints before any terrain exists."""
from local import *
from brogen.canvas import size as canvas_size,route_limit
from itertools import pairwise
from functools import lru_cache
from pathfinder import BASE,replay
from scipy.ndimage import gaussian_filter1d,distance_transform_cdt,label
from sketch import validate

@lru_cache(None)
def samples():
    return tuple(read(ROOT/'dimensions.json').values())

def dimensions(rng):
    # Draw a source map first, so a single large map cannot dominate the sample.
    bank=samples()
    a=bank[int(rng.integers(len(bank)))]
    return a[int(rng.integers(len(a)))]

def free(seed):
    """Grow a walk on separated sites, with a bias for continuing the previous heading."""
    r=np.random.default_rng([seed&0xffffffff,883])
    W,H=canvas_size()
    n=min(64,round(int(r.integers(8,18))*(W*H/6000)**.5))
    budget=route_limit()-50
    x0=int(r.integers(5,13));y0=int(r.integers(8,H-10))
    east=bool(r.integers(2))
    pts=[(x0,y0)]
    for i in range(160):
        x,y=int(r.integers(6,W-5)),int(r.integers(5,H-8))
        if min(np.hypot(.69*(x-u),y-v) for u,v in pts)<9.5:continue
        pts.append((x,y))
        if len(pts)==n:break
    out=[pts.pop(0)]
    prefer=r.uniform(.0,.62)
    while pts:
        x,y=out[-1]
        dx,dy=(x-out[-2][0],y-out[-2][1])if len(out)>1 else (1,0)
        def cost(q):
            a,b=q[0]-x,q[1]-y
            align=(a*dx+b*dy)/(np.hypot(dx,dy)*np.hypot(a,b))
            return (abs(a)+1.24*abs(b))*(1-prefer*align)+r.uniform(0,7)
        nxt=min(pts,key=cost)
        if sum(abs(a-u)+abs(b-v) for (a,b),(u,v)in pairwise(out+[nxt]))>budget:break
        out.append(nxt);pts.remove(nxt)
    return [[x if east else W-1-x,y] for x,y in out]

def walk(vertices):
    path=[vertices[0]]
    for (x,y),(X,Y) in pairwise(vertices):
        assert x==X or y==Y
        dx,dy=np.sign(X-x),np.sign(Y-y)
        for i in range(1,abs(x-X)+abs(y-Y)+1):
            path.append((x+i*int(dx),y+i*int(dy)))
    return path

class Leg:
    def __init__(self,corners,target):
        self.c=corners
        self.ps=walk(corners)
        self.head={(x,y+j) for x,y in self.ps for j in range(2)}
        self.foot={(x,y-1) for (x,y),(a,b) in pairwise(self.ps) if y==b}
        self.up={(x,y) for (x,y),(a,b) in pairwise(self.ps) if b>y}
        self.down={(x,y) for (x,y),(a,b) in pairwise(self.ps) if b<y}
        self.tread=set(self.ps)
        self.foot-=self.head
        self.cost=target
    def score(self,prior):
        air,rock,cross,asc,desc=prior
        return (self.cost+4*len(self.foot & air)+4*len(self.head & rock)
              +.8*len(self.tread & cross)+.7*len(asc & self.down)+.7*len(desc & self.up))

def proposals(a,b,r,locked,clear):
    W,H=canvas_size()
    x,y=a;u,v=b;dx=abs(x-u);dy=abs(v-y)
    if not dy:return [Leg([a,b],0)]
    # Plan long drops separately from ascents. No ladder allocation here.
    table={}
    for _ in range(56):
        n=1
        if dx>=8 and dy>=14:
            n=int(r.integers(1,min(4,1+dx//6,1+dy//8)+1))
            if v<y:n=min(2,n)
        z=1 if u>=x else -1
        # A near-vertical stroke can leave its narrow x interval to share
        # landings with other storeys. Compare these alternatives against
        # straight climbs before scoring crossings across the whole section.
        if v-y>=18 and dx<12 and _>=6:
            n=int(r.integers(2,min(5,dy//8+1)))
            cols=[int(np.clip(x+r.integers(-5,6),3,W-4))]
            for j in range(1,n):
                next_col=int(np.clip(u+r.integers(-7,8),3,W-4))
                if abs(next_col-cols[-1])<4:
                    next_col=cols[-1]+(1 if cols[-1]<u else -1)*int(r.integers(5,11))
                cols.append(int(np.clip(next_col,3,W-4)))
            if min(abs(q-t)for q,t in pairwise(cols))<4:continue
        elif dx<4:
            col=min(W-4,max(3,int(r.integers(min(u,x)-4,max(u,x)+5))))
            cols=[col]
        else:
            cols=[round(x+z*dx*(i+r.uniform(.12,.88))/n) for i in range(n)]
            if _==0:cols=[u]
            if _==1:cols=[x]
            n=len(cols)
        ys=[round(y+(v-y)*(i+r.uniform(.6,1.4))/n) for i in range(n-1)]+[v]
        c=[a]
        for col,row in zip(cols,ys):
            c.extend([(col,c[-1][1]),(col,row)])
        c.append(b)
        if tuple(c) in table:continue
        effort=sum(abs(p[0]-q[0])+abs(p[1]-q[1]) for p,q in pairwise(c))-(dx+dy)
        widths=[abs(p[0]-q[0]) for p,q in pairwise(c) if p[1]==q[1]]
        cost=.45*effort+1.6*sum(max(0,3-w) for w in widths)+r.random()*4
        cost+=.11*sum(max(0,abs(h-k)-(22 if v<y else 13))**1.45 for h,k in pairwise([y]+ys))
        cost+=.23*sum(max(0,k-h-16)**1.7 for h,k in pairwise([y]+ys))
        leg=Leg(c,cost)
        if not leg.head & locked:
            leg.cost+=3*len(leg.foot&clear)
            table[tuple(c)]=leg
    if not table:raise ValueError(f'{a} 和 {b} 附近的折返太密，请拉开间距。')
    return list(table.values())

def route(points,rng,*,allow_passage=False,reserved=()):
    validate(points)
    pts=list(map(tuple,points))
    locked={(x,y-1) for x,y in pts}
    clear={(x,y+j)for x,y in pts for j in range(2)}
    endpoints={(x,y-1)for x,y in (pts[0],pts[-1])}
    if (endpoints if allow_passage else locked)&clear:
        raise ValueError('同一列的两个节点至少要相距 3 格，请移开一个节点。')
    locked-=clear
    banks=[proposals(a,b,rng,endpoints,clear) for a,b in pairwise(pts)]
    reserved=set(reserved)-locked
    for options in banks:
        for option in options:
            option.cost+=60*len(locked & option.head)+30*len(reserved & option.foot)
    chosen={}
    for _ in range(3):
        for i in rng.permutation(len(banks)):
            chosen.pop(i,None)
            prior=[set().union(*(getattr(q,k)for q in chosen.values()))for k in ('head','foot','tread','up','down')]
            chosen[i]=min(banks[i],key=lambda q:q.score(prior)+rng.uniform(0,1.15))
    corners=[pts[0]]
    for i in range(len(banks)):corners+=chosen[i].c[1:]
    path=walk(corners)
    return path,[leg for leg in pairwise(corners) if leg[0]!=leg[1]]

def proof(a,path):
    s=Space(a)
    actions=[]
    for j,((x,y),(u,v)) in enumerate(pairwise(path),1):
        if x!=u:kind='walk'
        elif v<y:kind='fall'
        else:kind='ladder' if s.lad[y:y+2,x].any() else 'climb'
        actions.append([kind,j])
    return dict(points=[list(z) for z in path],profile='intact',breaks=[],actions=actions,
                cost=round(sum(BASE[k] for k,j in actions),5),name='依次经过手绘转折点')

def ordered(a,points):
    """Visit inputs in order. Replay across leg boundaries, including momentum actions."""
    from pathfinder import _search,_board,_replay
    steps=[];nodes=[];board=_board(a)
    occupied=[v not in AIR for v in board[0]]
    for u,v in pairwise(points):
        part=_search(board,u,v,'intact',intact_mask=occupied)
        if not part:return
        off=max(0,len(nodes)-1)
        steps.extend([k,off+n] for k,n in part['actions'])
        nodes.extend(part['points'][int(bool(nodes)):])
    w=dict(name='依次经由转折点',actions=steps,points=nodes,breaks=[],profile='intact')
    value=_replay(a,tuple(points[0]),tuple(points[-1]),w,True)
    if value is False:return
    w['cost']=round(value,5)
    return w

def generate_section(seed,points,*,theme='Jungle'):
    from brogen.mission import envelope
    rng=np.random.default_rng([seed&0xffffffff,129])
    ri=lambda a,b:int(rng.integers(a,b+1))
    W,H=canvas_size()
    shape=(H,W)
    region=envelope(shape,points[-1],theme)[0]
    path,legs=route(points,rng,reserved=region)
    Y,X=np.indices(shape)
    def mark(pts):
        m=np.zeros(shape,bool)
        for x,y in pts:m[y,x]=True
        return m
    feet=mark(path)
    essential=feet|offset(feet,0,-1)
    walkable=mark((x,y) for (x,y),(u,v) in pairwise(path) if x!=u)
    dock=mark(points)
    hard=offset(dock|walkable,0,1)&~essential
    shaft=mark((x,y) for (x,y),(u,v) in pairwise(path) if x==u)
    top=mark((x,max(y,v)) for (x,y),(u,v) in legs if x==u)
    bottom=mark((x,min(y,v)) for (x,y),(u,v) in legs if x==u)
    hard|=offset(bottom,0,1)&~essential
    # Generate the evacuation space with the halls. An explicit crossing
    # on a higher floor has priority over optional headroom.
    essential|=mark(region)&~hard
    void=essential.copy()
    trim=np.zeros(shape,bool)
    vertical=[]
    def spans(m):
        d=np.diff(np.pad(m.astype(int),1))
        return zip(np.where(d==1)[0],np.where(d==-1)[0])
    # Horizontal footprints may grow into a shared hall. Heights and masonry
    # choices are sampled jointly from real indoor floor runs.
    for y in np.flatnonzero((feet&~shaft|dock|top|bottom).any(1)):
        for xl,xr in spans((feet&~shaft|dock|top|bottom)[y]):
            width=xr-xl
            if width<2 and not dock[y,xl] and not bottom[y,xl]:continue
            l=int(xl);rr=int(xr)
            dx,h,stone=dimensions(rng)
            if width>6:
                pool=[(dx,h,stone)]+[dimensions(rng) for _ in range(5)]
                dx,h,stone=min(pool,key=lambda t:abs(t[0]-width))
            # Extensions are a function of missing floor area, not a room tile.
            grow=max(0,min(16,dx-width))
            l=max(2,l-ri(1,5)-ri(0,grow));rr=min(W-2,rr+ri(2,6)+ri(0,grow))
            base=max(3,min(h,14))
            bulge=ri(1,6) if rr-l>13 else ri(0,2)
            phase=rng.uniform(-.5,.5)
            wave=np.interp(np.arange(l,rr),np.arange(l,rr+5,5),rng.uniform(-1.3,1.3,len(np.arange(l,rr+5,5))))
            for x in range(l,rr):
                ceiling=int(round(base+wave[x-l]+bulge*np.maximum(0,1-abs(2*(x-l)/(rr-l)-1+phase))))
                ceiling=max(3,min(ceiling,H-2-y))
                void[y:y+ceiling,x]=True
                if not essential[y-1,x]:
                    hard[y-1,x]=True
                    if stone:trim[y-1,x]=True
            if rr-l>=13:
                ri(l+2,rr-3)  # keep earlier seed streams aligned
    # Plan an asymmetric shaft. Upward motion gets either a climbable side
    # or a ladder, descending shafts are free drops unless used both ways.
    planned_ladder=np.zeros(shape,bool)
    for (x,y),(u,v) in legs:
        if x!=u:continue
        lo,hi=sorted((y,v))
        left,right=[ri(1,3),ri(1,4)]
        if hi-lo>11 and rng.random()<.44:left+=ri(2,5)
        l=max(1,x-left);r=min(W-1,x+right+1)
        void[lo:min(H-2,hi+ri(2,4)),l:r]=1
        hard[lo-1,l:r]|=~essential[lo-1,l:r]
        vertical.append((x,y,v,l,r))
    # Rock bridges between nearby rooms are retained only if they serve a
    # landing or support a climb. Leave genuine headroom at intersections.
    void&=~hard
    void|=essential
    for x,y,v,l,r in sorted(vertical,key=lambda z:-abs(z[1]-z[2])):
        if v<=y:continue
        opt=[]
        for sign in [-1,1]:
            i=x+sign
            if i<1 or i>W-2:continue
            # A wall must not close the approach or upper exit.
            cost=essential[y:v,i].sum()*9+void[y:v,i].sum()*.13+rng.random()
            opt.append((cost,sign))
        cost,sign=min(opt)
        if cost<5.5 and (v-y>=7 or rng.random()<.55):
            i=x+sign
            void[y:v,i]=False;hard[y:v,i]=1
            # Keep the climb attached to the adjacent rock when possible.
            for j in range(y,v):
                for k in range(i,l-1 if sign<0 else r,sign):
                    if essential[j,k]:break
                    void[j,k]=False
        else:
            planned_ladder[y:v+1,x]=1
    void|=essential
    # Remove sealed pinholes, discarded cavities, and isolated rock flecks.
    islands,n=label(void)
    active=np.unique(islands[feet])
    void=np.isin(islands,active)
    count=sum(offset(void,*delta).astype(int)for delta in [(1,0),(-1,0),(0,1),(0,-1)])
    void|=(count>=3)&~hard
    f=np.where(void,0,12).astype(np.uint8)
    b=np.where(void,20,0).astype(np.uint8)
    # Long rock sections, narrow beams and internal slabs use different materials.
    exposed=~void & (offset(void,0,1)|offset(void,0,-1)|offset(void,1,0)|offset(void,-1,0))
    thin=exposed&offset(void,0,1)&offset(void,0,-1)
    f[exposed]=13
    f[trim&~void&offset(void,0,1)]=2
    f[thin]=9
    f[planned_ladder&void]=4
    for y in np.where(thin.any(axis=1))[0]:
        for l,r in spans(thin[y]):
            if r-l>=4 and rng.random()<.52:f[y,l:r]=2
    # Reconcile free-standing flecks and thin hanging pillars left when
    # several excavations overlap. Preserve structural contact for climbing.
    chunks,n=label(f>4)
    size=np.bincount(chunks.ravel())
    flakes=(size[chunks]<=3)&(chunks>0)
    f[flakes & ~hard]=0
    b[flakes & ~hard]=20
    for i in range(1,n+1):
        m=chunks==i
        if size[i]>75 or not (f[m]>4).any():continue
        mat=rng.choice([2,9])
        u,v=np.where(m)
        if min(np.ptp(u),np.ptp(v))<=1:
            f[m&(f>4)]=mat
    # Grow additional floor spans into tall chambers. Candidate geometry
    # depends on the measured clear height and the available cross section.
    # A shaft or landing must connect each ledge to another level.
    occupied=essential|offset(essential,0,1)
    for _ in range(2):
        s=Space(np.stack((f,b)))
        zero=s.zero
        mask=zero&s.floor
        for h in range(1,8):mask&=offset(zero,0,h)
        options=sites(mask)
        rng.shuffle(options)
        for x,y in options:
            width,h,stone=dimensions(rng)
            h=min(7,max(4,h));width=max(7,min(14,width))
            j=y+h-1
            left=ri(2,width-3);l=x-left;r=l+width
            if l<2 or r>W-2 or j>=H-6:continue
            if any(abs(x-u)<3 and y-2<=v<=j+2 for u,v in (points[0],points[-1])):continue
            if f[y:j+4,l:r].any() or occupied[j,l:r].any():continue
            if not 2<=y<H-8 or not np.isin(f[y-1,x-1:x+2],[2,9,12,13]).all():continue
            if (f[y-1:j+3,l-2:r+2]==4).any():continue
            if (dock[j+1,l:r]).any() or rng.random()<.34:continue
            f[j,l:r]=2 if stone else 9
            f[y:j+1,x]=4
            # Add a side return if backed by masonry.
            k=l if x-l>=r-x-1 else r-1
            if not essential[y:j,k].any() and f[y-1,k] in (2,9,12,13) and ri(0,1):
                f[y:j,k]=2
    # Continue each ladder to its floor rather than leaving a hanging rung.
    def extend(x,y):
        while y>=1 and int(f[y,x]) in AIR:
            f[y,x]=4;y-=1
    for x,y in sites((f==4)&~offset(f==4,0,-1)):extend(x,y)
    for x,y in (points[0],points[-1]):
        f[y:y+2,x]=0
    a=np.stack([f,b])
    def solve():return ordered(a,points)
    w=solve()
    if w is None:
        # Only if the movement solver cannot stitch the waypoints, retain a
        # playable continuous route on the original construction path.
        f=a[0]
        for (x,y),(u,v) in pairwise(path):
            if v<y:continue
            wall=np.isin(f[y:y+2,[x-1,x+1]],[2,9,12,13]).any()
            if not wall and (v>y or int(f[y-1,x]) in AIR) and not (f[y:y+2,x]==4).any():
                extend(x,y)
        w=proof(a,path)
    # Try removing tiny free-floating strata as whole pieces. If a piece
    # supports movement or a waypoint, keep it until a real detour is found.
    # Cut the ladder opening out of the floor only after grouping fragments.
    # Otherwise a single ledge is mistaken for two disposable short stubs.
    fragments,n=label(a[0]!=0)
    sizes=np.bincount(fragments.ravel())
    ends=offset(dock,0,1)
    for i in range(1,n+1):
        if sizes[i]>3:continue
        m=fragments==i
        if (m&ends).any() or (a[0,m]==4).any():continue
        prior=a[:,m].copy()
        a[0,m]=0;a[1,m]=20
        if replay(a,points[0],points[-1],w):continue
        alt=solve()
        if alt is None:a[:,m]=prior
        else:w=alt
    # Use the prior supporting wall in place of unnecessarily long ladders.
    for x in np.where((a[0]==4).any(0))[0]:
        for l,r in spans(a[0,:,x]==4):
            if r-l<13:continue
            a[0,l:r,x]=0
            alt=solve()
            if alt and len(alt['points'])<=len(w['points'])+9:w=alt
            else:a[0,l:r,x]=4
    # A ladder must have a usable side at its upper end. Try removing a
    # stray shaft before falling back to the explicit traversal.
    for x,y in sites((a[0]==4)&~offset(a[0]==4,0,1)):
        if any(int(a[0,j,k]) not in AIR for j in (y,y-1)for k in (x-1,x+1)):continue
        lo=y
        while lo>0 and a[0,lo-1,x]==4:lo-=1
        a[0,lo:y+1,x]=0
        if replay(a,points[0],points[-1],w):continue
        alt=solve()
        if alt:w=alt
        else:a[0,lo:y+1,x]=4
    # No buried concrete stripes and no new patch of sky after editing.
    near_air=np.isin(a[0],list(AIR))
    firm=~near_air
    exposed=firm&(offset(near_air,0,1)|offset(near_air,0,-1)|offset(near_air,1,0)|offset(near_air,-1,0))
    a[0,firm&~exposed]=12
    a[1,near_air]=20
    a[1,(a[0]==9)]=20
    p=dict(start=list(path[0]),goal=list(path[-1]),routes=[dict(name='途经点路线',points=w['points'])],
           waypoints=points,walk=w,finish=dict(gaps=[]),legs=legs,seed=seed)
    assert replay(a,p['start'],p['goal'],w)
    return a,p
