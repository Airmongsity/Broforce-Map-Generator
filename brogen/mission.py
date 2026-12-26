"""Single-player / co-op campaign anchors for generated, trigger-free levels.

Only the ordinary initial deployment is controlled. Deathmatch, checkpoint
respawns and the editor's reload position have separate rules in the game.
"""
from . import objectives

SPAWN_MODE = "Auto"
SPAWN_VARIATION = 1                 # invisible, no cage or half-tile displacement
PASSABLE = frozenset((0, 4, 51, 55, 56, 60, 79))
PERMANENT = frozenset((30, 65))      # Metal and Steel


def _standing(f, x, y):
    h, w = f.shape
    return (0 <= x < w and 1 <= y < h-1 and int(f[y-1, x]) not in PASSABLE
            and not f[y:y+2, x].any())


def _anchors(a, p):
    f = a[0]
    s, t = (tuple(map(int, p[key])) for key in ("start", "goal"))
    for key, point in (("出生", s), ("终点", t)):
        if not _standing(f, *point):
            raise ValueError(f"{key}点 {point} 需要稳定支撑和两格净空。")
    if s[0] <= 0:
        raise ValueError("出生点须离开最左边界，以便游戏结束首次部署。")
    if s == t:
        raise ValueError("出生点与终点重合，请分开手绘路线的首尾。")
    return s, t


def envelope(shape, goal, theme=None):
    """Local evacuation envelope for optional building and object placement.

    The engine sets the helicopter target at (-10,+70) world units or the
    Hell portal at (+16,+112). These small rectangles are conservative planner
    diagnostics around those targets, not Unity collider or AI simulation.
    """
    x, y = map(int, goal)
    h, w = shape[-2:]
    left, right, height = (-1, 2, 8) if theme == "Hell" else (-1, 1, 5)
    region = {(u,v) for u in range(max(0, x+left), min(x+right+1, w))
              for v in range(y, min(y+height+1, h))}
    return region, (y+height >= h or x+left < 0 or x+right >= w)


def _report(a, start, goal, theme, rows=()):
    hell = theme == "Hell"
    region, edge = envelope(a.shape, goal, theme)
    terrain = sorted((u,v,int(a[0,v,u])) for u,v in region if int(a[0,v,u]) not in PASSABLE)
    props = []
    for k,var,u,v in rows:
        if k not in ("Cage","Crate","AmmoCrate","WallOfGuns"):
            continue
        width = 1 if k=="AmmoCrate" else 2
        tall = 3 if k=="WallOfGuns" else 2 if k=="Cage" or (k=="Crate" and var==0) else 1
        bottom = v-int(k=="Cage")
        if any((i,j) in region for i in range(u,u+width) for j in range(bottom,bottom+tall)):
            props.append([k,int(var),int(u),int(v)])
    return dict(start=list(start), goal=list(goal), spawnMode=SPAWN_MODE,
                extraction="portal" if hell else "helicopter",
                targetOffsetWorld=[16,112] if hell else [-10,70],
                clear=not (terrain or props or edge), needsClearance=bool(terrain or props),
                edge=edge, obstructed=[list(t) for t in terrain], props=props,
                permanent=[list(t) for t in terrain if t[-1] in PERMANENT])


def reserve(a, p, theme=None):
    """Declare the two landing sites before population. Keep all upper paths.

    Caves and hand-drawn overpasses can require opening a boarded ceiling in
    play. No route tile is removed, even during a fixed-terrain remix.
    """
    start, goal = _anchors(a, p)
    result = _report(a, start, goal, theme or p.get("theme"))
    p["mission"] = result
    return result


def _rows(a, p):
    s, t = _anchors(a, p)
    x, y = t
    # Prefer a readable neighbour. A shared flag and guard is legal on a
    # one-tile landing and is also common in author levels.
    approach = -1 if s[0] < x else 1
    unavailable = {s}
    for group in p.get("trusses", ()):
        from .trusses import pitch
        for u, lo, hi, _, slot in group["members"]:
            if lo < y+2 and y < hi:
                unavailable.update((u+i,y) for i in range(pitch(slot)))
    side = next((u for u in (x+approach, x-approach, x)
                 if (u,y) not in unavailable and _standing(a[0],u,y)), None)
    if side is None:
        raise ValueError("终点缺少可站立的守卫位置。")
    return [
        dict(type="SpawnPoint", x=s[0], y=s[1], variation=SPAWN_VARIATION, role="出生"),
        dict(type="CheckPoint", x=x, y=y, variation=0, role="最终检查点"),
        dict(type="PureEvil", x=side, y=y, variation=0, role="终点守卫"),
    ]


def prepare(a, p, theme=None):
    """Claim these three objects before optional foes, rewards and scenery."""
    rows = _rows(a, p)
    result = reserve(a, p, theme)
    result["guard"] = [rows[-1]["x"], rows[-1]["y"]]
    return rows


def check(a, p, items, theme=None):
    """Validate the exported positions themselves, independent of object roles."""
    s, t = _anchors(a, p)
    rows = [objectives.as_record(o) for o in items]
    spawns = [(v,x,y) for k,v,x,y in rows if k=="SpawnPoint"]
    if spawns != [(SPAWN_VARIATION, *s)]:
        raise ValueError("出生点须为唯一的原位 SpawnPoint[1]，并与路线起点重合。")
    if [(v,x,y) for k,v,x,y in rows if k=="CheckPoint" and (x,y)==t] != [(0,*t)]:
        raise ValueError("路线终点缺少唯一的可见检查点。")
    summary = objectives.verify(rows, t)
    _,_,u,v = summary["actor"]
    if (u,v)==s or not _standing(a[0],u,v):
        raise ValueError("终点守卫与出生点重合或没有落脚位置。")
    result = _report(a,s,t,theme or p.get("theme"),rows)
    # Keep the same concise coordinate vocabulary in JSON as early planning.
    result.update(summary,guard=[int(u),int(v)])
    return result


def finalize(a, p, items, theme=None):
    """For callers assembling a bare layout. Never silently delete a conflicting actor."""
    out = list(items)
    for record in _rows(a,p):
        if not any(o["type"]==record["type"] and
                   (o["type"]!="CheckPoint" or (o["x"],o["y"])==tuple(p["goal"])) for o in out):
            out.append(record)
    p["mission"] = check(a,p,out,theme)
    return out
