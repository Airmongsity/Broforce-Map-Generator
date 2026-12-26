"""Local A/B generation, validation and exports for Phase 7."""
from battle import *
from reward import offer_reward,valid_approach,is_suit
from campaign import file_for
from collections import Counter
import argparse,shutil
def verify(data,items):
    if data['p'].get('trusses'):
        from brogen.trusses import verify as check_structure
        check_structure(data['a'],data['p']['trusses'],items)
    if any(o.get('layer')=='encounter' for o in items):
        from brogen.encounters import validate
        validate(data,items)
    items=[o for o in items if o.get('layer')!='encounter']
    a=data['a'];p=data['p']
    assert [o for o in items if o['type'] not in COMBAT]==[o for o in data['items'] if o['type'] not in COMBAT]
    s=Space(a);b=screen(data,items);post=Space(b)
    assert check_paths(data,b)
    seen={};slots=set();land={tuple(u)for g in p['finish']['gaps'] for u in g['banks']}
    for o in items:
        x,y=point(o);k=o['type'];v=o['variation']
        if k not in COMBAT:
            for i in cells(o):seen[i]=o
            continue
        for u,q in cells(o):
            assert 0<=u<s.w and 0<=q<s.h and s.zero[q,u],(u,q,o)
            if (u,q) in seen:
                other=seen[u,q]
                assert shared_gate(o,other) or (k==other['type']=='WallOfGuns' and point(o)==point(other) and {v,other['variation']}=={6,7}), (o,other)
            seen[u,q]=o
            assert (u,q) not in land
        if k=='MookDoor':
            assert s.wall[y,x-1:x+2].all() and s.stand[y,x-1:x+2].all()
        if k=='Mook':
            assert s.stand[y,x]
            if v==13:assert post.l1[y,x]>=7
            if v==6 and 'approach' in o:
                assert valid_approach(b,p,o,items)
            elif v==6:
                risk=overhead(s,x,y);assert risk['roof'] and not risk['perch'] and not risk['thin']
        if k=='WallOfGuns':
            slots.add((x,y))
            firm=~np.isin(a[0],[0,1,4,7,51,55,56,60,61,64,79])
            assert firm[y-1,x:x+2].all() or firm[y,x-1] or firm[y,x+2]
            if v in (6,7):assert not b[0,y-2:y,x:x+2].any(),o
            if v in (8,9):assert (post.l1[y,x] if v==8 else post.r1[y,x+1])>=6,o
    c=Counter(o['type']for o in items)
    assert c['MookDoor']==data['stats']['doors']
    return len(slots)
def solid_lines(b,items):
    s=Space(b)
    lines=[]
    for i,o in enumerate(items):
        k=o['type'];v=o['variation'];x,y=point(o)
        if k=='Mook' and v in MAIN:
            h=int(v!=3);dirs=[-1] if v==13 else [-1,1]
            for d in dirs:
                dr={(-1,0):s.l,(1,0):s.r,(-1,1):s.l1,(1,1):s.r1}
                n=int(min(16,dr[d,h][y,x]))
                if n>=2:lines.append([i,x,y+h,x+n*d,y+h,'gun'])
        if k=='WallOfGuns':
            if v in (6,7):
                u=x+int(v==7)
                end=y-1
                while end>0 and s.clear[end-1,u] and end>y-8:end-=1
                lines.append([i,u,y,u,end,'saw'])
            else:
                d=-1 if v==8 else 1;u=x+int(v==9)
                lines.append([i,u,y+1,u+min(6,int(s.l1[y,x] if v==8 else s.r1[y,x+1]))*d,y+1,'rocket'])
    return lines
