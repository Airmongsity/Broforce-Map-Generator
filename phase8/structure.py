"""Reconcile overlapping terrain passes on the generated grid, before encounter planning.
The only writes are to a fresh copy. IDs refer to data/tiles.json, not Unity enums."""
import numpy as np
from arena import Space,sites,offset
BRIDGE=(1,7)
EARTH=(12,13,35)
WALL=(2,9)
def defects(a):
    s=Space(a);f=s.f
    deck=np.isin(f,BRIDGE)
    lone=deck&~offset(deck,1,0)&~offset(deck,-1,0)
    bottom=s.lad&s.floor&s.room
    narrow=bottom&~offset(s.room,1,0)&~offset(s.room,-1,0)
    return sites(lone),sites(narrow)
def fix(a,protected=()):
    out=a.copy();s=Space(a);f=s.f
    edits=[]
    def change(x,y,v,reason):
        old=int(out[0,y,x])
        if old==v:return
        edits.append(dict(x=x,y=y,old=old,new=v,reason=reason))
        out[0,y,x]=v
    # A later support can bisect an otherwise continuous ladder. Require
    # actual rungs above and below. A lone rung in a drop is not proof.
    for x,y in sites(np.isin(f,WALL)&offset(s.lad,0,-1)&offset(s.lad,0,1)):
        if (x,y) in protected or f[y-1,x]!=f[y+1,x]:continue
        cap=y+2
        if cap>=s.h:continue
        if not s.clear[cap,x]:
            if int(f[cap,x]) not in WALL or (x,cap) in protected or cap+1>=s.h or not s.clear[cap+1,x]:continue
            change(x,cap,0,'ladder_head')
        change(x,y,int(f[y-1,x]),'ladder_split')
    if edits:
        s=Space(out.copy());f=s.f
    single,narrow=defects(out)
    for x,y in single:
        adj=[int(f[y,z])for z in (x-1,x+1)if 0<=z<s.w]
        soil=y>0 and int(f[y-1,x]) in EARTH
        side=[v for v in adj if v in WALL+EARTH]
        if len(side)==2 and side[0]==side[1]:v=side[0]
        elif soil and any(v in EARTH for v in adj):v=13
        elif any(v in WALL for v in side):v=next(v for v in side if v in WALL)
        elif side:v=side[0]
        else:v=13 if soil else 9
        change(x,y,v,'single_deck')
    for x,y in narrow:
        # Only reopen a like-for-like side passage to an existing same-height
        # landing. Never cut an intentional deep shaft just to reach the sky.
        for sign in (-1,1):
            gap=[]
            for n in range(1,5):
                i=x+n*sign
                if not 0<i<s.w-1:break
                # A neighboring ladder mouth can also be a usable exit.
                if s.room[y,i] and (s.floor[y,i] or s.lad[y-1,i]):
                    if gap and all((u,j) not in protected for u,j in gap):
                        for u,j in gap:change(u,j,0,'ladder_base')
                    break
                if not s.floor[y,i]:break
                if any(int(t) not in (0,2,9,56) for t in f[y:y+2,i]):break
                gap.extend((i,j) for j in (y,y+1) if not s.clear[j,i])
    return out,edits
