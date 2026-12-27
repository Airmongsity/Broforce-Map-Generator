"""Shared inference for the workbench. See train_placement.py and calibrate.py."""
import numpy as np
from .placement import ART, ENV, features, model, predict, signature
from .native import envelopes
from . import objectives

OLD={'Mook','MookDoor','WallOfGuns'}
SPECIAL={'HellEnemy','Miniboss'}
AIR=(0,4,51,55,56,60,79)
BRIDGE=(1,7,61,64,74)



def specialize(d,groups,alternatives=()):
    """Retire draft art and ordinary infantry before sampling from the model.
    Keep the existing tactical anchors and A/B interventions intact.
    """
    def key(q):
        return q['type'],q['variation'],q['x'],q['y']
    def replaceable(q):
        return (q['type']=='Mook' and q['variation'] not in (3,6,13)
                and not any(tag in q for tag in ('gate','lip','approach')))
    shared=set.intersection(*({key(q)for q in g if replaceable(q)} for g in groups))
    protect={tuple(q[k])for g in groups for q in g for k in ('use','lip') if k in q}
    def keep(q):
        return q['type'] not in ART and (key(q) not in shared or (q['x'],q['y']) in protect)
    for g in groups:
        g[:]=[q for q in g if keep(q)]
        for q in g:
            if 'partner' in q and not any((z['x'],z['y'])==tuple(q['partner']) and z['type']=='Mook' for z in g):
                q.pop('partner')
    d['items']=[q for q in d['items'] if q['type'] not in ART]

def composition(grid,theme,rng):
    """Local empirical distribution of density and occurrence by map signature."""
    t=model('composition')
    query=np.asarray(signature(grid,theme))
    subset=np.flatnonzero(t['sig'][:,ENV.index(theme)])
    vectors=t['sig'][subset,len(ENV):]
    d=(vectors-query[len(ENV):])/np.maximum(vectors.std(0),1e-5)
    # One vote per family. A family with many editions has no extra chance
    # of displacing its neighbors. Pick its edition uniformly within theme.
    grouped={}
    for i in subset[np.argsort((d*d).sum(1),kind='stable')]:
        grouped.setdefault(t['family'][i],[]).append(i)
    nearest=[v[0] if len(v)==1 else int(rng.choice(v))for v in list(grouped.values())[:48]]
    counts=t['counts'][nearest]
    # Bootstrap a small ensemble jointly for actors and art, so high-density
    # outliers do not dictate the result. Sparse events retain empirical odds.
    stations=np.expm1(t['sig'][nearest,-1]).clip(1)
    relative=counts/stations[:,None]*np.expm1(query[-1])
    bag=rng.integers(len(nearest),size=5)
    amount=np.rint(np.median(relative[bag],axis=0)).astype(int)
    out=dict(zip(t['names'],amount.tolist()))
    # In a combat request, a reference with no compatible enemies (e.g.
    # all-Mook Hell) cannot supply an encounter density. Scenery skips actors.
    for key in ('soldier','demon'):
        vals=relative[:,t['names'].tolist().index(key)]
        if not out[key] and np.any(vals>0):
            out[key]=round(float(np.median(vals[vals>0])))
    art=model('inventory')
    bins=art['counts'][nearest][bag].astype(float)
    # Pool within-map proportions, not raw count sums. A map with 300
    # hanging chains should not count 300 times as much as other maps.
    prob=(bins/bins.sum(1,keepdims=True).clip(1)).sum(0)
    if prob.sum()>0:
        out['art']=dict(zip(art['names'],rng.multinomial(out[theme],prob/prob.sum()).tolist()))
    else:out['art']={}
    for name in ('chief','wire'):
        out[name]=int(counts[bag[0],t['names'].tolist().index(name)]>0)
    return out

def rect(mask,x,y,w,h):
    """All cells of each axis-aligned support/clearance query must exist."""
    H,W=mask.shape
    valid=(x>=0)&(y>=0)&(x+w<=W)&(y+h<=H)
    x=x.clip(0,max(0,W-w));y=y.clip(0,max(0,H-h))
    s=np.pad(mask.astype(np.int32),((1,0),(1,0))).cumsum(0).cumsum(1)
    return valid&(s[y+h,x+w]-s[y,x+w]-s[y+h,x]+s[y,x]==w*h)

class Site:
    def __init__(self,d,roster,alternatives,other_units):
        from battle import cells,screen
        self.t=d['theme'];self.mode=d['mode']
        self.rng=np.random.default_rng([d['seed']&0xffffffff,d.get('edition',0)&0xffffffff,95831])
        self.grids=[d['a'],*alternatives]
        self.blocks=[screen(dict(d,a=a),roster)for a in self.grids]
        self.empty=np.logical_and.reduce([a[0]==0 for a in self.grids])
        self.solid=np.logical_and.reduce([~np.isin(a[0],AIR)for a in self.grids])
        self.hard=self.solid&np.logical_and.reduce([~np.isin(a[0],BRIDGE) for a in self.grids])
        self.wall=np.logical_and.reduce([a[1]!=0 for a in self.grids])
        self.outside=np.logical_and.reduce([a[1]==0 for a in self.grids])
        self.h,self.w=self.empty.shape
        self.land=self.empty&np.roll(self.hard,1,axis=0)
        self.land[0]=False
        self.taken=np.zeros_like(self.solid)
        self.p=d['p'];self.out=[]
        self.start=self.p['start'];self.end=self.p['goal']
        self.checkpoints=objectives.flags([*roster,*other_units])
        for o in [*roster,*other_units]:
            x,y=o['x'],o['y']
            for u,v in cells(o):
                if 0<=u<self.w and 0<=v<self.h:self.taken[v,u]=True
            if o['type'] in ('TreeBushes','TreeBackground','TreeBushBackground','ScaffoldingBackground'):
                self.taken[y:y+2,x]=True
        for x,y in [self.start,self.end,*[p for gap in self.p['finish']['gaps']for p in gap['banks']]]:
            self.taken[y:y+2,x]=True
        self.budget=composition(d['a'],self.t,self.rng)
        self.box=envelopes(self.t)
        self.y,self.x=np.nonzero(self.empty&~self.taken)
        self.lookup=np.full(self.empty.shape,-1,dtype=np.int32)
        self.lookup[self.y,self.x]=np.arange(len(self.x))
        anchors=[(q['type'],q['variation'],q['x'],q['y']) for q in roster]
        self.X=features(d['a'],self.t,anchors,self.x,self.y)
        self.context=2*ENV.index(self.t)+((self.X[:,12]==1)&~np.isin(self.X[:,10],AIR)).astype(int)
        self.safe=np.hypot(self.x-self.start[0],self.y-self.start[1])>=8
        for x,y in d.get('_respite',[]):self.safe&=(self.x!=x)|(self.y!=y)
        self.roster=roster

    def valid(self,b):
        x=self.x-b.left;y=self.y-b.rise;w=1+b.left+b.right
        fit=rect(self.empty&~self.taken,x,y,w,b.height)&(x>=1)&(x+w<self.w)&(y>=1)
        if b.support=='air':return fit
        if b.support=='wall':return fit&rect(self.wall,x,y,w,b.height)
        if b.support=='ceiling':return fit&rect(self.solid,x,y+b.height,w,1)
        fit&=rect(self.hard,x,y-1,w,1)
        if b.support=='indoor':fit&=rect(self.wall,x,y,w,b.height)
        if b.support in ('outside','road'):fit&=rect(self.outside,x,y,w,b.height)
        if b.support=='road':fit&=rect(self.hard,x,y-3,w,3)
        return fit

    def draw(self,name,number,inventory=None,*,outdoors=None):
        if number<=0 or not len(self.x):return
        t=model(name)
        pairs=[(j,self.box[m]) for j,m in enumerate(t['labels']) if m in self.box]
        if outdoors is not None:
            pairs=[(j,b)for j,b in pairs if t['labels'][j] not in outdoors.managed]
        if not pairs:return
        cache={box:self.valid(box) for box in {b for _,b in pairs}}
        actor=name!=self.t
        fit=np.column_stack([cache[b] for j,b in pairs])
        for col,(j,_) in enumerate(pairs):
            k,v=t['labels'][j].split('#')
            if (k,int(v)) in objectives.EVIL:
                fit[:,col]&=objectives.guard_clear(self.x,self.y,self.checkpoints)
        if actor:fit&=self.safe[:,None]
        ids=np.flatnonzero(fit.any(1))
        if not len(ids):return
        t,q=predict(name,self.X[ids])
        cal=model('calibration')
        alpha,power=cal[name+'_mix']
        local=q+1.e-5
        marks=alpha*local/local.sum(1,keepdims=True)+(1-alpha)*cal[name][self.context[ids]]
        # Joint score for cell and native variant, before clearance rejection.
        cols=np.array([j for j,b in pairs])
        score=marks[:,cols]*q.sum(1,keepdims=True)*fit[ids]
        kinds=np.array([m.split('#')[0]for m in t['labels'][cols]])
        if inventory is not None:
            score[:,[inventory.get(k,0)==0 for k in kinds]]=0
        x=self.x[ids];y=self.y[ids]
        dist=np.full(len(ids),37)
        affinity=np.ones_like(score)
        def update(u,v,j):
            ds=(x-u)**2+(y-v)**2
            close=ds<dist
            dist[close]=ds[close]
            affinity[close]=t['affinity'][j,cols]**power
        lut={m:i for i,m in enumerate(t['labels'])}
        for r in self.roster:
            j=lut.get(r['type']+'#'+str(r['variation']))
            if j is not None:update(r['x'],r['y'],j)
        for step in range(number):
            while True:
                cdf=(score*affinity).ravel().cumsum(dtype=float)
                if not cdf[-1]:return
                i,k=divmod(int(cdf.searchsorted(self.rng.random()*cdf[-1],side='right')),len(pairs))
                j,b=pairs[k];u,v=int(x[i]),int(y[i])
                ys=slice(v-b.rise,v-b.rise+b.height);xs=slice(u-b.left,u+b.right+1)
                if not self.taken[ys,xs].any():break
                score[i,k]=0
            kind,var=t['labels'][j].split('#')
            if inventory is not None:
                inventory[kind]-=1
                if not inventory[kind]:score[:,kinds==kind]=0
            # Empty space is an outcome. Do not force a rejected proposal to
            # move somewhere else or turn into an extra prop of another type.
            if outdoors is not None and not outdoors.accept(kind,int(var),u,v):
                score[i,k]=0
                continue
            self.out.append(dict(type=kind,variation=int(var),x=u,y=v,role='原图条件采样',layer='encounter',model=name))
            self.taken[ys,xs]=True
            score[self.taken[y,x]]=0
            update(u,v,j)

    def cable(self):
        from equipment import scene,cable_height
        from scipy.spatial import cKDTree
        # An ambiguous second pair can connect to the wrong endpoint. Keep
        # one verified ride. Fit length/rise and both positions to observations.
        ends=[]
        for y,x in np.argwhere(self.land):
            if x<1 or x>=self.w-1 or y<4 or y+4>self.h:continue
            if not (self.empty[y:y+4,x]&~self.taken[y:y+4,x]).all():continue
            for sign in (1,-1):
                if self.land[y,x-sign] and self.empty[y-1,x+sign]:
                    ends.append((int(x),int(y),sign))
        if not ends:return
        lut={(int(x),int(y)):i for i,(x,y) in enumerate(zip(self.x,self.y))}
        _,q=predict('wire',self.X[[lut[x,y+1] for x,y,s in ends]])
        weight=q.sum(1)
        spans=cKDTree(model('composition')['cable'])
        offers=[]
        for i,(x,y,sign) in enumerate(ends):
            if sign!=1:continue
            for j,(u,v,direction) in enumerate(ends):
                dx=u-x;dy=v-y
                if direction!=-1 or dx<=2:continue
                path=[]
                for k in range(1,dx):
                    z=cable_height(y,dy,dx,k)
                    if z+3>self.h or not (self.empty[z:z+3,x+k]&~self.taken[z:z+3,x+k]).all():break
                    path.append((x+k,z))
                else:
                    density=1/(1+spans.query((dx,abs(dy)),k=12)[0][-1]**2)
                    p=weight[i]*weight[j]*density
                    if p>0:offers.append((self.rng.exponential()/p,(x,y+1),(u,v+1),path))
        for _,a,b,path in sorted(offers)[:3]:
            for block in self.blocks:
                lab=scene(block,[],[(a,b)],{})
                live=lab.search(tuple(self.start))[0];back=lab.search(tuple(self.end),True)[0]
                if not any(q[0] in live and q[-1] in back and q[0][1]>=q[-1][1] for q in lab.gear['rides']):break
            else:
                for x,y in path:self.taken[y:y+3,x]=True
                for x,y in (a,b):
                    self.out.append(dict(type='Zipline',variation=0,x=x,y=y,role='跨谷滑索',layer='encounter',model='wire'))
                    self.taken[y-1:y+3,x]=True
                return

def branch_assignment(site,seed,model='coupled'):
    # Only the current draw's ordinary infantry are exchangeable. Retain
    # all tactical anchors, hard reservations, decorations and cable lanes.
    from .guidance import allocate,KNOWN
    from .route_choice import footprint
    if site.t=='Hell' or site.mode=='scenery':return dict(state='unsupported')
    slots=[q for q in site.out if q['type']=='Mook' and q['variation'] in KNOWN]
    if not slots:return dict(state='no_movable')
    for q in slots:
        v=q['variation'];x=q['x'];y=q['y']
        b=site.box['Mook#'+str(v)]
        if (b.left,b.right,b.height,b.rise)!=footprint(v) or b.support!='floor':
            raise ValueError('敌人占位约束不一致')
        site.taken[y:y+b.height,x-b.left:x+b.right+1]=False
    domains={}
    def valid(v,x,y):
        if v not in domains:
            ok=site.valid(site.box['Mook#'+str(v)]) & site.safe
            domains[v]=set(zip(site.x[ok].tolist(),site.y[ok].tolist()))
        return (x,y) in domains[v]
    roster=site.roster+site.out
    ends=[(q['x'],q['y'])for q in roster if q['type']=='Zipline']
    cables=list(zip(ends[::2],ends[1::2])) if len(ends)==2 else []
    locked=range(sum(q['type']=='Mook'for q in site.roster))
    result,report=allocate(site.grids[0],roster,site.start,site.end,site.t,seed,valid,
                           method=model,locked=locked,cables=cables)
    site.out=result[len(site.roster):]
    return report

def extend(d,units,*,alternatives=(),other_units=(),route_seed=None,route_model='coupled',deferred=None):
    if d['theme']=='Hell' and any(o['type'] in OLD|{'Miniboss'} for o in units):
        raise ValueError('地狱图仍含普通敌人。')
    site=Site(d,units,alternatives,other_units)
    if site.mode!='scenery':
        if site.budget['chief']:site.draw('chief',1)
        if site.budget['wire']:site.cable()
        name='demon' if site.t=='Hell' else 'soldier'
        fixed=sum(o['type'] in ('Mook','HellEnemy')for o in units)
        scale={'quiet':.6,'standard':1.,'busy':1.38}[site.mode]
        site.draw(name,round(site.budget[name]*scale)-fixed)
    inventory=site.budget['art']
    if deferred is not None:
        if site.t!='Hell':raise ValueError('deferred lighting requires Hell')
        inventory.pop('HellDecoration',None)
        inventory.pop('HangingDoodads',None)
        deferred.append(site)
    from . import lighting
    street=lighting.Street(site,d,inventory) if site.t=='City' else None
    site.draw(site.t,site.budget[site.t],inventory,outdoors=street)
    lighting.interior(site,d)
    if route_seed is not None:d['guidance']=branch_assignment(site,route_seed,route_model)
    for a in site.grids:validate(dict(d,a=a),units+site.out)
    return site.out

def surface_original(d):
    """Complete the themed draft with one learned population and its props."""
    items=d['current']
    specialize(d,[items])
    return items+extend(d,items)

def surface_plan(d,ordinary):
    # Generate accents once for all pacing variants. Their presence cannot
    # invalidate the one-change counterfactual or displace an existing pickup.
    if d['theme']=='Hell':
        return surface_original(d),dict(events=[],changed=[],single=True),None
    items,meta,extra=ordinary(d)
    specialize(d,[items,d['current']]+([extra[1]] if extra else []))
    d['_respite']=[p for event in meta['events'] for p in event['zone']]
    additions=extend(d,items,other_units=d['current']+(extra[1] if extra else []))
    validate(d,d['current']+additions)
    if extra:validate(extra[0],extra[1]+additions)
    d['current']=d['current']+additions
    if extra:extra=(extra[0],extra[1]+additions,extra[2])
    return items+additions,meta,extra

def validate(d,units):
    """Recheck final units against this particular finished terrain.

    The legacy collision overlay only represents permanent obstacles.
    Unknown attacks are tracked in observation(), never as clear lanes.
    """
    from battle import cells
    theme=d['theme']
    if theme=='Hell' and any(u['type'] in OLD|{'Miniboss'} for u in units):
        raise ValueError('Hell 混入了非地狱敌人')
    objectives.verify(units,d['p']['goal'])
    fresh=[u for u in units if u.get('layer')=='encounter']
    if not fresh:return
    f,b=d['a'];h,w=f.shape
    reserved={p for q in units if q.get('layer')!='encounter' for p in cells(q)}
    reserved.update((q['x'],q['y']+k) for q in units if q['type'] in
                    ('TreeBushes','TreeBackground','TreeBushBackground','ScaffoldingBackground') for k in (0,1))
    reserved.update((x,y+i) for x,y in [d['p']['start'],d['p']['goal'],*[p for g in d['p']['finish']['gaps'] for p in g['banks']]] for i in (0,1))
    wire=[]
    for z in fresh:
        x,y=z['x'],z['y']
        if z['type']=='Zipline':
            wire.append((x,y))
            assert y>=2 and f[y-2,x] not in AIR+BRIDGE and y+3<=h
            area={(x,j)for j in range(y-1,y+3)}
        else:
            if z.get('model')=='illumination':
                from .lighting import ceiling_box
                e=ceiling_box(theme,z)
            elif z.get('model')=='billboard':
                from .lighting import SIGNS
                from .native import Space
                assert theme=='City' and z['type']=='OutdoorDoodad'
                radius,height,rise,feet=SIGNS[z['variation']]
                e=Space(radius,radius,height,rise,'sign')
            elif z.get('model')=='hell-art':
                from .hell_art import envelope,chain_box
                assert theme=='Hell' and z['type'] in ('HellDecoration','HangingDoodads')
                e=chain_box(z['variation'],z['drop']) if z['type']=='HangingDoodads' else envelope(z['variation'])
            else:
                e=envelopes(theme)[z['type']+'#'+str(z['variation'])]
                if z.get('model')=='street':e=e._replace(support='road')
            l,r=x-e.left,x+e.right+1;bottom=y-e.rise;top=bottom+e.height
            assert 1<=l<r<w and 1<=bottom<top<=h,z
            area={(u,v)for u in range(l,r)for v in range(bottom,top)}
            if e.support in ('floor','indoor','outside','road'):
                assert not np.isin(f[bottom-1,l:r],AIR+BRIDGE).any(),z
            if e.support=='road':assert bottom>=3 and not np.isin(f[bottom-3:bottom,l:r],AIR+BRIDGE).any(),z
            if e.support=='sign':
                assert not np.isin(f[bottom-1,x-feet:x+feet+1],AIR+BRIDGE).any(),z
                assert not b[bottom:top,l:r].any() and not f[bottom:top,l:r].any(),z
                if not rise:area={(u,v)for u,v in area if v>=bottom+2 or abs(u-x)<=feet}
                assert set(cells(z))==area
            if e.support in ('wall','indoor'):assert b[bottom:top,l:r].all(),z
            if e.support in ('road','outside'):assert not b[bottom:top,l:r].any(),z
            if e.support=='ceiling':
                banned=AIR+BRIDGE if z.get('model')=='illumination' else AIR
                assert top<h and not np.isin(f[top,l:r],banned).any(),z
                if z.get('model')=='illumination':
                    assert y>=2 and b[y,x] and not f[y-2:y,x].any(),z
            if z['type'] in ('Mook','Miniboss','HellEnemy'):
                assert np.hypot(x-d['p']['start'][0],y-d['p']['start'][1])>=8,z
        assert not reserved.intersection(area) and all(f[v,u]==0 for u,v in area),z
        reserved.update(area)
    if wire:
        from equipment import cable_height
        assert len(wire)==2
        (x,y),(u,v)=wire
        assert x<u
        for i in range(1,u-x):
            z=cable_height(y-1,v-y,u-x,i)
            assert all(f[t,x+i]==0 and (x+i,t)not in reserved for t in range(z,z+3))

def observation(units,points):
    """Indices in the exported ordered DoodadList. Contact is not damage."""
    from .reinforcements import origin
    pts=set(map(tuple,points))
    contact=[];unknown=[];modeled=[]
    for i,u in enumerate(units):
        k,v=u['type'],u['variation']
        if k not in OLD|SPECIAL and not origin(k,v):continue
        if (u['x'],u['y']) in pts:contact.append(i)
        if (k=='Mook' and v in (3,13)) or (k=='WallOfGuns' and v in (6,7,8,9)):
            modeled.append(i)
        else:unknown.append(i)
    return dict(contact=contact,unmodeled=unknown,modeled=modeled,
                coverage='partial' if modeled and unknown else 'unknown' if unknown else 'rays' if modeled else 'empty')
