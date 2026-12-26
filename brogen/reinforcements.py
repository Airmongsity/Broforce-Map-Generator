"""Report initial occupants separately from possible later arrivals.
Coordinates are editor anchors, not current world positions. A parked truck may
move before firing; projected supports must never be treated as static perches.
"""
from collections import defaultdict

def origin(kind,variation):
    if kind=='MookDoor':return 'door'
    if kind=='Vehicle':
        # Keep even an unclassified vehicle in the evidence. A landing
        # can include direct fire, transport, a perch, or any combination.
        return 'truck' if variation==2 else 'vehicle'
    return None

def origins(f,items):
    rows=[]
    for i,(k,v,x,y) in enumerate(items):
        source=origin(k,v)
        if not source:continue
        foot=None
        if 0<=x<f.shape[1] and 0<=y<f.shape[0]:
            if source=='door':foot=y
            else:
                # Vehicle[2] can be drawn above the floor. Record all offsets
                # and do not project through solids, ladders or the map edge.
                z=y
                while z>0 and f[z-1,x]==0:z-=1
                if z>0 and f[z,x]==0:foot=z
        rows.append(dict(index=i,source=source,kind=k,variation=v,x=x,y=y,foot=foot,
                         drop=None if foot is None else y-foot))
    return rows

def support_table(f,items,drop=2):
    table=defaultdict(list)
    for q in origins(f,items):
        if q['drop'] is not None and q['drop']<=drop:table[q['foot']].append(q)
    return table

def in_span(table,y,left,end):
    return [q for q in table.get(y,()) if left<=q['x']<end]

def describe(f,items,path):
    """An anchor crossing is a measurement request, never a sight or hit."""
    rows=origins(f,items)
    main=path.get('main',())
    parts=[main]+[b['alt']for b in path.get('branches',())] if main else []
    for q in rows:
        q['atFoot']=[i for i,ps in enumerate(parts) if any(x==q['x'] and y==q['foot'] for x,y in ps)]
        q['shots']=None
    return rows
