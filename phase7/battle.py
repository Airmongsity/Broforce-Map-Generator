"""Place an encounter layer on the fixed Phase 6 terrain and civilian objects."""
from pathlib import Path
import sys
from collections import Counter
import numpy as np
from scipy.ndimage import distance_transform_edt as distance
from arena import Space,offset,strip,sites,near
P=Path(__file__).resolve().parent
SIX=P.parent/'phase6'
sys.path.insert(1,str(SIX))
from campaign import read,dump,sha,generate,choose,find_paths,replay,create_file,check_file,audit_render,template,bf
from contour import finish
from populate import populate
from geometry import occupied
from fields import candidates,estimate

COMBAT={'Mook','MookDoor','WallOfGuns','HellEnemy','Miniboss'}
MAIN={3,6,13}
def point(o):return o['x'],o['y']
def shared_gate(a,b):
    unit,door=(a,b) if a['type']=='Mook' else (b,a)
    return (unit['type']=='Mook' and unit['variation'] in (0,2,4) and
            door['type']=='MookDoor' and unit['y']==door['y'] and abs(unit['x']-door['x'])<=1)
def cells(o):
    k,x,y,v=o['type'],o['x'],o['y'],o['variation']
    # Reserved visual space for themed furniture, not movement collision.
    if 'scenerySpan' in o:
        l,r,h=o['scenerySpan']
        y-=o.get('sceneryRise',0)
        base,feet=o.get('sceneryFoot',(0,0))
        return [(u,b) for u in range(x-l,x+r+1) for b in range(y,y+h)
                if b>=y+base or abs(u-x)<=feet]
    if k=='Cage':y-=1
    l,r,h={'MookDoor':(1,1,3),'WallOfGuns':(0,1,3),'Cage':(0,1,2),
         'CheckPoint':(0,0,3),'PureEvil':(0,0,2),'Crate':(0,1,2 if v==0 else 1),'AmmoCrate':(0,0,1),
         'SpawnPoint':(0,0,2),'Fence':(0,1,1)}.get(k,(0,0,0))
    if k=='Mook':l,r,h={13:(2,0,2),3:(1,1,2),6:(1,1,3),19:(1,1,3),20:(1,1,3),23:(1,1,3)}.get(v,(0,0,2))
    return [(u,b) for u in range(x-l,x+r+1) for b in range(y,y+h)]
def object_at(k,x,y,v,role,**meta):
    return dict(type=k,x=int(x),y=int(y),variation=int(v),role=role,**meta)

def overhead(s,x,y):
    """Vertical approach to a three-cell-tall suit in the intact geometry.
    A clear column isn't evidence of an accessible high platform."""
    approaches=[]
    for u in range(x-1,x+2):
        for v in range(y+3,min(y+14,s.h-1)):
            if not s.room[v,u]:break
            for z in range(max(0,u-3),min(s.w,u+4)):
                if not (s.stand[v,z] or s.lad[v,z]):continue
                if s.room[v,min(z,u):max(z,u)+1].all():
                    approaches.append([z,v,u])
    roof=all(any(not s.clear[v,u] for v in range(y+3,min(y+5,s.h))) for u in range(x-1,x+2))
    thin=[]
    for u in range(x-1,x+2):
        for v in range(y+3,min(y+5,s.h-2)):
            if not s.clear[v,u]:
                if s.room[v+1,u] and s.f[v,u] not in (30,65):thin.append([u,v])
                break
    return dict(roof=roof,perch=approaches[0] if approaches else None,thin=thin)
def overview(seed,kind,a,p):
    # Row zero is the bottom of the BFC grid. Only transmit coarse occupancy.
    f=a[0]
    masks=np.select([np.isin(f,[0,56]),np.isin(f,[4,51,55,60,79]),
                     np.isin(f,[1,7,61,64,74]),np.isin(f,[2,6,9,54,73])],[0,2,3,4],default=1)
    result=dict(type='preview',seed=seed,kind=kind,design=p['routes'],start=p['start'],goal=p['goal'],
                cells=(masks+48).astype('uint8').tobytes().decode('ascii'))
    if 'structure' in p:result['structure']=p['structure']
    return result

def _surface_constraints(a,p,paths,theme):
    """Lock original steps, decks, shafts and bidirectional gap crossings."""
    from itertools import pairwise
    from brogen.mission import envelope

    # A preset may list only the corners of a long floor. A sketch may also
    # have an excavated descent that the independent solver can bypass.
    fixed=near(~np.isin(a[0],(0,2,9,12,13,35)),1,1)
    def keep(x,y):
        fixed[max(0,y-1):y+2,x]=True
    def segment(first,last):
        x,y=first
        u,v=last
        n=max(abs(x-u),abs(y-v),1)
        for i in range(n+1):
            keep(x+round((u-x)*i/n),y+round((v-y)*i/n))
    for route in p['routes']:
        for first,last in pairwise(route['points']):segment(first,last)
    for first,last in p.get('legs',[]):segment(first,last)
    for x,y in envelope(a.shape,p['goal'],theme)[0]:fixed[y,x]=True
    for gap in p['finish']['gaps']:
        for x,y in gap['cut']:keep(x,y)
        for route in gap['routes']:
            for x,y in route['points']:keep(x,y)
    for route in paths:
        for x,y in route['points']:keep(x,y)
    return fixed

def surface_structure(a,p,paths,seed,theme,kind):
    """Test one terrain proposal before any objects or placement fields exist."""
    from brogen.structure import enabled,propose
    from campaign import VOC
    if not enabled():return a,p,paths

    # Keep the design overlay separate from the independent route proofs.
    fixed=_surface_constraints(a,p,paths,theme)
    inputs=dict(p,_fixed=fixed,routes=[*p['routes'],*paths])
    trial,info=propose(a.copy(),inputs,seed,theme,kind)
    if info is None:return a,p,paths
    if info['state']=='original':return a,dict(p,structure=info),paths

    def reject(reason):
        return a,dict(p,structure=dict(state='original',reason=reason)),paths
    if trial.shape!=a.shape or trial.dtype!=a.dtype or trial.max()>=len(VOC):
        return reject('露天地形候选的尺寸或地块编号无效')
    if not np.array_equal(trial[:,fixed],a[:,fixed]):
        return reject('露天地形候选改动了保留的通路或支撑')
    required=[p['walk']] if 'walk' in p else []
    if not check_paths(dict(p=p,paths=required),trial):
        return reject('露天地形候选无法回放手绘路线或双向跨沟动作')
    revised=find_paths(trial,p['start'],p['goal'])
    if not revised or {r['profile'] for r in paths}-{r['profile'] for r in revised}:
        return reject('露天地形候选缺少原图可行的移动方式')
    return trial,dict(p,structure=info),revised

def oldmap(seed,kind,theme,variant=0,mode='standard',sketch=None,emit=None,*,landscape=None):
    kind=choose(seed) if kind=='auto' else kind
    layout_seed=seed
    if landscape and sketch is None:
        from brogen.relief import proposal_seed
        layout_seed=proposal_seed(seed,kind,landscape,theme)
    raw,p=generate(layout_seed,kind,theme)
    if landscape:p['landscape']=dict(theme=landscape,proposal=layout_seed)
    if sketch is None:
        if emit:emit(overview(seed,kind,raw,p))
        a,p,paths=finish(raw,p,layout_seed)
        if landscape:a,p,paths=surface_structure(a,p,paths,seed,landscape,kind)
        placement=paths
    else:
        from sketch import carve
        a,p,paths=carve(raw,sketch,seed)
        # Anchor checkpoints to the drawn traversal even if the solver finds a shortcut.
        placement=[dict(p['walk'],profile='rifle'),*paths[:-1]]
    if emit:emit(overview(seed,kind,a,p))
    items,stats=populate(a,p,placement,seed,theme,variant,mode)
    base=SIX/('tuned' if theme=='Forest' else 'leaf')/(str(seed)+'-'+kind+'.scene.json')
    if not landscape and sketch is None and base.is_file() and not variant and mode=='standard':
        before=read(base);assert before['sha']==sha(a.tobytes())
        assert before['objects']==items
        level=before['level']
    else:level=template(a,theme)
    return dict(a=a,p=p,paths=paths,items=items,seed=seed,kind=kind,theme=theme,level=level,stats=stats,mode=mode)
def screen(data,items):
    support=[o for o in items if o['type'] not in COMBAT and o['type'] not in ('Scaffolding','ScaffoldingBackground') and o.get('layer')!='encounter']
    a,p=data['a'],data['p']
    block=occupied(a,p,support)
    for o in items:
        if o['type']=='WallOfGuns':
            for x,y in cells(o):block[0,y,x]=30
    return block
def check_paths(data,b):
    p=data['p']
    for g in p['finish']['gaps']:
        for i,r in enumerate(g['routes']):
            if not replay(b,g['banks'][i],g['banks'][1-i],r):return False
    return all(replay(b,p['start'],p['goal'],r) for r in data['paths'])

class Director:
    def __init__(self,data,edition=0):
        self.data=data;self.p=data['p'];a=data['a'];self.edition=edition
        self.rng=np.random.default_rng([data['seed']&0xffffffff,edition,71291])
        self.base=[o for o in data['items'] if o['type'] not in COMBAT]
        self.out=[];self.guards=[]
        self.b=screen(data,self.base)
        s=self.s=Space(self.b);f=s.f
        Y,X=np.indices(f.shape);self.Y=Y;self.X=X
        self.dist=lambda x,y:np.hypot(X-x,Y-y)
        self.start=self.dist(*self.p['start']);self.end=self.dist(*self.p['goal'])
        lock=s.mask([z for o in self.base for z in cells(o)])
        self.lock=lock
        self.land=s.mask([z for g in self.p['finish']['gaps'] for z in g['banks']])
        self.trail=s.mask(set(tuple(z) for r in data['paths'] for z in r['points']))
        self.intent=s.mask([z for route in self.p['routes'] for z in route['points']])
        self.terrain=Space(a)
        self.permanent=~np.isin(a[0],[0,1,4,7,51,55,56,60,61,64,79])
        self.foundation=offset(self.permanent,0,-1)
        self.approach=distance(~self.trail)
        self.safe=(self.start>=8)&(self.end>=3)&~self.land
        self.decor=s.mask([point(o) for o in self.base if o['type'] in ('OutdoorDoodad','IndoorDoodad')])
        self.supplies=s.mask([point(o) for o in self.base if o['type'] in ('Cage','AmmoCrate','CheckPoint')])
        self.member=s.mask([point(o)for o in data['items'] if o['type']=='Mook'])
        self.hub=s.mask([point(o)for o in data['items'] if o['type']=='MookDoor'])
        self.n=data['stats']['mooks'];self.nd=data['stats']['doors']
        x,y,vec,_=candidates(a,data['theme']);pr=estimate(vec)
        self.prior={}
        for k in ('MookDoor','Mook'):
            w=np.ones_like(X,float)*.06
            w[y,x]+=np.minimum(8,pr[k]/max(pr[k].mean(),1e-6))
            self.prior[k]=w
        self.access=.55+np.exp(-self.approach/5)
        self.noise=0.68+0.56*self.rng.random(f.shape)
        self.minor=(~self.decor)*.45+.55
    def book(self,o):
        for x,y in cells(o):
            assert not self.lock[y,x],(o,x,y)
            self.lock[y,x]=True
        self.out.append(o)
    def pick(self,mask,score):
        ys,xs=np.where(mask)
        if not len(xs):return
        v=score[ys,xs]
        if v.sum()<=0:return
        i=self.rng.choice(len(v),p=v/v.sum())
        return int(xs[i]),int(ys[i])
    def gates(self):
        s=self.s
        open3=strip((~self.lock)&s.zero,-1,1,0,2)
        mask=open3 & strip(self.safe & s.stand & s.wall & self.foundation,-1,1)&~near(self.supplies,2,1)
        level=near(s.mouth,3)
        # Favor nearby landings inside a continuous wall, with one clear
        # approach at minimum. No "exit direction" field exists in the BFC.
        weight=(self.prior['MookDoor']**.6*self.access*self.noise*self.minor*
            (1+level*2.9+near(s.mouth,5)*.5)*(1+1.25*(np.minimum(s.lw,s.rw)>=2))*
            (1+.65*s.ceiling)*(1+.28*self.hub))
        side={d:offset(s.room&~self.lock,d*2,0)&offset(s.room&~self.lock,d*3,0) for d in [-1,1]}
        mask&=side[-1]|side[1]
        best=[]
        for attempt in range(5):
            possible=mask.copy();chosen=[]
            for i in range(self.nd):
                pt=self.pick(possible,weight)
                if not pt:break
                x,y=pt;chosen.append(pt)
                possible&=(self.dist(x,y)>=max(7,12-attempt*2))
            if len(chosen)>len(best):best=chosen
            if len(best)==self.nd:break
        if len(best)<self.nd:
            best=[point(o)for o in self.data['items']if o['type']=='MookDoor']
        for x,y in best:
            links=sites(s.mouth&(self.Y==y)&(abs(self.X-x)<=5))
            self.book(object_at('MookDoor',x,y,0,'梯口增援' if links else '楼层增援',links=links))
    def weapons(self):
        if self.data['mode'] in ('scenery','quiet'):return
        s=self.s;f=s.f
        # The two-by-three collider is treated as solid, even in fire modes.
        # A locked sketch can be much longer than the independent fastest
        # path. Its recorded trace contains foot cells, not movement actions.
        # Reserve those volumes for permanent weapon bodies as for crates.
        free=s.zero&~self.lock&~self.decor&self.safe&~self.land
        trace=self.data.get('protected')
        if trace:
            for x,y in trace['points']:free[y:y+2,x]=False
        body=strip(free,0,1,0,2)
        supported=strip(self.foundation,0,1)
        side=offset(self.permanent,-1,0)|offset(self.permanent,2,0)
        mask=body&(side|supported)&(self.start>13)&(self.end>6)&~near(self.supplies,3,3)
        mask&=(self.X>=3)&(self.X<s.w-4)&(self.Y>=4)
        options=[]
        for x,y in sites(mask):
            def offer(v,role,score,dest):
                if score>0:options.append((score*self.rng.lognormal(0,.43),x,y,v,role,dest))
            if side[y,x] and not f[y-2:y,x:x+2].any():
                for dy in range(3,min(y,9)+1):
                    yy=y-dy
                    if s.stand[yy,x:x+2].any():
                        roll=[int(s.lf[yy,x]),int(s.rf[yy,x+1])]
                        good=[d for d in range(2) if roll[d]>=2 and s.stand[yy,x+d]]
                        if good:
                            ds=good if len(good)==1 or self.rng.random()<.6 else [int(self.rng.choice(good))]
                            score=1.5+1.1*(self.approach[yy,x]<=4)+.9*near_by(s.mouth,x,yy,4,1)
                            offer([6+d for d in ds],'下层双向锯' if len(ds)>1 else '下层单向锯',score,[x,yy])
                        break
                    if not s.clear[yy,x:x+2].all():break
            if supported[y,x] or side[y,x]:
                for d in [-1,1]:
                    edge=x+int(d==1)
                    if not supported[y,x] and not self.permanent[y,x+1-edge+x-d]:continue
                    far=(s.l1 if d<0 else s.r1)[y,edge]
                    if far<6 or not s.clear[y+1:y+3,edge+d].all():continue
                    # Start of the flight must point into free space with a
                    # plausible approach. It is not the flight of a homing rocket.
                    lane=[edge+d*i for i in range(1,min(14,far)+1)]
                    heights=self.terrain.stand[y:y+3,lane]
                    if heights.sum()<3:continue
                    track=self.trail[y:y+3,lane].any()
                    entry=s.mouth[y:y+3,lane].any()
                    if not (entry or track or self.intent[y:y+3,lane].any()):continue
                    score=(.6+min(10,heights.sum())*.1+1.25*track+
                        .8*entry+.9*(not s.clear[y,x+1-edge+x-d]))
                    offer([8 if d<0 else 9],'向左火箭' if d<0 else '向右火箭',score,[lane[-1],y+1])
        # Use a single budget slot for a paired saw. No compulsory wall.
        limit=min(3,max(0,int(self.n/15+self.rng.random())))
        placed=[]
        for score,x,y,vs,role,dest in sorted(options,reverse=True):
            if len(placed)>=limit:break
            if any(np.hypot(x-u,y-v)<18 for u,v in placed):continue
            if vs[0]>=8 and any(o['type']=='WallOfGuns' and o['variation']>=8 for o in self.out):continue
            cand=self.b.copy();cand[0,y:y+3,x:x+2]=30
            if not check_paths(self.data,cand):continue
            block=[object_at('WallOfGuns',x,y,v,role,target=dest)for v in vs]
            self.book(block[0]);self.out.extend(block[1:]);placed.append((x,y))
            self.b=cand
        self.s=Space(self.b)
    def frontage(self,h):
        """A visible crossing is more useful than the same length of empty skyline."""
        s=self.s
        # Sample approaches in both route layers. A player at standing height
        # or one tile lower may enter this horizontal band.
        evidence=(3.8*self.trail+1.3*self.intent+1.2*s.mouth+.5*s.edge)
        evidence=np.maximum(offset(evidence,0,h),offset(evidence,0,h-1))
        clear=offset(s.clear,0,h)
        value=np.zeros_like(self.access)
        for d in [-1,1]:
            span=np.ones_like(clear)
            for n in range(1,15):
                span&=offset(clear,n*d,0)
                if n>=2:value=np.maximum(value,span*offset(evidence,n*d,0))
        return .36+value
    def lineup(self):
        if self.n==0:return
        s=self.s;rng=self.rng
        self.pacing=np.ones_like(self.access)
        count=0
        def available():
            return (s.zero&offset(s.zero,0,1)&~self.lock&offset(~self.lock,0,1)&s.stand&self.safe&
                   np.isin(self.data['a'][0],(0,56))&~offset(s.f==30,0,-1)&(self.data['a'][0]==s.f))
        # Never put a unit on top of a newly placed crate or a wall weapon.
        ground=self.terrain.stand
        def valid():return available()&ground
        self.gatesites=s.mask([point(o)for o in self.out if o['type']=='MookDoor'])
        defend=self.foundation & (self.start>10)
        def assign(pt,v,text,**fields):
            nonlocal count
            x,y=pt
            self.book(object_at('Mook',x,y,v,text,**fields));count+=1
            self.pacing*=1-.81*np.exp(-((self.X-x)/6.)**2-((self.Y-y)/2.7)**2)
        priority=self.access*self.minor*self.noise*(self.prior['Mook']**.44)
        # A protected mech is optional. Open high ground is a takeover
        # opportunity; never credit an exposed suit as dependable fire.
        heavy=max(1,int(round(self.n*rng.uniform(.115,.195)))) if self.n>=6 else 0
        if self.n>=18 and self.data['mode']!='quiet' and rng.random()<.22:
            mask=strip(valid()&defend&s.zero&offset(s.zero&~self.lock,0,2),-1,1)&(self.start>=15)&~near(self.supplies,5,2)
            mask&=(np.maximum(s.l1,s.r1)>=7)&(self.end>=6)
            secure=np.zeros_like(mask)
            for x,y in sites(mask):
                test=overhead(self.terrain,x,y)
                if (test['roof'] and test['perch'] is None and not test['thin'] and
                        all(self.permanent[y+3:y+5,u].any() for u in range(x-1,x+2))):
                    secure[y,x]=True
            pt=self.pick(secure,priority*self.frontage(1))
            if pt:
                assign(pt,6,'有顶机甲',overhead=overhead(self.terrain,*pt));heavy-=1
        if heavy>0 and self.n>=13 and rng.random()<.75:
            # Reserve the barrel two cells left. The line runs one row
            # ABOVE the standing row. Long empty sky alone is not useful.
            mask=strip(valid()&defend,-2,0)&(s.l1>=7)&(self.start>=14)&(self.end>=5)&~near(self.supplies,4,1)
            reach=np.zeros_like(priority)
            for x,y in sites(mask):
                cols=range(max(x-s.l1[y,x],x-16),x-3)
                usable=ground[y,cols]|s.mouth[y,cols]
                reach[y,x]=float(usable.sum()>=2)*(1+1.8*s.mouth[y,cols].any()+1.5*self.trail[y,cols].any())*min(15,s.l1[y,x])
            pt=self.pick(mask,priority*self.pacing*reach)
            if pt:assign(pt,13,'左向机枪工事');heavy-=1
        fronts=[];contact=self.frontage(0)
        for _ in range(heavy):
            mask=strip(valid(),-1,1)&defend&(self.start>=11)&(self.end>=4)
            mask&=(np.maximum(s.l,s.r)>=4)&~near(self.supplies,2,1)
            weight=priority*self.pacing**2*(1+near(s.mouth,3)*2.0+.65*near(self.gatesites,5))*(1+.33*s.wall)
            pt=self.pick(mask,weight*contact)
            if not pt:break
            assign(pt,3,'机枪兵');fronts.append(pt)
        # A partner may stand a few columns ahead on the same approach.
        for x,y in fronts:
            if count>=self.n or rng.random()>.76:continue
            relation=(self.Y==y)&(self.X>=x-int(s.l[y,x]))&(self.X<=x+int(s.r[y,x]))&(abs(self.X-x)<=4)
            pt=self.pick(valid()&relation,priority*np.where(self.X<x,2.2,1))
            if pt:assign(pt,int(rng.choice([0,2,4,2])),'机枪组前哨',partner=[x,y])
        while count<self.n:
            mask=valid()
            if not mask.any():break
            prev=s.mask([point(o)for o in self.out if o['type']=='Mook'])
            anchor=mask&~near(prev,1,0)
            if not anchor.any():anchor=mask
            pt=self.pick(anchor,priority*self.pacing*(1+1.2*near(s.mouth,3)+.6*near(self.gatesites,4)))
            if not pt:break
            x,y=pt
            choices=[0,0,0,0,0,0,2,2,4,4,5]
            if self.start[y,x]>13 and not near_by(self.supplies,x,y,5,2) and self.end[y,x]>6:choices.append(1)
            assign(pt,int(rng.choice(choices)),'楼层驻守' if s.wall[y,x] else '露天警戒')
            if count>=self.n or rng.random()>.62:continue
            relation=(self.Y==y)&(self.X>=x-int(s.l[y,x]))&(self.X<=x+int(s.r[y,x]))&(abs(self.X-x)<=3)
            other=self.pick(valid()&relation,priority)
            if other:assign(other,int(rng.choice([0,0,0,0,4,4,2,5])),'同层小队',partner=[x,y])
    def sentries(self):
        # Permit infantry in the door's foreground. Draw only from
        # neighbours already on its approach. Keep paired squads together.
        rng=np.random.default_rng([self.data['seed']&0xffffffff,self.edition,71319])
        occupied={p:o for o in self.base+self.out for p in cells(o) if o['type']!='MookDoor'}
        used=set()
        for door in self.out:
            if door['type']!='MookDoor' or rng.random()>=.68:continue
            x,y=point(door)
            options=[]
            for q in self.out:
                if q['type']!='Mook' or q['variation'] not in (0,2,4) or id(q) in used:continue
                u,t=point(q)
                if t!=y or not 2<=abs(u-x)<=4 or not self.s.room[y,min(x,u):max(x,u)+1].all():continue
                partners=[m for m in self.out if m.get('partner')==[u,t] or list(point(m))==q.get('partner')]
                for z in (x,x+(1 if u>x else -1)):
                    if not self.safe[y,z] or self.land[y+1,z] or self.decor[y,z]:continue
                    if any(abs(m['x']-z)>4 for m in partners):continue
                    if any(c in occupied for c in cells(dict(q,x=z))):continue
                    if not self.terrain.stand[y,z] or not self.terrain.zero[y:y+2,z].all():continue
                    options.append((q,z,partners,(.34 if z==x else 1.)/abs(u-z)))
            if not options:continue
            weights=np.array([e[3] for e in options])
            q,z,partners,_=options[int(rng.choice(len(options),p=weights/weights.sum()))]
            for m in partners:
                if m.get('partner')==list(point(q)):m['partner']=[z,y]
            for c in cells(q):occupied.pop(c)
            q.update(x=z,role='门前驻兵',gate=[x,y])
            for c in cells(q):occupied[c]=q
            used.add(id(q))
    def run(self,shared=True):
        self.gates();self.weapons();self.lineup()
        if shared:self.sentries()
        return self.base+self.out

def near_by(m,x,y,w,h):
    return bool(m[max(0,y-h):y+h+1,max(x-w,0):x+w+1].any())
