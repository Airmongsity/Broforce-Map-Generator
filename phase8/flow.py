"""Initial fire lanes, possible local contact and positions where a player can stop.
No assumptions about time-to-kill, AI activation or enemy movement."""
from common import *
from pathfinder import _search,_board
from functools import lru_cache
import copy

def isgun(o):return o['type']=='Mook' and o['variation']==3
def main(o):return o['type']=='WallOfGuns' or (o['type']=='Mook' and o['variation'] in MAIN)
def actor(o):return o['type'] in COMBAT
def trace(mask,pts):
    x,y=np.asarray(pts).T
    return mask[y,x]
def where(mask):
    return np.flatnonzero(mask).tolist()
def ranges(hits):
    return [[int(g[0]),int(g[-1])] for g in np.split(hits,np.flatnonzero(np.diff(hits)>1)+1)if len(g)]
def modify(a,r):
    b=a.copy()
    for x,y in r['breaks']:b[0,y,x]=0
    return b
def center(o):return o['x'],o['y']-int(o['type']=='Cage')
class Watch:
    def __init__(self,a,reach=16):
        self.s=Space(a)
        self.reach=reach
        self.Y,self.X=np.indices(a[0].shape)
        self.blank=np.zeros_like(self.s.clear)
        self.cache={}
    def ray(self,x,y,v,k='Mook'):
        key=(x,y,v,k)
        if key in self.cache:return self.cache[key]
        s=self.s;m=self.blank.copy()
        def sweep(u,j,sign,n,radius=0):
            if not (0<=j<s.h):return
            for z in range(u,u+sign*(n+1),sign):
                if not 0<=z<s.w or not s.clear[j,z]:break
                m[max(0,j-1-radius):j+1+radius,z]=True
        if k=='WallOfGuns':
            if v in (6,7):
                z=x+int(v==7)
                # Broad initial fall and first potential roll, never an AI prediction.
                for j in range(y-1,max(-1,y-13),-1):
                    if not s.clear[j,z]:break
                    m[j,max(0,z-1):z+2]=True
                    if s.floor[j,z]:
                        sweep(z,j,-1 if v==6 else 1,8,1)
                        break
            elif v in (8,9):
                sweep(x-1 if v==8 else x+2,y+1,-1 if v==8 else 1,self.reach,2)
        elif v in MAIN:
            for sign in ([-1] if v==13 else [-1,1]):
                sweep(x,y+(v==13),sign,self.reach)
        self.cache[key]=m
        return m
    def line(self,o):return self.ray(*point(o),o['variation'],o['type'])
    def vicinity(self,x,y,rad=3,vertical=2):
        return (abs(self.X-x)<=rad)&(abs(self.Y-y)<=vertical)
    def local(self,o):
        k=o['type'];x,y=point(o)
        if k=='MookDoor':return self.vicinity(x,y,5,2)
        if k=='WallOfGuns':return self.vicinity(x,y,4,4)
        return self.vicinity(x,y,4 if o['variation'] in (1,3,6,13) else 3,2)
    def layers(self,items):
        fire=self.blank.copy();contact=fire.copy()
        for o in items:
            if actor(o):
                contact|=self.local(o)
                if main(o):fire|=self.line(o)
        return fire,contact
    def clear(self,items):
        fire,contact=self.layers(items)
        return self.s.stand&~(fire|contact)
def describe(d,items):
    profiles={}
    for r in d['walks']:
        # Compare first map state, plus a stress case with all cuts of this
        # particular route already open. Crates are never permanent shelter.
        obs=Watch(d['a']);post=Watch(modify(d['a'],r));pts=r['points']
        fire,nearby=obs.layers(items);later,_=post.layers(items)
        safe=obs.s.stand&post.s.stand&Space(d['b']).stand&~(fire|nearby|later)
        pair=safe&(offset(safe,-1,0)|offset(safe,1,0))
        encounters=[]
        for o in items:
            if not main(o):continue
            hits=where(trace(obs.line(o),pts))
            if hits:encounters.append(dict(gun=list(point(o)),v=o['variation'],type=o['type'],at=ranges(hits)))
        profiles[r['profile']]=dict(fire=where(trace(fire,pts)),near=where(trace(nearby,pts)),
             stop=where(trace(pair,pts)),exposedAfterCut=where(trace(later&~fire,pts)),
             encounters=encounters)
    return profiles

def safe_way(d,o,gun):
    """Try to reach the high approach without crossing a future target's lane.
    The auxiliary obstacle grid is ONLY a proposal. Require replay on real grids."""
    start=d['p']['start'];end=o['lip'];b=d['b'];x,y=point(o)
    box=b.copy();box[0,y:y+3,x-1:x+2]=30
    hazard=Watch(d['a'],24).line(gun)
    def clean(r):
        return (r and not trace(hazard,r['points']).any() and
          replay(b,start,end,r) and replay(box,start,end,r) and
          not any(abs(i-x)<=1 and y-1<=j<y+3 for i,j in r['points']))
    if clean(o['approach']):return o['approach']
    # Block only the muzzle row when proposing a detour, not both foot rows.
    j=gun['y']+int(gun['variation']==13)
    aux=b.copy();aux[0,j,hazard[j]]=30
    proposal=_search(_board(aux),start,end,'intact')
    if clean(proposal):return proposal
    return None

def reward_info(d,items):
    o=next((q for q in items if is_suit(q) and 'lip'in q),None)
    if not o:return None
    target=next(m for m in people(items)if list(point(m))==o['use'])
    danger=Watch(d['a'],24)
    route=o['approach']['points'];hits=[p for p in route if danger.line(target)[p[1],p[0]]]
    near=[point(q) for q in people(items) if list(point(q))==o['lip']]
    return dict(mech=point(o),lip=o['lip'],target=o['use'],v=target['variation'],pre=hits,
        crossing=near,via=route,drop=o['drop']['points'],cut=o['cut'],detour=o['approach']['cost'],
        fast=d['walks'][0]['cost'])

class Pacer:
    def __init__(self,d):
        self.d=d;self.items=copy.deepcopy(d['current']);self.rng=np.random.default_rng([d['seed']&0xffffffff,d['edition'],843])
        self.s=Space(d['a']);self.w=Watch(d['a'],24)
        self.Y,self.X=np.indices(self.s.f.shape)
        self.start=np.hypot(self.X-d['p']['start'][0],self.Y-d['p']['start'][1])
        self.end=np.hypot(self.X-d['p']['goal'][0],self.Y-d['p']['goal'][1])
        self.land=self.s.mask([z for gap in d['p']['finish']['gaps'] for z in gap['banks']])
        self.resources=[center(o) for o in self.items if o['type'] in ('AmmoCrate','Cage','CheckPoint')]
        self.fixed=[o for o in self.items if o['type']!='Mook' or o['variation'] in (6,13)]
        self.crew=[o for o in self.items if o not in self.fixed]
        self.frozen=set();self.events=[];self.protect=self.w.blank.copy()
        self.terrain=self.s.stand&self.s.zero&offset(self.s.zero,0,1)
        self.stable=offset(~np.isin(self.s.f,[0,1,4,7,51,55,56,60,61,64,79]),0,-1)
        self.rescue=self.s.mask(self.resources)
        self.reserve=self.s.mask([p for q in self.fixed for p in cells(q)])
        self.space=self.terrain&~self.reserve&~offset(self.reserve,0,1)&~self.land&~offset(self.land,0,1)
        self.firing=strip(self.space,-1,1)&self.stable&(self.start>=12)&(self.end>=5)&~near(self.rescue,2,1)
        self.firing&=(self.X>1)&(self.X<self.s.w-2)&(self.start>=10)
        self.routepoints=self.s.mask([p for r in d['walks']for p in r['points']])
        self.suit=next((q for q in self.items if is_suit(q) and 'lip'in q),None)
        self.old=copy.deepcopy(self.items)
        self.before=reward_info(d,self.items)
        self.note=''
    def protect_reward(self):
        o=self.suit
        if not o:return
        target=next(m for m in people(self.items) if list(point(m))==o['use'])
        self.frozen.add(id(target))
        if target['variation'] in (3,13):
            route=safe_way(self.d,o,target)
            if route and valid_approach(self.d['b'],self.d['p'],dict(o,approach=route),self.items):
                o['approach']=route
            else:self.note='取得机甲前可能先碰到目标'
        else:self.note='同层目标是普通兵'
        x,y=o['lip']
        self.protect[y,x]=True
    def candidates(self):
        blocked=[o for o in self.items if actor(o) and (o in self.fixed or id(o) in self.frozen)]
        immovable=self.s.mask([c for o in blocked for c in cells(o)])
        gunspots=sites(self.firing&~strip(immovable,0,0)&~near(immovable,1,1))
        events=[]
        initial=self.w.layers(self.items)[0]
        for ir,r in enumerate(self.d['walks'][:2]):
            pts=r['points'];n=len(pts)
            if ir and self.d['walks'][0]['points']==pts:continue
            obs=Watch(modify(self.d['a'],r),24)
            safe=self.w.clear(blocked)&obs.clear(blocked)&self.terrain&self.stable&~self.land
            safe&=Space(self.d['b']).stand
            safe&=(self.start>=5)&(self.end>=12)
            rests=[]
            for j,(u,v) in enumerate(pts):
                if j<5 or j>=n-10 or not safe[v,u]:continue
                cells0=[[u,v]]
                for sign in (-1,1):
                    for step in [1,2]:
                        z=u+sign*step
                        if not 0<=z<self.s.w or not safe[v,z]:break
                        cells0.append([z,v])
                if len(cells0)<2:continue
                span=sum(q in cells0 for q in pts[max(0,j-4):j+5])
                rests.append((j,u,v,cells0,span))
            for x,y in gunspots:
                line=self.w.ray(x,y,3)
                lshort=line&(abs(self.X-x)<=14)
                hits=where(trace(lshort,pts))
                if len(hits)<3:continue
                k=hits[0];in_view=[i for i in hits if i-k<=10]
                if len(in_view)<3 or n-k<5 or k<10:continue
                a,b=pts[k]
                if abs(a-x)<4:continue
                # The pause is on different ground or behind a geometry break.
                # A nominal range cut-off on one long bridge is not a pause.
                for j,u,v,zone,span in rests:
                    if not 3<=k-j<=18 or abs(u-x)>18 or abs(v-y)>10:continue
                    if abs(u-x)<2 and abs(v-y)<4:continue
                    danger=line|obs.ray(x,y,3)|self.w.vicinity(x,y,4,2)
                    if trace(danger,zone).any() or trace(line,pts[:j+1]).any():continue
                    if self.protect.any() and (self.protect&danger).any():continue
                    if abs(v-y)<=1 and self.s.clear[y,min(u,x):max(u,x)+1].all():continue
                    near_resource=min([abs(q-u)+2*abs(t-v)for q,t in self.resources]or[99])
                    coverage=sum(bool(trace(lshort,walk['points']).any())for walk in self.d['walks'])
                    before=trace(initial,pts[max(0,j-22):max(1,j-3)]).any()
                    oldguard=any(isgun(o) and point(o)==(x,y)for o in self.crew)
                    walkup=any(abs(t-y)<=1 and abs(q-x)<=5 for q,t in pts[k:k+18])
                    score=(1.2*min(5,len(zone))+1.35*span+.65*min(6,len(in_view))+.9*coverage+2*walkup+1.7*before
                       +2.8*oldguard+max(0,3-near_resource*.5)-.11*abs(k-j-8)-ir*.8
                       +self.rng.uniform(0,1.8)-ir*2.2-2*(j<10))
                    events.append(dict(at=[x,y],rest=[u,v],zone=zone,gate=pts[k],j=j,k=k,profile=r['profile'],score=float(score),ir=ir))
        return sorted(events,key=lambda e:-e['score'])
