"""Conditional marked point placement on an immutable terrain."""
from collections import Counter
import numpy as np
from scipy.ndimage import gaussian_filter1d
from fields import candidates,estimate,sides,P,json
REPORT=json.loads((P/'fit.json').read_text('utf8'))
MODES=('standard','quiet','busy','scenery')
def populate(a,plan,paths,seed,theme,variant=0,mode='standard',*,draft_art=True):
    assert mode in MODES
    rng=np.random.default_rng([seed&0xffffffff,variant&0xffffffff,0x0018C8A])
    f,b=a;H,W=f.shape
    X,Y,features,stand=candidates(a,theme);n=len(X)
    pred=estimate(features);cx,cy=X.astype(float),Y.astype(float)
    sx,sy=plan['start'];gx,gy=plan['goal']
    bc=b[Y,X];floor=f[Y-1,X]
    earth=np.isin(floor,[12,13,35]);bridge=np.isin(floor,[1,7])
    wall=(bc!=0)&(b[Y+1,X]!=0)
    opened=(bc==0)&(b[Y+1,X]==0)
    slab=(~bridge)&(X>1)&(X<W-2)
    height=features[:,8];sky=height>=10
    ld,rd=sides(stand);L=ld[Y,X];R=rd[Y,X]
    # A shared noise field keeps a slope or section of the building visually coherent.
    def field():
        knots=np.arange(-2,W+11,11)
        return np.interp(X,knots,rng.normal(0,.66,len(knots)))+np.interp(Y,np.arange(0,H+13,8),rng.normal(0,.48,len(np.arange(0,H+13,8))))
    intensity=np.exp(np.clip(field(),-1.1,1.1))
    green=np.exp(np.clip(field(),-1.4,1.4))
    def dist(x,y):return np.hypot(cx-x,cy-y)
    def distance(pts):
        p=np.array(pts)
        return np.hypot(cx[:,None]-p[:,0],cy[:,None]-p[:,1])
    def path_dist(path):
        return distance(path['points']).min(axis=1)
    actual=next((r for r in paths if r['profile']=='rifle'),paths[0])
    trail=actual['points'];dt=distance(trail)
    progress=dt.argmin(1)/max(1,len(trail)-1)
    near=dt.min(1)
    route=np.minimum.reduce([path_dist(r) for r in paths])
    start=dist(sx,sy);finish=dist(gx,gy)
    busy=np.zeros(n,bool);solid_reserved=np.zeros(n,bool);decor=np.zeros(n,bool)
    safe=(start>=8)&(finish>=3)
    access=(route<6)*1.0+.48+(route<12)*.35
    rows=[];spots=[]
    if plan.get('trusses'):
        from brogen.trusses import objects,pitch
        rows.extend(objects(plan['trusses']))
        for group in plan['trusses']:
            for x,y,z,_,slot in group['members']:
                reserved=(X>=x)&(X<x+pitch(slot))&(Y>=y)&(Y<z)
                busy|=reserved
                solid_reserved|=reserved
                decor|=reserved
    index={(int(x),int(y)):i for i,(x,y) in enumerate(zip(X,Y))}
    # Protect independently found path cells from cages and supplies.
    swept=set()
    for r in paths:
        for x,y in r['points']:
            swept.update([(x,y),(x,y+1)])
    for gap in plan.get('finish',{}).get('gaps',[]):
        # Reserve the takeoff and landing tiles in both directions.
        for x,y in gap['banks']:
            busy[:]|=(X==x)&(Y==y)
        for r in gap['routes']:
            for x,y in r['points']:
                swept.update([(x,y),(x,y+1)])
    def ok_foot(i,w=1,h=1):
        return all((int(X[i])+u,int(Y[i])+v) not in swept for u in range(w) for v in range(h))
    def put(kind,x,y,v,tag):
        rows.append(dict(type=kind,x=int(x),y=int(y),variation=int(v),role=tag))
    def mark(i,k,v,tag,span=1):
        x,y=int(X[i]),int(Y[i])
        put(k,x,y+int(k=='Cage'),v,tag)
        spots.append((k,x,y))
        busy[:]|=(Y==y)&(X>=x)&(X<x+span)
    def choose(k,allowed,weight=1.,power=1.25):
        score=pred[k] if k in pred else np.ones(n)
        score=(score+.06*score.mean()+1e-6)**power*allowed*weight
        if score.sum()<=0:return None
        return int(rng.choice(n,p=score/score.sum()))
    def spaced(name,radius):
        use=[dist(x,y) for k,x,y in spots if k==name]
        return np.minimum.reduce(use)>=radius if use else np.ones(n,bool)
    def span(mask,left,right):
        # A continuous shelf, including the cells on either side of the anchor.
        ok=np.zeros_like(stand)
        ok[Y,X]=mask
        return (L>=left)&(R>=right)&np.logical_and.reduce([np.roll(ok,-d,1)[Y,X] for d in range(-left,right+1)])
    def between(low,high):
        return int(rng.integers(low,high+1))
    def count(unit,lo,hi,spread=.18):
        return int(np.clip(round(unit*rng.uniform(1-spread,1+spread)),lo,hi))
    def pair():
        mult=np.ones(n)
        for k,x,y in spots:
            if k not in REPORT['pair']:continue
            d=np.abs(X-x);pick=(Y==y)&(d<=9)&(d>0)
            effect=np.asarray(REPORT['pair'][k])[d[pick]]
            mult[pick]*=effect**(.90 if k=='Mook' else 1.25)
        return np.clip(mult,.24,3.45)
    enemies=mode!='scenery'
    density={'quiet':.58,'standard':1.,'busy':1.37,'scenery':0.}[mode]
    # Far planes use a smoothed horizon measured on the actual terrain.
    surface=np.max(np.where((f>0)&(f!=4),np.arange(H)[:,None]+1,0),axis=0)
    from scipy.ndimage import percentile_filter
    horizon=gaussian_filter1d(percentile_filter(np.minimum(surface,H*.65).astype(float),30,size=17),6)
    for plane,stride,dy in [(3,14,10),(2,11,5),(1,7,-5)]:
        x=between(0,4)
        while x<W:
            y=int(np.clip(round(.63*horizon[x]+.37*np.mean(horizon)+dy+rng.uniform(-4,4)),3,H-12))
            v=int(rng.choice([0,1,2,3,4,6,7],p=[.43,.25,.11,.06,.06,.05,.04])) if theme=='Forest' and plane==1 else -1
            put('Parallax'+str(plane),x,y,v,'远景')
            x+=stride+between(-2,3)
    if theme=='Forest':
        # Where a high skyline overlays an open canyon, continue the tree line down the valley.
        for x in range(between(1,6),W,8):
            if np.mean(f[:12,max(x-4,0):x+5]!=0)<.48 and horizon[x]>12:
                put('Parallax1',x,between(1,6),between(0,1),'谷底远景')
    elif theme=='Jungle':
        # A Jungle sprite rises only a few cells above its anchor (see backdrop.py).
        # Extend each of the three profiles downward at staggered offsets.
        rng_back=np.random.default_rng([seed&0xffffffff,variant&0xffffffff,733])
        for plane,spacing,drop,reach in [(3,9,10,18),(2,8,6,10),(1,5,8,12)]:
            group=[o for o in rows if o['type']=='Parallax'+str(plane)]
            for item in group:item['y']=min(H-6,item['y']+(5 if plane!=3 else 0))
            for j in range(1,8):
                for x in range((j*3)%spacing,W,spacing):
                    y=int(np.interp(x,[o['x'] for o in group],[o['y'] for o in group]))-j*drop
                    if y+drop<=reach:continue
                    y=max(y,1)
                    if np.mean(f[max(0,y-reach):y+3,max(0,x-5):x+6]>0)<.96:
                        put('Parallax'+str(plane),x,max(0,y+int(rng_back.integers(-1,2))),-1,'谷底远景')
    # Functional anchors are placed before optional scenery.
    from brogen import mission
    rows.extend(mission.prepare(a,plan,theme))
    spots.append(('CheckPoint',gx,gy))
    busy[:]|=finish<3
    decor[:]|=finish<3
    solid_reserved[:]|=(start<5)|(finish<3)
    busy[:]|=start<3
    cp=count(len(trail)/55,1,4)
    # A flag next to a path through solid rock is of little use. Prefer an actual landing.
    land=np.zeros(n,bool);vicinity=np.zeros(n,bool)
    for x,y in trail:
        j=index.get((x,y))
        if j is None:continue
        land[j]=True
        vicinity|=(Y==y)&(X>=x-min(L[j],4))&(X<=x+min(R[j],4))
    for step,target in enumerate(np.linspace(0,1,cp+2)[1:-1]):
        turn=np.exp(-((progress-target)/.125)**2)
        cond=slab&(~busy)&(height>=3)&(start>9)&(finish>7)&spaced('CheckPoint',11)&(L+R>=2)
        op=cond&land&(abs(progress-target)<.23)
        if not op.any():op=cond&vicinity&(abs(progress-target)<.26)
        if not op.any():op=cond&(near<=3)&(abs(progress-target)<.24)
        if not op.any() and step==cp-1 and not any(k=='CheckPoint' for k,x,y in spots):
            op=cond&(near<6)&(progress>.12)&(progress<.88)
            turn=np.exp(-((progress-.5)/.3)**2)
        i=choose('CheckPoint',op,turn*(1+.8*opened)*np.exp(-.35*near))
        if i is None:continue
        mark(i,'CheckPoint',0,'沿途复活')
        solid_reserved[:]|=(dist(X[i],Y[i])<2.5)
    # A cage is addressed by its upper left tile. Its 2x2 footprint and both supports matter.
    cage=np.array([R[j]>=1 and not bridge[j] and not bridge[index[(int(x)+1,int(y))]] and ok_foot(j,2,2)
                   for j,(x,y) in enumerate(zip(X,Y))])
    # Avoid consuming a scarce doorway recess with a cage when alternative sites exist.
    alcove=span(wall&slab&~busy&(height>=3),1,1)&(np.maximum(L,R)>=3)&(start>10)
    door_pressure=np.zeros(n)
    for x,y in zip(X[alcove],Y[alcove]):
        door_pressure+=((Y==y)&(abs(X-x)<4))
    goal=count(n*.014,2,5)
    for j in range(goal):
        free=np.array([not busy[index[(int(x)+1,int(y))]] if r>=1 else False for x,y,r in zip(X,Y,R)])
        viable=span(slab&~busy&~solid_reserved,0,1)&cage&free&spaced('Cage',13)&(start>5)&(finish>4)&(L+R>=3)&(Y>=4)
        preference=(1.1+np.exp(-((near-6)/5)**2))*(.4+1.6*np.exp(-((progress-(j+.55)/goal)/.26)**2))*(1+.32*(L==0))
        i=choose('Cage',viable,preference/(1+door_pressure*.65))
        if i is None:continue
        mark(i,'Cage',0,'侧线救援',2)
        solid_reserved[:]|=dist(X[i],Y[i])<3
    if enemies:
        goal=count((n*.0095+.35)*density,1,5,.30)
        for _ in range(goal):
            options=[];score=np.zeros(n)
            frame=span(safe&wall&slab&~busy&~solid_reserved&(height>=3),1,1)
            for j in range(n):
                sides_ok=[]
                if frame[j] and start[j]>10 and Y[j]>=4:
                    for d in (-1,1):
                        lane=[index.get((int(X[j])+d*t,int(Y[j]))) for t in (1,2,3)]
                        if all(q is not None and not (busy[q] or solid_reserved[q]) for q in lane):sides_ok.append(d)
                    if sides_ok:score[j]=(1+.75*(len(sides_ok)>1))*(1+int(b[Y[j]+2,X[j]]!=0))
                options.append(sides_ok)
            i=choose('MookDoor',score*spaced('MookDoor',14),intensity*access)
            if i is None:continue
            d=int(rng.choice(options[i]));x,y=int(X[i]),int(Y[i])
            mark(i,'MookDoor',0,'室内增援')
            rows[-1]['exit']=d
            busy[:]|=(Y==y)&((X-x)*d>=-1)&((X-x)*d<=3)
            solid_reserved[:]|=(Y==y)&(np.abs(X-x)<=3)
    # AmmoCrate 0 is a one-tile refill. Crates 0..2 are two tiles wide (calibrate.py).
    refill=np.array([ok_foot(i) for i in range(n)])
    for _ in range(count(n*.011,1,4,.30)):
        valid=refill&slab&~busy&~solid_reserved&(L+R>=2)&spaced('AmmoCrate',14)&(Y>=4)
        i=choose('AmmoCrate',valid,(.5+intensity*.66)*(.12+np.exp(-((near-3)/4)**2)))
        if i is None:break
        mark(i,'AmmoCrate',0,'弹药补给')
        solid_reserved[:]|=dist(X[i],Y[i])<2.5
    free_crate=np.array([ok_foot(i,2,2) for i in range(n)])
    for _ in range(count(n*.018,2,7,.34)):
        valid=free_crate&span(slab&~busy&~solid_reserved,0,1)&(L+R>=3)&spaced('Crate',5.)&(Y>=4)
        i=choose('Crate',valid,(.6+intensity*.65)*(1+.9*wall))
        if i is None:break
        mark(i,'Crate',rng.choice([0,1,1,2,2]),'货箱',2)
    if enemies:
        goal=count((n*.115)*density,6,51,.22)
        allowed=safe&(~bridge)&(height>=2)&(X>=2)&(X<W-2)&(Y>=4)&(L+R>=1)
        # Prefer guarding entrances, rescues and alternate routes over isolated slivers.
        zones=np.ones(n)
        for k,x,y in spots:
            if k not in ('MookDoor','Cage','CheckPoint'):continue
            same=(Y==y)&(X-L<=x)&(X+R>=x)
            zones+=same*np.exp(-((X-x)/7.)**2)*(.5 if k=='CheckPoint' else 1.25)
        side=np.minimum.reduce([path_dist(r) for r in plan['routes']])
        allowed&=(np.minimum(route,side)<=15)|(L+R>=4)
        density_base=access*intensity*zones*(.45+.55*(side<7))
        # Short same-deck teams. Use the measured pair preference only for the companion.
        # Independent anchors are repelled by already occupied rooms.
        pressure=np.zeros(n)
        strength0=density_base*(1+.25*wall)
        count_m=0
        danger=np.ones(n,bool)
        for k,x,y in spots:
            if k in ('CheckPoint','Cage','AmmoCrate','MookDoor'):danger&=dist(x,y)>=5
        while count_m<goal:
            valid=allowed&(~busy)&spaced('Mook',1.7)
            if not valid.any():break
            anchor=choose('Mook',valid,strength0*pair()**.55*np.exp(-pressure),1.4)
            if anchor is None:break
            j=anchor
            group=rng.choice([1,2,3],p=[.48,.35,.17])
            for num in range(group):
                if num:
                    dx=abs(X-X[anchor])
                    same=(Y==Y[anchor])&(dx<=5)&(dx>=2)&(X>=X[anchor]-L[anchor])&(X<=X[anchor]+R[anchor])
                    j=choose('Mook',allowed&same&(~busy)&spaced('Mook',1.7),pair()**1.45/(1+.12*dx))
                    if j is None:break
                x,y=X[j],Y[j]
                # Explicit ordinary and light variants. Avoid uncontrolled random enemies.
                options=[0]*8
                if num==0 and opened[j] and L[j]+R[j]>=4:options.extend([4]*5)
                if num==0 and L[j]+R[j]>=4 and near[j]<6:options.extend([2]*3)
                if num and L[j]+R[j]>=5:options.extend([5]*4)
                if start[j]>14 and finish[j]>6 and num==0 and danger[j] and mode!='quiet':options.append(1)
                if start[j]>14 and num==0 and wall[j] and L[j]+R[j]>=5 and height[j]>=3 and span(~busy,1,1)[j] and mode!='quiet':options.extend([3]*3)
                var=int(rng.choice(options))
                mark(j,'Mook',var,'同层小队' if num else ('室内驻守' if wall[j] else '露天警戒'))
                if var==3:busy[:]|=(Y==y)&(np.abs(X-x)<=1)
                rows[-1]['team']=int(anchor)
                count_m+=1
                pressure+=np.exp(-(((X-x)/6.5)**2+((Y-y)/2.7)**2))*2
                if count_m>=goal:break
    # Plants cluster on the earth along exposed shelves. Keep the distant foliage rooted, too.
    foliage=np.zeros(n,bool)
    def scenery(k,elig,amount,minspace,weight,var,tag='环境',width=(0,0)):
        left,right=width
        for z in range(amount):
            # Distant tree trunks may stand behind a wreck. Keep the anchor
            # free and separate two wide objects on the same plane.
            room=(span(elig,left,right) if left or right else elig)&~decor
            i=choose(k,room&spaced(k,minspace),weight,.94)
            if i is None:break
            x,y=X[i],Y[i]
            spots.append((k,x,y));put(k,x,y,var() if callable(var) else var,tag)
            decor[i-left:i+right+1]=True
            if k=='TreeBackground':foliage[:]|=dist(x,y)<4
    natural=earth&opened&(X>=1)&(X<W-1)&(Y>=4)
    scenery('TreeBackground',natural&(height>=6),count(13.8,8,22,.48),1.35,green*(1+sky*1.75),-1,'树线')
    # The Forest random shrub set can actually resolve to a wide wreck.
    # Reserve its horizontal footprint even when the preview happens to show a plant.
    forest=theme=='Forest'
    scenery('TreeBushBackground',natural&(height>=3),count(8,3,12,.42),4. if forest else 2.,green*(1+foliage),-1,
            '后景灌丛或残骸' if forest else '灌丛',(2,1) if forest else (0,0))
    scenery('TreeBushes',natural&(height>=3)&~busy,count(5,2,9,.52),2.,green,-1,'灌丛')
    # Behind-ground canopies get a separate vertical anchor.
    for row in list(rows):
        if row['type']!='TreeBackground' or rng.random()>.76:continue
        put('TreeFoliageBackground',row['x'],row['y']-1,-1,'后景树冠')
    # A fence is a contiguous run with a two-column cadence.
    usable=slab&opened&(~busy)&(~decor)&(height>=4)&(Y>=4)
    for _ in range(between(1,3)):
        i=choose('Fence',span(usable&~decor,0,3),(.45+green)*(1+1.5*earth))
        if i is None:break
        line=[index.get((X[i]+d,Y[i])) for d in range(0,2*between(2,4),2)]
        for j in line:
            if j is None or not span(usable&~decor,0,1)[j]:break
            put('Fence',X[j],Y[j],0,'围栏')
            decor[[j,j+1]]=True
    # Dressed rooms and free space at edges of adjoining roofs.
    eligible=(~busy)&slab&(Y>=4)&(height>=3)
    # Keep wide sprites clear of ladders and floor edges. Reserve by actual style.
    for indoor,amount in ([(True,count(n*.054,4,15,.33)),(False,count(n*.032,3,10,.35))] if draft_art else []):
        k='IndoorDoodad' if indoor else 'OutdoorDoodad'
        for _ in range(amount):
            if indoor:
                left,right,v=(1,1,-1) if theme=='Forest' else (0,0,-1)
            elif theme=='Forest':
                v=int(rng.choice([0,1,2,3,6,7,8,9,10]))
                left,right={1:(0,1),2:(1,1),3:(1,0),9:(2,1),10:(2,2)}.get(v,(0,0))
            else:left,right,v=0,0,-1
            allow=span(eligible&~decor,left,right)&(wall if indoor else opened)
            i=choose(k,allow&spaced(k,2.6),.9+.25*intensity if indoor else .7+green*.5,.94)
            if i is None:continue
            put(k,X[i],Y[i],v,'室内陈设' if indoor else '露天陈设')
            spots.append((k,X[i],Y[i]))
            decor[i-left:i+right+1]=True
    counts=Counter(q['type'] for q in rows)
    return rows,dict(sites=n,mooks=counts['Mook'],doors=counts['MookDoor'],cages=counts['Cage'],flags=counts['CheckPoint'],crates=counts['Crate'],ammo=counts['AmmoCrate'])
