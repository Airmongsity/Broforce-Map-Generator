"""Directed static movement and reversible access. All coordinates refer to feet."""
from source import *
from pathfinder import ARCS, HELD, AIR, LADDERS, _cost, _board, _search, replay, _replay
from pathfinder import low_moves, GRAB_RISE, hits_spike, collision_rows
import heapq,math
from collections import defaultdict
from functools import lru_cache

def spike_map(theme,items):
    out={}
    for k,x,y,v in items:
        if k!='Trap':continue
        if v==0 and theme in {'Forest','Jungle','City','America','Hell','Desert','JungleBurning'}:
            out[x,y]='short'
        if v in (4,5) and theme in {'Desert','Hell'}:out[x,y]='long'
    return out

def with_props(a,items):
    # Sensitivity variant. Never use a new prop as a mandatory foothold in a
    # route reported as valid on both layers. Check the same plan twice.
    b=a.copy();f=b[0];h,w=f.shape
    for k,x,y,v in items:
        if k not in ['Crate','AmmoCrate','Cage','WallOfGuns']:continue
        y-=int(k=='Cage')
        dx=1 if k=='AmmoCrate' else 2
        dy=3 if k=='WallOfGuns' else 2 if k=='Cage' or (k=='Crate' and v==0) else 1
        rect=f[max(0,y):y+dy,max(0,x):x+dx]
        rect[np.isin(rect,list(AIR))]=30 if k=='WallOfGuns' else 9
    return b

class Walk:
    def __init__(self,a,margin=False,allowed=None,*,spikes=None,perches=(),grounded=False):
        self.a=a
        self.spikes=spikes or {}
        f=collision_rows(a);h,w=a.shape[1:]
        self.h=h;self.w=w
        def air(x,y):return 0<=x<w and 0<=y<h and f[y][x] in AIR
        def solid(x,y):return 0<=x<w and 0<=y<h and f[y][x] not in AIR
        # Fixed grounded queries never enter the sky above all jump envelopes.
        # Retain the full board for collision and replay. Atlas, arbitrary sky
        # starts and all calls not opting into this restriction are unchanged.
        limit=h-1
        if grounded:
            perches=tuple(perches)
            terrain=np.flatnonzero((a[0]!=0).any(axis=1))
            last=int(terrain[-1])+1 if terrain.size else 1
            last=max(last,max((y for x,y in perches),default=1))
            rise=max(GRAB_RISE,3,max(dy for arc,_ in HELD.values() for _,dy in arc),
                     max(dy for arc in ARCS.values() for _,dy in arc))
            limit=min(h-1,last+rise+2)
        # Do not treat the void along row zero as a safe wall-jump transfer.
        room={(x,y) for y in range(1,limit) for x in range(w) if air(x,y) and air(x,y+1)}
        def rung(x,y):return 0<=x<w and 1<=y<h-1 and f[y][x] in LADDERS
        low={(x,y) for y in range(1,limit) for x in range(w) if air(x,y) and solid(x,y+1)
             and (solid(x,y-1) or rung(x,y))}
        def passage(x,y):return 1<=y<h-1 and air(x,y)
        def ladder(x,y):return f[y][x] in LADDERS or f[y+1][x] in LADDERS
        self.stand={p for p in room if solid(p[0],p[1]-1)}
        # One-way platform tops can be dropped through, never climbed as walls.
        self.perches=room.intersection(perches)-self.stand
        self.stand.update(self.perches)
        self.low=low
        self.stops=self.stand | low | {p for p in room if rung(*p)}
        self.ladders={p for p in room if ladder(*p)}
        self.g={};self.r=defaultdict(dict)
        self.paths={}
        land=self.stand|self.ladders
        jumps=[(k,arc)for k,(arc,extra) in HELD.items() if margin or not extra]
        for pt in sorted(room|low):
            x,y=pt
            adj=self.g[pt]={}
            def offer(kind,*via,duck=False):
                if duck:
                    if not (via[-1] in room or via[-1] in low):return
                elif not all(t in room for t in via):return
                if self.spikes and hits_spike(kind,pt,via,self.spikes):return
                if allowed and not allowed(pt,kind,via):return
                dst=via[-1]
                cost=_cost(kind,len(via),0,None)
                if dst in adj and adj[dst]<=cost:return
                adj[dst]=self.r[dst][pt]=cost
                self.paths[pt,dst]=(kind,via)
            for action,trail in low_moves(x,y,passage,solid,rung):
                offer(action,*trail,duck=True)
            if pt in low:continue
            floor=pt in self.stand;lad=pt in self.ladders
            walls=[s for s in (1,-1) if solid(x+s,y) or solid(x+s,y+1)]
            if (not floor or pt in self.perches) and y>0:
                offer('fall',(x,y-1))
                for s in (1,-1):
                    offer('drift',(x,y-1),(x,y-2),(x,y-3),(x+s,y-3))
            if not (walls or lad or floor):continue
            if floor and not (walls or lad):
                for j in range(1,GRAB_RISE+1):
                    v=y+j
                    if (x,v) not in room:break
                    if ladder(x,v) or any(solid(x+d,k) for d in (-1,1) for k in (v,v+1)):
                        offer('jumpcatch',*((x,y+k) for k in range(1,j+1)))
                        break
            if walls or lad:offer('ladder' if lad else 'climb',(x,y+1))
            for s in (1,-1):
                offer('walk',(x+s,y))
                if floor and self.spikes.get((x+s,y-1))=='long' and (x+s,y-1) in self.stand:
                    offer('spike_side',(x+s,y),(x+s,y-1))
                if solid(x+s,y):
                    offer('mantle',(x,y+1),(x+s,y+1))
                    if (x+s,y+1) in room and solid(x+s,y+3):
                        offer('wallgap',(x,y+1),(x,y+2))
                if s in walls and solid(x+s,y+2) and solid(x,y+2):
                    for n in (1,2):
                        if not solid(x-s*(n-1),y+2):break
                        u=x-s*n
                        offer('eave'+str(n),*[(x-s*j,y)for j in range(1,n+1)],(u,y+1),(u,y+2),(u,y+3),(u+s,y+3))
                if (x,y+1) not in room:continue
                if floor:
                    for k,arc in jumps:
                        dx,dy=arc[-1]
                        if (x+s*dx,y+dy) in self.stand:
                            offer(k,*[(x+s*u,y+v)for u,v in arc])
                if floor or lad or -s in walls:
                    for k,arc in ARCS.items():
                        seg=[]
                        for u,v in arc:
                            z=(x+s*u,y+v)
                            if z not in room:break
                            seg.append(z)
                            if u and (z in land or len(seg)==len(arc)):offer(k,*seg)
    def search(self,src,rev=False,ban=None):
        adj=self.r if rev else self.g
        d={src:0};prev={};q=[(0,src)]
        while q:
            c,p=heapq.heappop(q)
            if c>d[p]:continue
            for v,z in adj.get(p,{}).items():
                if c+z>=d.get(v,math.inf)-1.e-9:continue
                if ban and ban(*(self.paths[v,p] if rev else self.paths[p,v])):continue
                d[v]=c+z;prev[v]=p
                heapq.heappush(q,(d[v],v))
        return d,prev
    def output(self,nodes):
        pts=[nodes[0]];actions=[];cost=0.
        for p,v in zip(nodes,nodes[1:]):
            k,trail=self.paths[p,v];cost+=self.g[p][v]
            pts.extend(trail);actions.append([k,len(pts)-1])
        out=dict(profile='intact',points=list(map(list,pts)),actions=actions,breaks=[],cost=round(cost,5))
        assert self.check_plan(nodes[0],nodes[-1],out),(nodes[0],nodes[-1])
        return out
    def check_plan(self,start,end,out):
        return replay(self.a,start,end,out,spikes=self.spikes)
    def solve(self,src,dst,ban=None):
        if src not in self.stops or dst not in self.stops:return
        d,pr=self.search(src,ban=ban)
        if dst in d:return self.output(chain(pr,dst)[::-1])
    def via(self,start,end):
        assert start in self.stand and end in self.stand,(start,end)
        a,pre=self.search(start);b,post=self.search(end,True)
        ok=self.stops&a.keys()&b.keys()
        options={}
        for v in sorted(ok):
            left=chain(pre,v)[::-1];right=chain(post,v)[1:]
            options[v]=(a[v]+b[v],len(set(left)&set(right)),left+right)
        return options

def common_walk(a,b,*,spikes=None):
    """Keep only moves with identical support, sweep and action in both searches."""
    raw=Walk(a,spikes=spikes);w=Walk(b,spikes=spikes)
    w.stand&=raw.stand
    w.stops&=raw.stops
    for (src,dst),kind in list(w.paths.items()):
        if raw.paths.get((src,dst))!=kind:
            del w.g[src][dst],w.r[dst][src],w.paths[src,dst]
    return w

def chain(pr,p):
    out=[p]
    while p in pr:
        p=pr[p];out.append(p)
    return out

def attack(a,start,end,kind='rifle',*,spikes=None):
    path=_search(_board(a),start,end,kind,spikes=spikes)
    if path and replay(a,start,end,path,spikes=spikes):return path
