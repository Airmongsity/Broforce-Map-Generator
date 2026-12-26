"""Translate a player's polyline into walkable terrain and a replayable trace."""
from math import ceil, dist
from itertools import pairwise

def validate(points):
    from brogen.canvas import size,route_limit
    width,height=size()
    if points is None:
        return
    if not isinstance(points,list) or not 2<=len(points)<=64:
        raise ValueError('请画一条有 2 到 64 个节点的路线。')
    for p in points:
        if (not isinstance(p,list) or len(p)!=2 or any(type(n)!=int for n in p)
                or not 3<=p[0]<=width-4 or not 4<=p[1]<=height-6):
            raise ValueError('路线超出可绘制范围。')
    if dist(points[0],points[-1])<6:
        raise ValueError('起点和终点要相距至少 6 格。')
    limit=route_limit()
    if sum(abs(x-u)+abs(y-v) for (x,y),(u,v) in pairwise(points))>limit:
        raise ValueError(f'路线超过 {limit} 格，请减少折返。')

def steps(a,b):
    d=1 if a<b else -1
    return range(a+d,b+d,d)

def trace(points):
    # Break slopes into short flights. Leave straight, vertical strokes intact.
    trail=[tuple(points[0])]
    for (x,y),(u,v) in pairwise(points):
        flights=ceil(abs(v-y)/5)
        for i in range(flights):
            col=round(x+(u-x)*(i+.5)/flights)
            row=round(y+(v-y)*(i+1)/flights)
            a,b=trail[-1]
            trail.extend((t,b) for t in steps(a,col))
            trail.extend((col,t) for t in steps(b,row))
        trail.extend((t,v) for t in steps(trail[-1][0],u))
    return trail

def landing(trail,ladders):
    from brogen.canvas import size
    width,height=size()
    # A vertical endpoint needs an adjacent solid landing, away from crossings.
    x,y=trail[-1]
    protected=set(trail)
    ox,oy=trail[0]
    # If both sides of a shaft cross another tunnel, try a short extension
    # above or below, keeping every original waypoint in the traversal.
    offsets=[(dx,dy) for dy in range(-4,5) for dx in range(-5,6)
             if abs(dx)+abs(dy)<=5 and (not dy or dx)]
    for dx,dy in sorted(offsets,key=lambda t:abs(t[0])+1.1*abs(t[1])):
        u,v=x+dx,y+dy
        if not (2<=u<=width-3 and 4<=v<=height-6) or dist((u,v),trail[0])<4:continue
        if any((u,v-j) in protected for j in range(1,4)):continue
        # An overpass only one cell above the landing would require a
        # ladder in the spawn's headroom once all intersections are resolved.
        if (u,v) in ladders or (u,v+1) in protected:continue
        shaft=[(x,t) for t in steps(y,v)]
        deck=[(t,v) for t in steps(x,u)]
        if any(t==ox and oy-3<=j<=oy+1 for t,j in shaft+deck):continue
        if shaft:ladders.update([(x,y),*shaft])
        trail.extend(shaft+deck)
        return
    raise ValueError('端点与其他路段过于接近，请将端点移到空旷处。')

def carve(raw,points,seed):
    from contour import redraw
    from pathfinder import AIR,BASE,replay,find_paths
    validate(points)
    trail=trace(points)
    ladders={p for a,b in pairwise(trail) if a[0]==b[0] for p in (a,b)}
    landing(trail,ladders)
    trail.reverse()
    landing(trail,ladders)
    trail.reverse()
    f,b=raw
    feet=set(trail)
    tunnel={(x,y+j) for x,y in feet for j in range(3)}
    # Open rock, lay decks over gaps, and avoid sealing any intersecting path.
    for x,y in tunnel:
        if f[y,x] not in AIR and not b[y,x]:b[y,x]=20
        f[y,x]=0
    for x,y in feet:
        if (x,y-1) in tunnel:
            ladders.add((x,y))
        elif f[y-1,x] in AIR:
            f[y-1,x]=2 if b[y-1,x] else 6
    for x,y in ladders:
        f[y,x]=4
    for x,y in (trail[0],trail[-1]):
        # Provide room to stand and turn even at a shaft or cliff edge.
        for t in range(x-2,x+3):
            if (t,y-1) not in tunnel and f[y-1,t] in AIR:f[y-1,t]=2
            for j in range(3):
                if (t,y+j+1) not in feet and (t,y+j) not in ladders:f[y+j,t]=0
        f[y-1,x]=2
    path=[list(q) for q in trail]
    plan=dict(start=path[0],goal=path[-1],routes=[dict(name='手绘主线',points=path)],sketch=points)
    a,p=redraw(raw,plan,seed,gaps=False,shape=False)
    actions=[['walk' if u!=x else 'ladder' if v>y else 'fall',i]
             for i,((x,y),(u,v)) in enumerate(pairwise(trail),1)]
    proof=dict(profile='intact',points=path,actions=actions,breaks=[],cost=round(sum(BASE[k] for k,i in actions),5))
    if not replay(a,p['start'],p['goal'],proof):
        raise ValueError('路线交叉处无法通行，请拉开相邻路段。')
    paths=find_paths(a,p['start'],p['goal'])
    if not any(r['profile']=='intact' for r in paths):
        raise ValueError('未找到完整的无破坏路线，请减少交叉。')
    p['walk']=proof
    return a,p,paths+[proof]
