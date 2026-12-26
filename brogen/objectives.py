"""Campaign objectives shared by initial casts, layout search and re-seating.

Only the visible checkpoint types and deterministic variants considered here
are covered. This is for generated no-trigger campaigns, not a replacement for
the mission logic in arbitrary Workshop maps.
"""

FLAGS=frozenset(('CheckPoint','HorizontalCheckPoint','VerticalCheckPoint',
                 'CheckPointRunHorizontal','CheckPointRunVertical','CheckPointRunDescent'))
EVIL=frozenset((('Mook',16),('PureEvil',0),('PureEvil',2)))
RADIUS=64

def as_record(obj):
    if isinstance(obj,dict):
        return obj['type'],obj['variation'],obj['x'],obj['y']
    return obj

def flags(objects):
    return tuple((x,y) for k,v,x,y in map(as_record,objects) if k in FLAGS)

def distance(x,y,flag):
    # Map.GetNearestEvilUnit at first CheckPoint.Update, before settling.
    # Same expression works for a scalar seat or a numpy proposal array.
    return 16*abs(x-flag[0])+abs(16*(y-flag[1])+6)

def guard_clear(x,y,checkpoints):
    ok=True
    for q in checkpoints:
        ok=ok & (distance(x,y,q)>=RADIUS)
    return ok

def links(objects):
    """All potential bindings. Ambiguous owners are rejected, not tie-broken."""
    rows=list(map(as_record,objects))
    actors=[r for r in rows if r[:2] in EVIL]
    return [(q,u) for q in flags(rows) for u in actors if distance(*u[2:],q)<RADIUS]

def verify(objects,goal=None):
    rows=list(map(as_record,objects))
    bound=links(rows)
    if goal is None:
        if bound:raise ValueError(f'普通检查点会变成终点旗 {bound}')
        return
    target=tuple(goal)
    if any(k=='PureEvil' and (k,v) not in EVIL for k,v,x,y in rows):
        raise ValueError('未验证的终点角色')
    if len(bound)!=1 or bound[0][0]!=target or bound[0][1][0]!='PureEvil':
        raise ValueError(f'终点旗与预期不符 {target} / {bound}')
    if sum(k=='PureEvil' for k,_,_,_ in rows)!=1:
        raise ValueError('要求唯一的终点角色')
    return dict(flag=list(target),actor=list(bound[0][1]),checkpoints=len(flags(rows))-1)
