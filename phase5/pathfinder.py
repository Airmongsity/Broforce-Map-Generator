"""Independent, discrete movement search. No access to the level plan or game."""
from copy import deepcopy
from heapq import heappop, heappush
from math import isclose
from numbers import Integral
from jump import HELD

# BroGenResearch/data/tiles.json indices, NOT Unity's TerrainType values.
LADDERS = {4, 51, 55, 60, 79}
AIR = {0, 56} | LADDERS
HARD = {30, 65}
PROFILES = {
    "intact": ("常规移动 · 不破坏", None),
    "rifle": ("常规开火 · 边走边打", 1.2),
    "heavy": ("强火力 · 优先捷径", .3),
}
# Each offset is a full grid sweep from the previous point, including takeoff and landing.
ARCS = {
    "hop": ((0,1), (1,1), (2,1), (2,0)),
    "jump": ((0,1), (1,1), (1,2), (2,2), (2,1), (3,1), (3,0)),
    "rise": ((0,1), (0,2), (1,2), (2,2), (3,2), (3,1), (3,0)),
}
BASE = {"walk": 1., "mantle": 1.75, "fall": .48, "climb": 1.25, "ladder": .88, "up": 1.3,
        "down": .85, "hop": 2.16, "jump": 3.24, "rise": 3.65, "drift": 1.84}
BASE.update(eave1=4.55,eave2=5.35,wallgap=2.6)
BASE.update(crawl=1.35, tuck=2.1, uncurl=1.7, duckladder=1.2)
BASE['jumpcatch']=2.6
BASE['spike_side']=1.5
GRAB_RISE=3  # Common held jump reaches ~3.55 tiles, round down.


def hits_spike(kind,source,trail,spikes):
    """Spikes are directional, never solid. Reject descending sweeps, not side travel.

    The long-spike one-step side approach is checked geometrically by its
    producer and by replay. Do not infer velocity from the final flat step
    of a jump or drift.
    """
    if not spikes or kind=='spike_side':return False
    _,last=source
    descending=False
    for p in trail:
        if p[1]<last:descending=True
        if p in spikes and descending:return True
        last=p[1]
    return False


def low_moves(x,y,air,solid,rung):
    """Transitions involving a 1-tile opening. No unsupported crouch nodes.

    A Bro can tuck from the top of a ladder or the side of a shaft.
    The ceiling corner swept on a turn is neither a jump nor a foothold.
    Both searches use this expansion. Replay checks the geometry separately.
    """
    low = solid(x,y+1)
    supported = solid(x,y-1) or rung(x,y)
    if low and not supported:
        return
    if low and rung(x,y) and air(x,y-1):
        yield 'duckladder', ((x,y-1),)
    if not low and rung(x,y+1) and solid(x,y+2):
        yield 'duckladder', ((x,y+1),)
    for sign in (-1,1):
        u=x+sign
        if not low and solid(u,y) and air(u,y+1) and (solid(x,y+2) or solid(u,y+2)):
            yield 'tuck', ((x,y+1),(u,y+1))
        if not air(u,y) or not (low or solid(u,y+1)):
            continue
        if supported and (air(u,y+1) or solid(u,y-1) or rung(u,y)):
            yield 'crawl', ((u,y),)
        if solid(x,y-1) and air(u,y-1):
            yield 'uncurl', ((u,y),(u,y-1))


def _point(value):
    if len(value) != 2 or not all(isinstance(v, Integral) for v in value):
        raise ValueError("expected integer (x, y)")
    return tuple(map(int, value))


def collision_rows(grid):
    """Build a private foreground using BridgeWithGirders.FirstFrame.

    Bridge immediately below a bridge or a supported roof becomes decoration.
    Inspect the ORIGINAL row above (a top-down rewrite would alternate).
    Include DesertBrick whose prefab is GroundType.Brick. Keep unknown caps
    collidable. This is a spawn-time classification, not a collapse simulation.
    """
    rows=grid[0].tolist()
    caps={1,9,12,13,26,28,30,73}
    for row,above in zip(rows,rows[1:]):
        if 1 in row:
            for x,t in enumerate(row):
                if t==1 and above[x] in caps:row[x]=0
    return rows


def _board(grid):
    if len(grid.shape) != 3 or grid.shape[0] != 2:
        raise ValueError("expected [2,H,W]")
    # A one-cell hard border eliminates wraparound. There is no floor under row zero.
    _, h, width = grid.shape
    w = width + 2
    data = [30]*w
    for row in collision_rows(grid):
        data += [30] + row + [30]
    data += [30]*w
    return data, w, h


def _cost(kind, d, count, rate):
    # One firing interval overlaps movement. No ammunition or total damage limit.
    base = HELD[kind][0][-1][0]+(.36 if HELD[kind][1] else .24) if kind in HELD else BASE[kind]
    if kind in ARCS:
        base = max(1., ARCS[kind][d-1][0], base*d/len(ARCS[kind]))
    return base if not count else max(base, count*rate) + count*rate*.22


class _BreakableMasks(dict):
    """Give only visited solid cells a bit. A mask per map cell was quadratic in area."""
    def __init__(self, tile):
        self.tile = tile
        self.next_bit = 1

    def __missing__(self, p):
        bit = 0
        if self.tile[p] not in AIR:
            bit = self.next_bit
            self.next_bit <<= 1
        self[p] = bit
        return bit


def _search(board, start, goal, profile, *, avoid=(), spikes=None, collect=None, cut_fee=0., intact_mask=None):
    """Optional multi-target pass for the atlas. Keys in collect are landing
    coordinates. A cut penalty changes search priority, never the replay cost.
    As in single-goal search, merging at equal locations can miss other plans.
    """
    tile, w, h = board
    name, rate = PROFILES[profile]
    def pos(x,y):
        return (y+1)*w+x+1
    def xy(p):
        return [p%w-1, p//w-1]
    s, g = pos(*start), pos(*goal)
    targets={pos(*p):p for p in collect} if collect is not None else {g:goal}
    banned={pos(u,v) for u,v in avoid if 0<=u<w-2 and 0<=v<h}
    traps={pos(u,v) for u,v in spikes if 0<=u<w-2 and 0<=v<h} if spikes else set()
    if s in banned or g in banned:return None
    gx, gy = goal
    if rate is None:
        masks = intact_mask if intact_mask is not None else [v not in AIR for v in tile]
        original = 1
    else:
        masks = _BreakableMasks(tile)
        # All bits start set, including cells first visited by a later branch.
        # Each path clears precisely its own broken cells as before.
        original = -1
    arcs = [(kind, sign, tuple(dx*sign + dy*w for dx,dy in ds))
            for kind,ds in ARCS.items() for sign in (1,-1)]
    held = [(k, sign*ds[-1][0], ds[-1][1],tuple(dx*sign+dy*w for dx,dy in ds))
            for k,(ds,_) in HELD.items() for sign in (1,-1)]
    # Frontier labels carry the actual unbroken terrain. Merge only for pruning.
    q = [(0., 0, 0., s, original, None)]
    best = {s: 0.}
    serial = 0
    def clear_low(x,y):
        return (0<=x<w-2 and 1<=y<h-1 and not solid&masks[pos(x,y)])
    def block_low(x,y):
        return 0<=x<w-2 and 0<=y<h and bool(solid&masks[pos(x,y)])
    def rung_low(x,y):
        return 0<=x<w-2 and 1<=y<h-1 and tile[pos(x,y)] in LADDERS
    while q:
        _, _, cost, p, solid, node = heappop(q)
        if cost != best.get(p):
            continue
        if p in targets and ((p//w>1 and solid & masks[p-w]) or tile[p] in LADDERS):
            chain = []
            cursor=node
            while cursor:
                cursor, kind, trail, broken = cursor
                chain.append((kind,trail,broken))
            pts, cuts, actions = [start], [], []
            for kind,trail,broken in reversed(chain):
                pts.extend(xy(t) for t in trail)
                cuts.extend(xy(t) for t in broken)
                actions.append([kind, len(pts)-1])
            plan=dict(name=name, profile=profile, points=[list(pt) for pt in pts],
                      breaks=cuts, actions=actions, cost=round(cost-cut_fee*len(cuts),5))
            if collect is None:return plan
            collect[targets.pop(p)]=plan
            if not targets:return

        x,y = p%w-1, p//w-1
        floor = y > 0 and bool(solid & masks[p-w])
        ladder = tile[p] in LADDERS or tile[p+w] in LADDERS
        wall = ((x>0 and solid & (masks[p-1] | masks[p-1+w])) or
                (x<w-3 and solid & (masks[p+1] | masks[p+1+w])))
        anchor = floor or ladder or wall

        def offer(t, kind, trail, broken=()):
            nonlocal serial
            if banned and not banned.isdisjoint(trail):return
            if traps and not traps.isdisjoint(trail) and hits_spike(
                kind,(x,y),(tuple(xy(v)) for v in trail),spikes):return
            c = cost + _cost(kind, len(trail), len(broken), rate) + cut_fee*len(broken)
            if c >= best.get(t, float('inf')) - 1e-8:
                return
            new = solid
            for b in broken:
                new ^= masks[b]
            best[t] = c
            serial += 1
            dx,dy = abs(t%w-1-gx), gy-(t//w-1)
            heur = 0 if collect is not None else dx + (.55 if dy>0 else .32)*abs(dy)
            heappush(q, (c+heur, serial, c, t, new, (node, kind, trail, broken)))

        crouched = bool(solid & masks[p+w])
        if crouched or (y+2<h and (solid & (masks[p+w-1]|masks[p+w+1]|
                                             masks[p+2*w-1]|masks[p+2*w]|masks[p+2*w+1]))):
            for kind,points in low_moves(x,y,clear_low,block_low,rung_low):
                trail=tuple(pos(*a) for a in points)
                offer(trail[-1],kind,trail)
        if crouched:
            continue
        if traps and floor and y>1:
            for d in (-1,1):
                if spikes.get((x+d,y-1))!='long':continue
                side=p+d
                if (solid & masks[side-2*w] and
                    not solid & (masks[side+w]|masks[side]|masks[side-w])):
                    offer(side-w,'spike_side',(side,side-w))
        if y > 1:
            t = p-w
            if not floor:
                offer(t, 'fall', (t,))
                # A small lateral input during a longer fall, never horizontal flight.
                if y >= 4 and not solid & (masks[p-2*w] | masks[p-3*w]):
                    for sign in (-1,1):
                        landing = p - 3*w + sign
                        if not solid & (masks[landing] | masks[landing+w]):
                            offer(landing, 'drift', (p-w,p-2*w,p-3*w,landing))
            elif rate is not None and tile[t] not in HARD:
                offer(t, 'down', (t,), (t,))
        # Creator's movement envelope. Face the wall, push out underneath
        # the eave, pass the outer edge, and mantle back onto the outer tile.
        if wall and y+4<h and solid&masks[p+2*w]:
            for d in (-1,1):
                if not 0<=x+d<w-2 or not solid&(masks[p+d]|masks[p+w+d]):continue
                if not solid&masks[p+2*w+d]:continue
                for length in (1,2):
                    if not 0<=x-d*length<w-2:break
                    outside=p-d*length
                    if solid & (masks[outside]|masks[outside+w]):break
                    if solid & masks[outside+2*w]:continue
                    lip=outside+d+3*w
                    if not solid & (masks[outside+3*w]|masks[outside+4*w]|masks[lip]|masks[lip+w]):
                        trail=tuple(p-d*j for j in range(1,length+1))+(outside+w,outside+2*w,outside+3*w,lip)
                        offer(lip,'eave'+str(length),trail)
                    break
        if wall and y+2 < h and not solid & masks[p+2*w]:
            for sign in (-1,1):
                if (y+3<h and 0<=x+sign<w-2 and solid&masks[p+sign] and
                    not solid & (masks[p+3*w]|masks[p+w+sign]|masks[p+2*w+sign]) and
                    solid&masks[p+3*w+sign]):
                    offer(p+2*w,'wallgap',(p+w,p+2*w))
                t = p+w+sign
                if solid & masks[p+sign] and not solid & (masks[t] | masks[t+w]):
                    offer(t, 'mantle', (p+w,t))
        if not anchor:
            continue
        for sign in (1, -1):
            t = p+sign
            if best.get(t, float('inf')) <= cost+1:
                continue
            if not (solid & (masks[t] | masks[t+w])):
                offer(t, 'walk', (t,))
            elif rate is not None and tile[t] not in HARD and tile[t+w] not in HARD:
                hit = tuple(k for k in (t, t+w) if solid & masks[k])
                # Don't walk off the only wall supporting the character while drilling.
                if floor or ladder:
                    offer(t, 'walk', (t,), hit)
        if y+2<h and (ladder or wall):
            t = p+w
            if not solid & masks[t+w]:
                offer(t, 'ladder' if ladder else 'climb', (t,))
            elif rate is not None and tile[t+w] not in HARD:
                offer(t, 'up', (t,), (t+w,))
        if y+2>=h or (solid & masks[p+2*w]):
            continue
        # A shaft can begin above the take-off platform. Ascend through clear
        # headroom to the first grip. Do not use the padded border as a wall.
        if floor and not (wall or ladder):
            for up in range(1,GRAB_RISE+1):
                u=p+up*w
                if y+up+1>=h or solid & masks[u+w]:break
                if (tile[u] in LADDERS or tile[u+w] in LADDERS or
                    (x>0 and solid & (masks[u-1]|masks[u+w-1])) or
                    (x<w-3 and solid & (masks[u+1]|masks[u+w+1]))):
                    offer(u,'jumpcatch',tuple(p+j*w for j in range(1,up+1)))
                    break
        # Edge-to-edge held jump. A soft lip on the arc may be shot away.
        if floor and y+4<h:
            for kind,du,dv,offsets in held:
                if not 0<=x+du<w-2 or y+dv<=0:continue
                land=p+offsets[-1]
                if not solid&masks[land-w] or best.get(land,1e12)<=cost+abs(du):continue
                if solid & (masks[land]|masks[land+w]):continue
                missing=0
                for off in offsets:
                    t=p+off
                    if solid & (masks[t]|masks[t+w]):
                        hit=t if solid & masks[t] else t+w
                        if (rate is None or tile[hit] in HARD or hit==land-w or
                            (missing and hit!=missing) or (solid & masks[t] and solid & masks[t+w])):break
                        missing=hit
                else:
                    offer(land,kind,tuple(p+off for off in offsets),(missing,) if missing else ())
        for kind,sign,offsets in arcs:
            if (sign>0 and x>=w-3) or (sign<0 and x<=0):
                continue
            if not floor and not ladder:
                # Only push off a real wall on the opposite side.
                if not 0<=x-sign<w-2 or not solid & (masks[p-sign] | masks[p+w-sign]):
                    continue
            trail = []
            for off in offsets:
                t = p+off
                if solid & (masks[t] | masks[t+w]):
                    break
                trail.append(t)
                if t%w == p%w:
                    continue
                if (solid & masks[t-w] or tile[t] in LADDERS or
                        tile[t+w] in LADDERS or len(trail)==len(offsets)):
                    offer(t, kind, tuple(trail))
    return None


def find_paths(grid, start, goal, *, avoid=(), spikes=None):
    """Find movement candidates. Avoided foot cells never act as supports."""
    start, goal = _point(start), _point(goal)
    avoid=frozenset(_point(p) for p in avoid)
    board = _board(grid)
    tile,w,h = board
    for x,y in (start,goal):
        if not (0<=x<w-2 and 1<=y<h-1):
            return []
        p = (y+1)*w+x+1
        if tile[p] not in AIR or (tile[p-w] in AIR and tile[p] not in LADDERS):
            return []
    candidates = []
    for key in PROFILES:
        path = _search(board,start,goal,key,avoid=avoid,spikes=spikes)
        if path and (not avoid or avoid.isdisjoint(map(tuple,path['points']))) and replay(grid,start,goal,path,spikes=spikes):
            candidates.append(path)
    # Reprice other valid plans too. Allowing damage must never lose a known intact route.
    out = []
    for key,(name,rate) in PROFILES.items():
        choices = []
        for path in candidates:
            if rate is None and path['breaks']:
                continue
            priced = dict(path, name=name, profile=key)
            value = _replay(grid,start,goal,priced,price_only=True,spikes=spikes)
            if value is not False:
                priced['cost'] = round(value,5)
                choices.append(priced)
        if choices:
            out.append(deepcopy(min(choices,key=lambda a:(a['cost'],len(a['breaks'])))))
    return out

def replay(grid,start,goal,path,*,spikes=None):
    """Check the exported trajectory from scratch using (x,y) cells and a mutable copy."""
    try:
        return _replay(grid,_point(start),_point(goal),path,spikes=spikes)
    except (ValueError, TypeError, KeyError, IndexError, OverflowError):
        return False


def _replay(grid,start,goal,path,price_only=False,*,spikes=None):
    fg = collision_rows(grid)
    h,w = len(fg),len(fg[0])
    def at(x,y):
        return fg[y][x] if 0<=x<w and 0<=y<h else None
    def solid(x,y):
        return at(x,y) is not None and at(x,y) not in AIR
    def clear(x,y):
        return at(x,y) in AIR and at(x,y+1) in AIR
    rate = PROFILES[path['profile']][1]
    pts = [_point(p) for p in path['points']]
    if (pts[0]!=start or pts[-1]!=goal
            or any(not 1<=y<h-1 or at(x,y) not in AIR or
                   not (solid(x,y-1) or at(x,y) in LADDERS) for x,y in (start,goal))):
        return False
    if any(not (0<=x<w and 1<=y<h-1) for x,y in pts):return False
    cuts, total, i = [], 0., 0
    for kind,end in path['actions']:
        if not isinstance(end,int) or not i<end<len(pts):
            return False
        x,y = pts[i]
        floor = solid(x,y-1)
        ladder = at(x,y) in LADDERS or at(x,y+1) in LADDERS
        wall = any(solid(x+d,y+k) for d in (-1,1) for k in (0,1))
        u,v = pts[end]
        dx,dy = u-x,v-y
        n = end-i
        old = len(cuts)
        if spikes and hits_spike(kind,(x,y),pts[i+1:end+1],spikes):return False
        if kind in ('crawl','tuck','uncurl','duckladder'):
            # Check the exact sweep in the current, possibly damaged map.
            if any(at(a,b) not in AIR for a,b in pts[i:end+1]):return False
            if kind=='duckladder':
                if n!=1 or dx or abs(dy)!=1 or at(x,max(y,v)) not in LADDERS or not solid(x,max(y,v)+1):return False
            elif kind=='crawl':
                if n!=1 or dy or abs(dx)!=1 or not (floor or at(x,y) in LADDERS):return False
                if not solid(x,y+1) and not solid(u,y+1):return False
                if solid(u,y+1) and not (solid(u,y-1) or at(u,y) in LADDERS):return False
            else:
                if abs(dx)!=1 or n!=2:return False
                if kind=='tuck':
                    if dy!=1 or pts[i+1]!=(x,v) or not solid(u,y):return False
                elif dy!=-1 or pts[i+1]!=(u,y) or not floor:return False
                roof=max(v,y)+1
                if not (solid(x,roof) or solid(u,roof)):return False
        elif not clear(x,y):
            return False
        elif kind=='spike_side':
            if not spikes or spikes.get((u,v))!='long' or not floor or not solid(u,v-1):return False
            if (n!=2 or abs(dx)!=1 or dy!=-1 or pts[i+1]!=(u,y)
                    or not clear(u,y) or not clear(u,v)):return False
        elif kind=='jumpcatch':
            if not floor or dx or not 1<=dy<=GRAB_RISE or n!=dy:return False
            for j in range(1,n+1):
                if pts[i+j]!=(x,y+j) or not clear(x,y+j):return False
            if not any(at(u,k) in LADDERS or solid(u-1,k) or solid(u+1,k)
                       for k in (v,v+1)):return False
        elif kind in HELD:
            arc=HELD[kind][0]
            if not floor or n!=len(arc) or not dx or not solid(u,v-1) or not clear(u,v):return False
            sign=1 if dx>0 else -1
            for j,(a,b) in enumerate(arc,i+1):
                if pts[j]!=(x+a*sign,y+b):return False
                lx,ly=pts[j]
                for cy in (ly,ly+1):
                    if at(lx,cy) in AIR:continue
                    if (rate is None or not solid(lx,cy) or at(lx,cy) in HARD or
                        len(cuts)!=old or (lx,cy)==(u,v-1)):return False
                    cuts.append((lx,cy));fg[cy][lx]=0
        elif kind in ARCS:
            if n>len(ARCS[kind]) or not dx:
                return False
            sign = 1 if dx>0 else -1
            if not (floor or ladder or solid(x-sign,y) or solid(x-sign,y+1)):
                return False
            for j,(ox,oy) in enumerate(ARCS[kind][:n],i+1):
                if pts[j] != (x+sign*ox,y+oy) or not clear(*pts[j]):
                    return False
            if (n<len(ARCS[kind]) and not solid(u,v-1) and
                    at(u,v) not in LADDERS and at(u,v+1) not in LADDERS):
                return False
        elif kind in ('eave1','eave2'):
            size=int(kind[-1])
            if n!=size+4 or dy!=3 or not wall:return False
            side=x-pts[i+1][0]
            if abs(side)!=1 or not (solid(x+side,y) or solid(x+side,y+1)):return False
            if not all(solid(x-side*j,y+2) for j in range(-1,size)):return False
            outer=x-size*side
            route=[(x-j*side,y) for j in range(1,size+1)]
            route.extend([(outer,y+1),(outer,y+2),(outer,y+3),(outer+side,y+3)])
            if pts[i+1:end+1]!=route or not all(clear(a,b) for a,b in route):return False
        elif kind=='wallgap':
            if (pts[i+1:end+1]!=[(x,y+1),(x,y+2)] or not clear(x,y+1) or not clear(x,y+2)
                or not any(solid(x+s,y) and clear(x+s,y+1) and solid(x+s,y+3) for s in [-1,1])):return False
        elif kind=='drift':
            if (n!=4 or abs(dx)!=1 or dy!=-3
                    or pts[i+1:end]!=[(x,y-1),(x,y-2),(x,y-3)]
                    or not all(clear(a,b) for a,b in pts[i+1:end+1])):
                return False
        elif kind=='mantle':
            if (n!=2 or abs(dx)!=1 or dy!=1 or pts[i+1]!=(x,y+1)
                    or not solid(u,y) or not clear(x,y+1) or not clear(u,v)):
                return False
        else:
            if n!=1 or abs(dx)+abs(dy)!=1:
                return False
            target = [(u,b) for b in (v,v+1) if solid(u,b)]
            if kind=='walk':
                if not dx or not (floor or ladder or (wall and not target)):
                    return False
            elif kind=='fall':
                if dy!=-1 or floor:
                    return False
            elif kind=='down':
                if dy!=-1 or not floor:
                    return False
            elif kind=='ladder':
                if dy!=1 or not ladder or target:
                    return False
            elif kind=='climb':
                if dy!=1 or not wall or target:
                    return False
            elif kind=='up':
                if dy!=1 or not (wall or ladder) or not target:
                    return False
            else:
                return False
            for a,b in target:
                if rate is None or fg[b][a] in HARD:
                    return False
                cuts.append((a,b))
                fg[b][a] = 0
            if not clear(u,v):
                return False
        total += _cost(kind,n,len(cuts)-old,rate)
        i = end
    if (i!=len(pts)-1 or not (solid(goal[0],goal[1]-1) or at(*goal) in LADDERS)
            or cuts!=[_point(p) for p in path['breaks']]):
        return False
    return total if price_only else isclose(total,path['cost'],abs_tol=1e-5)
