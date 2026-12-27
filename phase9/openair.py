"""Surface cross-sections grown from the ordered stroke. Grid coordinates are foot cells."""
from itertools import pairwise
import numpy as np
from scipy.ndimage import label, distance_transform_edt, gaussian_filter, binary_opening
from layout import route,ordered,proof,dimensions
from local import (choose,offset,Space,sites,AIR,find_paths,replay,template,populate,overview)

def spans(row):
    diff=np.diff(np.pad(row.astype(int),1))
    return [(int(i),int(j)) for i,j in zip(np.where(diff==1)[0],np.where(diff==-1)[0])]

def landform(kind,fields,xmin,xmax,rng,profile,spacing):
    """A terraced skyline fitted to the levels near each x, broken by ravines."""
    H,W=fields.shape
    ri=lambda a,b:int(rng.integers(a,b+1))
    ys,xs=np.nonzero(fields)
    left=max(0,xmin-ri(6,14));right=min(W,xmax+ri(8,17))
    # Select an inhabited stratum, rather than averaging several stacked paths.
    crest=ri((2*xmin+xmax)//3,(xmin+2*xmax)//3)
    size=max(15,(xmax-xmin)*.52)
    # A high return stroke can be the upper storey of a building rather
    # than a new mountain. Fit a common ground datum under the whole line.
    xy=np.array([.125,.375,.625,.875])*W
    base=np.percentile(ys,30)
    levels=np.interp(np.arange(W),xy,profile[6:10])+base
    exposed=np.interp(np.arange(W),xy,np.maximum(profile[10:14],profile[22:26]))
    buried=np.interp(np.arange(W),xy,profile[26:30])
    terraces=[]
    i=left
    while i<right:
        j=min(right,i+ri(6,15))
        d=np.maximum(0,np.maximum(i-xs,xs-j+1))
        nearby=ys[d<=max(int(d.min()),ri(2,5))]
        tiers=np.unique(nearby)
        x=(i+j)//2
        mountain=max(0,1-abs(crest-x)/size)
        q={'ridge':.17,'fold':.32,'branch':.25+.80*mountain,'forma':.50+.47*mountain}[kind]
        k=int(np.clip(round((len(tiers)-1)*q+rng.uniform(-.33,.33)),0,len(tiers)-1))
        y=int(tiers[k])
        if kind=='forma' and mountain>.17:
            y=max(y,round(np.percentile(ys,65)))+int(round(ri(9,18)*mountain))+5
        elif kind=='branch' and mountain>.32:
            y=max(y,round(np.percentile(ys,82)*mountain)+ri(2,7))
        elif kind in ('ridge','fold'):
            above=exposed[x]*spacing
            below=buried[x]*spacing
            datum=np.clip(levels[x],tiers[0]-above,tiers[0]+below)
            share=above/(above+spacing*1.6)
            y=round((1-share)*y+share*datum)
            if kind=='ridge' and rng.random()<.65:y-=ri(4,10)
            elif kind=='fold' and rng.random()<.38:y-=ri(3,9)
        if d.min()>3:y-=ri(2,8)
        if terraces and abs(y-terraces[-1][-1])<=2 and rng.random()<.62:y=terraces[-1][-1]
        terraces.append((i,j,min(H-8,max(3,y))))
        i=j
    height=np.zeros(W,int)
    for i,j,h in terraces:height[i:j]=h
    # Broad stone shoulders and abrupt cliffs. Never rasterize a long diagonal.
    for (_,i,y),(_,j,z) in pairwise(terraces):
        if abs(z-y)<4 or rng.random()<.38:continue
        s=1 if z>y else -1
        width=ri(2,4);step=min(ri(2,4),abs(y-z)//2)
        height[i:i+width]=z-s*step
        if abs(z-y)>8 and rng.random()<.58:height[i-width:i]=y+s*step
    # Pick valleys before building the decks. Fold favours air below high landings.
    gaps=[]
    for _ in range({'ridge':3,'fold':2,'forma':1,'branch':1}[kind]):
        if xmax-xmin<18:break
        centers=[c for c in range(xmin+7,xmax-6) if all(abs(c-u)>18 for u in gaps)]
        if not centers:break
        c=min(centers,key=lambda col:fields[:,col].sum()*1.7+height[col]*.08+rng.uniform(0,4))
        if kind in ('forma','branch') and abs(c-crest)<size*.58:continue
        w=ri(2,6)
        height[c-w:c+w]=0
        gaps.append(c)
    rock=np.arange(H)[:,None]<height
    for l,r in spans(height>0):
        if r-l<5:
            rock[:,l:r]=False
            continue
        mid=(l+r)//2
        floating=kind=='fold' and height[mid]>15 and rng.random()<.74/(1.+exposed[mid])
        bottom=max(0,int(height[l:r].min())-ri(6,13)) if floating else 0
        rock[:bottom,l:r]=False
        # Stagger both edges beneath the top lip.
        for x,sg in ((l,1),(r-1,-1)):
            cap=height[x]-ri(3,7)
            for a in range(0,min(9,(r-l)//3),2):
                if cap<=bottom:break
                rock[:cap,x+sg*a]=False
                rock[:cap,x+sg*(a+1)]=False
                cap-=ri(3,6)
    return rock

def relief(rock,void,clear,feet,legs,seed,kind):
    """Two related implicit surfaces: stone and the rooms carved out of it.
    Sample smoothly varying widths on the scale of a storey. A crossing
    shares the whole air volume, while entrances stay narrower than halls.
    """
    rng=np.random.default_rng([seed&0xffffffff,627])
    H,W=rock.shape
    y,x=np.indices(rock.shape)
    def field(h,w):
        raw=gaussian_filter(rng.normal(size=rock.shape),(h,w))
        return np.clip(raw/raw.std(),-2,2)
    # Use a continuous cut surface instead of a rectangular shaft stamped at x.
    def signed(m):
        return distance_transform_edt(m)-distance_transform_edt(~m)
    # Grow a shoulder from an existing bank towards some long climbs. It
    # can hold two adjacent buildings or run through a lower landing. Grow
    # only near existing terrain so floating sections keep their identity.
    if kind=='forma':
        # Give the ridge one continuous shoulder where the stroke zigzags
        # near the crest. A cut through it leaves buttresses between bends.
        height=rock.sum(0)
        support=np.maximum.reduce([height[i]-np.maximum(0,abs(np.arange(W)-i)-2)**1.5*.61 for i in range(W)])
        rock|=(y<support)&(height>0)
    else:
        abut=np.random.default_rng([seed&0xffffffff,6340])
        for (u,v),(s,t) in sorted(legs,key=lambda pair:pair[1][1]-pair[0][1],reverse=True):
            if u!=s or t-v<7 or abut.random()>{'branch':.68,'fold':.68,'ridge':.46}[kind]:continue
            ys,xs=np.where(rock[:v+3])
            if not len(xs):continue
            d=np.hypot(xs-u,(ys-v)*.65)
            i=d.argmin()
            if d[i]>12:continue
            root=xs[i];base=ys[i]
            peak=u+int(abut.choice([-1,1])*abut.integers(2,6))
            high=min(H-8,round(v+(t-v)*abut.uniform(.34,.93)))
            if high-base<5:continue
            rel=(y-base)/(high-base)
            center=root+(peak-root)*rel
            shell=abs(x-center)/abut.uniform(6.5,10.5)
            rock|=(shell**1.6+abs(rel)**2<1)&(y>=base-8)
    stone=gaussian_filter(signed(rock),1.5)
    undulation=field(3.0,4.6)
    rock=(stone+1.28*undulation+.55*field(1.6,2.4)>0)
    # Offset the centre line towards head height. Neighbouring excavations
    # share a wall only where their local radii actually meet. Measuring
    # distance inside their union would erase every internal buttress.
    # A path is a sequence of foot positions. The air carved for one
    # tread starts *at* it, even when a second tread crosses underneath.
    # Accumulate upward-facing cross sections before unioning them.
    near=np.full(rock.shape,np.inf)
    for row in np.flatnonzero(feet.any(1)):
        dx=distance_transform_edt(~feet[row])
        dy=.76*(np.arange(row,H)-row-1)
        np.minimum(near[row:],np.hypot(dx,dy[:,None]),out=near[row:])
    wobble=field(3.3,3.8)
    width=1.93+.73*wobble+.35*undulation
    rooms=(near<width+.60*gaussian_filter(void.astype(float),1.5))
    # Broader crowns over landings, pinched where a different route crosses.
    for (u,v),(s,t) in legs:
        if v!=t or abs(u-s)<4:continue
        r=max(4.,abs(u-s)*.68)
        center=(s+u)/2
        rooms|=(y>=t)&(((x-center)/r)**2+((y-t-1.2)/3.6)**2<1.+.24*wobble)
    # The main passage can bulge to either side. A rock divider may peter
    # out between neighbouring shafts. Large vertical movement gets its own
    # intermediate bays and sloping shoulders.
    for (u,v),(s,t) in legs:
        if u!=s or abs(t-v)<8:continue
        low,high=sorted([v,t])
        radius=rng.uniform(2.1,3.8)
        h=low+int(rng.integers(3,8))
        while h<high-1:
            across=rng.uniform(1.9,3.2) if t>v else rng.uniform(2.6,4.7)
            mid=u+rng.uniform(-.90,.90)*across
            slope=rng.uniform(-.44,.44)
            bowl=((x-mid)/across)**2+((y-h-slope*(x-mid))/radius)**2
            rooms|=(y>=low)&(bowl<1+.19*undulation)
            h+=int(rng.integers(7,14))
    # Preserve the full sweep including climbing headroom. All other margins
    # are negotiable. The shell will back the opening even when the roof
    # above it has been cut by another passage.
    rooms|=clear|((near<=1.42)&void)
    return rock,rooms

def shadow(soil,rock):
    # A roof casts a widening shadow. A valley stays open beneath an exposed
    # ridge even if a preliminary envelope would have placed a ceiling here.
    H,W=soil.shape
    y,x=np.indices(soil.shape)
    top=np.where(soil&offset(soil,0,-1),y,0).max(0)
    actual=np.maximum.reduce([top[j]-1.35*abs(j-np.arange(W)) for j in range(W)])
    floor=np.where(soil,y,H+1).min(0)
    base=np.minimum.reduce([floor[j]+1.35*abs(j-np.arange(W)) for j in range(W)])
    m=(y<actual)&(y>base)&rock
    # Daylight follows openings in the hillside. Limit the reach of a
    # projecting roof over an exposed slope and open wide balconies to sky.
    # Sky seen along rays in the upper hemisphere. The sides of a single
    # unsupported ledge cannot cast a backdrop all the way to the valley.
    rays=np.zeros_like(y)
    for dx,dy in ((-1,0),(-2,1),(-1,1),(-1,2),(0,1),(1,2),(1,1),(2,1),(1,0)):
        hit=np.zeros_like(soil)
        for _ in range(17):
            hit=offset(hit|soil,dx,dy)
        rays+=hit
    enclosure=gaussian_filter(rays.astype(float),1.9)
    weight=gaussian_filter(m.astype(float),2.9)
    # In a broad room each wall may be too far for a short ray to hit.
    # Keep the backdrop in the interior of a thick hill. Recess it along
    # exposed edges. Reject strips dangling beneath an isolated outcrop.
    directly_under=np.maximum.accumulate(soil[::-1],axis=0)[::-1]
    cover=gaussian_filter(directly_under.astype(float),2.4)
    return m & (weight>.47) & (enclosure+weight*3.6+cover*1.7>8.35)

def buttress(soil,keep,x,sign,y,v,rng):
    """Use the rock behind a wall climb, leaving the outside face climbable.
    A spur can taper away from its root. Never extrude into a crossing.
    """
    cols=x+sign*np.arange(1,10)
    cols=cols[(cols>=0)&(cols<soil.shape[1])]
    if len(cols)<3:return
    zone=np.s_[y:v,cols]
    existing=soil[zone]
    # Pick where the cliff joins the path. The toe is wider than the lip.
    attached=existing[:,:6].any(1)
    if not attached.any():return
    root=np.flatnonzero(attached)[0]
    height=v-y
    j=np.arange(height)
    widths=7.-np.abs(j-root)*.51+np.cos(j*.66+rng.uniform(0,6.28))*1.65
    grow=(np.arange(len(cols))<widths[:,None])&(~keep[zone]).cumprod(1).astype(bool)
    grown=existing|grow
    parts,_=label(grown)
    soil[zone]=grown&np.isin(parts,np.unique(parts[existing]))

def infill(points,kind,rng,H,spacing):
    from brogen.canvas import route_limit
    # A long uninterrupted stroke specifies direction. Sample changes of grade
    # at interior stations, keeping every explicit point as an ordered target.
    out=[points[0]]
    for (x,y),(u,v) in pairwise(points):
        dx=abs(x-u)
        if dx>=32 and abs(y-v)<12:
            n=int(rng.integers(2,2+dx//23))
            bias=int(rng.choice([-1,1])) if kind!='branch' else 1
            for j in range(1,n):
                t=(j+rng.uniform(-.23,.23))/n
                h=round(y*(1-t)+v*t+bias*np.sin(t*np.pi)*rng.integers(1,3)*spacing)
                z=round(x+(u-x)*t)
                h=int(np.clip(h,4,H-7))
                if all(abs(a-z)+abs(b-h)>=7 for a,b in points):out.append([z,h])
        out.append([u,v])
    return out if len(out)<=64 and sum(abs(x-u)+abs(y-v) for (x,y),(u,v) in pairwise(out))<=route_limit() else points

def section(seed,points,kind,*,theme="Jungle"):
    from brogen.canvas import size
    from brogen.relief import profile,floors
    from brogen.mission import envelope
    W,H=size()
    if kind=='auto':kind=choose(seed)
    prior=profile(theme,seed&0xffffffff,occupancy=True)
    spacing=float(np.median([p[3] for _,p,_ in floors(theme)]))
    anchors=infill(points,kind,np.random.default_rng([seed&0xffffffff,182]),H,spacing)
    stream={'fold':129,'ridge':130,'branch':131,'forma':132}[kind]
    # Give alternate bends a chance to avoid the helicopter or portal.
    # Score only the occupied floor cells. Passage and wall jumps through
    # the volume are fine and explicit overpasses remain valid.
    region=envelope((H,W),points[-1],theme)[0]
    rng=np.random.default_rng([seed&0xffffffff,stream])
    path,legs=route(anchors,rng,allow_passage=True,reserved=region)
    r=np.random.default_rng([seed&0xffffffff,9401])
    ri=lambda a,b:int(r.integers(a,b+1))
    blank=lambda:np.zeros((H,W),bool)
    feet=blank();horizontal=blank();dock=blank()
    for x,y in path:feet[y,x]=True
    for x,y in points:dock[y,x]=True
    for (x,y),(u,v) in legs:
        if y==v:horizontal[y,min(x,u):max(x,u)+1]=True
        else:horizontal[[y,v],x]=True
    horizontal|=dock
    essential=feet|offset(feet,0,-1)
    # Reserve the extraction envelope at planning time. If the author
    # explicitly crosses it on another floor, keep that floor and let the
    # mission report record the obstruction.
    extraction=blank()
    for x,y in region:extraction[y,x]=True
    xs=np.flatnonzero(horizontal.any(0))
    rock=landform(kind,horizontal,int(xs.min()),int(xs.max()),r,prior,spacing)
    pads=horizontal.copy()
    # Widen adjacent landings on the same level together. Extra width must not
    # squeeze headroom on the next storey or leave a single suspended tile.
    clearance=essential|extraction
    excavate=blank()
    for y in np.flatnonzero(horizontal.any(1)):
        for l,h in spans(horizontal[y]):
            w,room,_=dimensions(r)
            extra=min(6,max(0,w-h+l)//2)
            lo=max(1,l-ri(1,3)-ri(0,extra//2));hi=min(W-1,h+ri(1,3)+ri(0,extra//2))
            if h-l>=20:lo=max(lo,l-3);hi=min(hi,h+3)
            free=~horizontal[y-3:y+4].copy()
            free[3,:]=True
            pads[y,lo:hi]|=free[:,lo:hi].all(0)
            ceiling=max(4,min(8,room))
            excavate[y:y+ceiling,lo:hi]=True
            clearance[y:y+3,l:h]=True
    asc=[]
    shafts=blank()
    for (x,y),(u,v) in legs:
        if x!=u:continue
        low,high=sorted((y,v))
        shafts[low:high+1,x]=True
        side=1 if ri(0,1) else -1
        width=ri(2,5)
        a,z=sorted((x,x+side*width))
        excavate[low:high+3,max(1,a):min(W-1,z+1)]=True
        if y<v:asc.append((x,y,v))
        elif y-v>=8:
            excavate[v:y+2,max(1,x-ri(1,3)):min(W-1,x+ri(2,5))]=True
    excavate|=essential|clearance
    rock,excavate=relief(rock,excavate,clearance,feet,legs,seed,kind)
    # When a terrace nearly meets the road, grade the bank up to the
    # underside of the deck. No bank is invented over a ravine or a lower
    # passage. Use actual bearing rock, never the provisional platform.
    for y in np.flatnonzero(pads.any(1)):
        if y<4:continue
        contact=(rock[y-4:y-1]&~excavate[y-4:y-1]).any(0)&pads[y]
        contact&=~excavate[y-2:y].any(0)
        rock[y-3:y,contact]=True
    floor=offset(pads,0,1)&~essential
    core=offset(horizontal,0,1)&~essential
    floor&=~clearance|core
    # Thin rock membranes over open landings become sky. Lower corridors keep
    # continuous backing up to the point where the roof actually ends.
    soil=binary_opening(rock&~excavate,structure=np.ones((2,2)),border_value=0)
    parts,n=label(soil)
    sizes=np.bincount(parts.ravel())
    soil&=(sizes[parts]>42)|((sizes[parts]>17)&np.isin(parts,np.unique(parts[floor])))
    soil|=floor&rock&offset(soil,0,-1)
    spurs=np.random.default_rng([seed&0xffffffff,7262])
    for x,y,v in asc:
        if v-y<6:continue
        sides=[sign for sign in (1,-1) if not essential[y:v,x+sign].any()]
        if not sides:continue
        sign=max(sides,key=lambda s:soil[y:v,x+s].sum())
        buttress(soil,clearance|floor,x,sign,y,v,spurs)
    f=np.zeros((H,W),np.uint8);b=f.copy()
    f[soil]=13
    backing=shadow(soil,rock)
    b[backing&~soil]=20
    f[floor&~soil]=2
    # Tie crossing routes to a common vertical structure. An ascent can occupy
    # the side of a cliff, an open shaft beside a wall, or an internal ladder.
    from elevations import design
    decks,facades=design(f,b,rock,clearance,horizontal,core,shafts,extraction,points,prior,theme,seed)
    for x,y,v in sorted(asc,key=lambda t:t[1]-t[2]):
        if v-y==1:continue
        scores=[]
        for s in [-1,1]:
            near=f[y:v,x+s]
            scores.append((int(essential[y:v,x+s].sum())*6-int((near!=0).sum())+r.random(),s))
        _,s=min(scores)
        wall=x+s
        if not (essential[y:v,wall]|extraction[y:v,wall]).any() and (v-y>=8 or r.random()<.56):
            f[y:v,wall]=np.where(f[y:v,wall]==13,13,2)
        else:
            f[y:v+1,x]=4
    f[essential&(f!=4)]=0
    f[core&~soil&(f!=4)]=2
    anchor_decks(f,b,clearance|facades,r,facades)
    # A landing intersected by a shaft is an opening, never a solid cap.
    for x,y in (points[0],points[-1]):f[y:y+2,x]=0
    # Pick exposed spans over valleys for bridges, never single-cell ropes.
    for y in np.flatnonzero((f==2).any(1)):
        if y<4:continue
        free=(f[y]==2)&~facades[y]&(b[y+1]==0)&(f[y+1]==0)&(f[y-3:y]==0).all(0)&~dock[y+1]
        for l,h in spans(free):
            if h-l>=7 and l>0 and h<W and r.random()<.75:
                i=l+1;j=h-1
                f[y,i:j]=1 if ri(0,1) else 7
                b[y:y+2,i:j]=0
    # Cover multi-level beams down to a real bearing. Avoid an opaque
    # rectangle across the entire level, keep sky under open walkways.
    bearing=np.isin(f,[2,9,13])
    for y in range(3,H-3):
        for l,h in spans((f[y]==2)|(f[y]==4)):
            if h-l<4 or (f[y,l:h]==4).all():continue
            prior=np.where(bearing[:y,l:h],np.arange(y)[:,None],-1).max(0)
            for a,z in spans((prior>=0)&(prior<=y-4)&(prior>=y-10)):
                if z-a<4:continue
                for c in range(l+a+1,l+z-1):
                    t=prior[c-l]
                    if not facades[t+1:y,c].any() and not (b[t+1:y,c]==20).any():b[t+1:y+1,c]=20
    # Give long excavated faces side ledges. Neither the ledges nor their
    # entrances may close a drop or the headroom of an intersecting floor.
    for y in range(5,H-10):
        free=(f[y-3:y+4]==0).all(0)&(b[y]==20)&~clearance[y]&~facades[y]
        for l,h in spans(free):
            if h-l<5 or not l or h==W or r.random()<.5:continue
            if f[y,l-1] and not f[y,h]:h-=1
            elif f[y,h]:l+=1
            else:continue
            f[y,l:h]=2
    join_storeys(f,b,dock,r)
    # Reconcile shaft openings and mandatory headroom before path search.
    a,p=finish_surface(np.stack([f,b]),points,path,legs,kind,r,backing,extraction,facades)
    p.update(method='surface-v3',fittedDecks=decks)
    from brogen.section_materials import apply
    apply(a,theme,seed&0xffffffff)
    return a,p

def finish_surface(a,points,path,legs,kind,r,backing,extraction,facades):
    from contour import seams
    f,b=a
    H,W=f.shape
    def fill(x,y):
        # A ladder can pass through an opening shared by several floors.
        while y>0 and int(f[y,x]) in AIR and not any(q[0]==x and q[1]<=y<=q[1]+1 for q in (points[0],points[-1])):
            f[y,x]=4
            y-=1
    for x,y in sites((f==4)&~offset(f==4,0,-1)):fill(x,y)
    def solve():return ordered(a,points)
    w=solve()
    if not w:
        for (x,y),(u,v) in pairwise(path):
            if v<y:continue
            wall=np.isin(f[y:y+2,[x-1,x+1]],[1,2,7,9,12,13]).any()
            if not wall and (v>y or int(f[y-1,x]) in AIR) and not (f[y:y+2,x]==4).any():
                fill(x,y)
        w=solve() or proof(a,path)
    if not replay(a,points[0],points[-1],w):
        raise ValueError('请将起终点与重叠的路段稍微拉开，再试一次。')
    def remove(key,slack=12):
        nonlocal w
        # A traversable alternative does not make a storey redundant.
        # Only the unassigned construction aids are candidates for pruning.
        if np.any(facades[key] & (f[key]!=0)):return False
        old=f[key].copy()
        f[key]=0
        if replay(a,points[0],points[-1],w):return True
        alt=solve()
        if alt and len(alt['points'])<=len(w['points'])+slack:
            w=alt
            return True
        f[key]=old
        return False
    # Prefer open drops, wall climbs, and jumps to gratuitous ladder runs.
    for x in np.flatnonzero((f==4).any(0)):
        for i,j in spans(f[:,x]==4):
            if j-i<3 or j-i>9:remove((slice(i,j),x))
    # Some climbing walls projected into open space survive even after real
    # floors and ladders have provided a better way up. Test only the bare
    # vertical web, retaining all joints and mandatory landings.
    bare=(f==2)&np.isin(offset(f,1,0),[0,4])&np.isin(offset(f,-1,0),[0,4])
    for x,y in points:bare[y-1,x]=False
    for x in np.flatnonzero(bare.any(0)):
        for lo,hi in spans(bare[:,x]):
            if hi-lo<4:continue
            under=f[lo-1,x]!=0
            over=hi<H and f[hi,x]!=0
            if under and over and not backing[lo:hi,x].any():continue
            if remove((slice(lo,hi),x),6):continue
            if not under:remove((slice(lo,min(lo+3,hi)),x),3)
    # Discard isolated flecks without changing any required movement.
    islands,n=label(f!=0)
    sizes=np.bincount(islands.ravel())
    for i in range(1,n+1):
        if sizes[i]>4:continue
        cut=islands==i
        if remove(cut):b[cut]=0
    for y in np.where(np.isin(f,[1,7]).any(1))[0]:
        for l,h in spans(np.isin(f[y],[1,7])):
            if h-l<3 or min(f[y,l-1],f[y,h])==0:
                f[y,l:h]=2
                continue
            if h-l<=5 and r.random()<.7:remove((y,slice(l,h)))
    # Don't let a background outlive the facade that held it.
    b[np.isin(f,[1,7])]=0
    for x in range(W):
        for lo,hi in spans(b[:,x]!=0):
            below=lo==0 or f[lo-1,x] or f[lo,x]
            above=hi<H and (f[hi,x] or f[hi-1,x])
            if not (below and above) or hi-lo<2:
                b[lo:hi,x]=0
    for y in range(H):
        for l,h in spans(b[y]>0):
            if h-l<3 and not facades[y,l:h].any() and not f[y,max(0,l-1):h+1].any():b[y,l:h]=0
    # Relate detached landings to nearby floors after trimming, when we know
    # which crevices a player must actually pass through.
    layers,n=label((f!=0)|(b!=0))
    for i in range(1,n+1):
        m=layers==i
        solid=m&(f!=0)
        if not solid.any():
            b[m]=0
            continue
        if (f[m]==13).any():continue
        ys,xs=np.where(solid)
        if (solid.sum()<=10 or np.ptp(xs)<2) and remove(solid,16):
            b[m]=0
    tie_landings(a,points,w,r,extraction,facades)
    carve_bases(f,remove)
    # The earth behind a chamber is continuous across columns, even where a
    # neighbouring opening takes away the roof or the floor in just one column.
    interior=backing&~facades&~np.isin(f,[1,7,13])
    supported=(f!=0)&(f!=4)
    top=np.maximum.accumulate(supported[::-1],axis=0)[::-1]
    base=np.maximum.accumulate(supported,axis=0)
    confident=interior&top&base
    if confident.any():interior&=distance_transform_edt(~confident)<=2
    else:interior[:]=False
    b[interior]=20
    b[backing&~interior&~facades&(f==0)]=0
    b[np.isin(f,[1,7])]=0
    # Small enclosed windows at the lip are an artefact of intersecting
    # the natural and masonry silhouettes. Do not close a genuine opening.
    windows,count=label((b==0)&np.isin(f,[0,4]))
    sizes=np.bincount(windows.ravel())
    for i in np.flatnonzero(sizes<=5):
        if not i:continue
        patch=windows==i
        if (backing&patch).any() or any((offset(b,dx,dy)[patch]==20).any() for dx,dy in ((-1,0),(1,0),(0,1),(0,-1))):
            b[patch]=20
    seams(a)
    it=iter(w['points'])
    if not all(any(u==q for u in it) for q in points):
        raise ValueError('路线包含重合的连续节点，请合并后再试。')
    assert replay(a,points[0],points[-1],w)
    p=dict(start=points[0],goal=points[-1],sketch=points,waypoints=points,
           routes=[dict(name='手绘途经点',points=w['points'])],walk=w,
           finish=dict(gaps=[]),legs=legs,composition=kind,method='surface-v2')
    return a,p

def carve_bases(f,remove):
    """Trim detached stone at its underside, preserving usable top area.
    A small isolating pillar may be two stairs' only shared foothold.
    """
    parts,n=label(f==13)
    for i in range(1,n+1):
        mask=parts==i
        ys,xs=np.where(mask)
        lo,hi=int(xs.min()),int(xs.max())
        low,top=int(ys.min()),int(ys.max())
        w,h=hi-lo+1,top-low+1
        if low<2 or w>17 or h>15 or h<3 or len(xs)<8:continue
        if f[low-1,lo:hi+1].any():continue
        if len(xs)<.63*w*h:continue
        # Keep a connection to any attached slab. Trimming a long column
        # above the junction can leave a two-tile platform floating alone.
        left=lo>0 and np.isin(f[low:top+1,lo-1],[1,2,4,7]).any()
        right=hi<f.shape[1]-1 and np.isin(f[low:top+1,hi+1],[1,2,4,7]).any()
        if w<=4 and h>=6:
            edge=lo if right else hi
            cut=(ys<top-3)|((xs==edge)&(ys<top-1))
        else:
            # A shoulder, an off-centre keel and a shorter opposite lip.
            center=lo+(w-1)*(.34 if (top+lo)%2 else .66)
            rad=np.clip(abs(xs-center)/(.65*w),0,1)
            depth=np.maximum(2,np.rint((h-.5)*(1.-.88*rad**1.4)))
            cut=top-ys>=depth
        if left or right:
            for x in (lo-1,hi+1):
                if not 0<=x<f.shape[1]:continue
                contact=mask[low:top+1,lo if x<lo else hi]&np.isin(f[low:top+1,x],[1,2,4,7])
                if contact.any():
                    root=low+int(np.argmax(contact))
                    cut&=(ys<root)|(np.abs(xs-x)>max(2,w//2+1))
        kept=mask.copy()
        kept[ys[cut],xs[cut]]=False
        if label(kept)[1]!=1:continue
        if not cut.any():continue
        remove((ys[cut],xs[cut]),4)

def prepare(seed,kind,theme,mode,points,progress=None,*,landscape=None):
    from battle import surface_structure
    kind=choose(seed) if kind=='auto' else kind
    points=[q for i,q in enumerate(points) if not i or q!=points[i-1]]
    a,p=section(seed,points,kind,theme=landscape or theme)
    paths=find_paths(a,p['start'],p['goal'])
    if not any(x['profile']=='intact' for x in paths):
        raise ValueError('独立寻路未通过。请拉开相邻折返点。')
    if landscape:a,p,paths=surface_structure(a,p,paths,seed,landscape,kind)
    if progress:
        from make import excavation
        progress(dict(overview(seed,kind,a,p),waypoints=points,legs=excavation(p)))
    items,stats=populate(a,p,[dict(p['walk'],profile='rifle'),*paths],seed,theme,mode=mode)
    return dict(a=a,p=p,paths=paths+[p['walk']],items=items,seed=seed,kind=kind,
                theme=theme,level=template(a,theme),stats=stats,mode=mode)

def build(seed,kind,theme,edition,mode,sketch,progress=None,*,landscape=None):
    from functools import partial
    from common import base
    return base(seed,theme,kind,edition,mode,sketch=sketch,progress=progress,builder=partial(prepare,landscape=landscape))

def anchor_decks(f,b,keep,rng,facades):
    # Work bottom up. Find the actual bearing points of a group of attached
    # slabs. Do not pin every landing to ground or close a crossing path.
    parts,n=label((f==2)|(f==4)|(f==13)|(facades&(b!=0)))
    for group in sorted(range(1,n+1),key=lambda i:np.argmax((parts==i).any(1))):
        mask=parts==group
        if mask.sum()<4 or (f[mask]==13).any():continue
        options=[]
        for y in np.flatnonzero(mask.any(1)):
            deck=mask[y]&(f[y]==2)
            for l,h in spans(deck):
                if h-l<4 or y<2:continue
                prior=np.where(f[:y,l:h]!=0,np.arange(y)[:,None],-1).max(0)
                for i,k in enumerate(prior):
                    x=l+i
                    if k>=0 and (parts[k,x]==group or f[k,x]==4):continue
                    gap=y-k-1
                    if gap<2:continue
                    edge=min(x-l,h-1-x)
                    near=keep[k+1:y,x]
                    cost=.17*gap+min(edge,5)*.47+2.2*near.sum()+rng.random()
                    options.append((cost,x,y,int(k),l,h))
        if not options:continue
        _,x,y,k,l,h=min(options)
        gap=y-k-1
        if k<0 or gap>18:
            # A cliff over a ravine can be a suspended outcrop. Taper its
            # underside, with real thickness beneath the occupied floor.
            if k<0 and y<14:base=0
            else:base=y-int(rng.integers(4,9))
            edge=0
            for row in range(y-1,max(-1,base-1),-1):
                if row<y-3 and l+edge+3<h-edge and rng.random()<.58:edge+=1
                area=slice(l+edge,h-edge)
                rock=(f[row,area]==0)&~keep[row,area]
                f[row,area][rock]=13
            continue
        # A tall unsupported storey can borrow the lower room's footprint.
        # Open lower entrances into it, and leave the stroke itself free.
        width=min(h-l,int(rng.integers(5,10)))
        l=max(l,min(h-width,x-width//2));h=l+width
        b[k+1:y,l:h][~facades[k+1:y,l:h]]=20
        if gap>=6:
            for row in range(y-1,k+1,-1):
                if keep[row,x]:break
                if not f[row,x]:f[row,x]=2
        j=y
        while j-k>8:
            j-=int(rng.integers(4,7))
            if j-k<3:break
            ok=~keep[j,l:h]&(f[j,l:h]==0)
            for i,z in spans(ok):
                if z-i>=4:f[j,l+i:l+z]=2

def join_storeys(f,b,dock,rng):
    """Place access where two real floors overlap, even off the prescribed path."""
    for y in range(4,f.shape[0]-4):
        for l,h in spans(f[y]==2):
            if h-l<4:continue
            if (f[y,max(0,l-1):min(f.shape[1],h+1)]==4).any():continue
            viable=[]
            for x in range(l+1,h-1):
                if dock[y+1,x] or f[y+1:y+4,x].any():continue
                k=y-1
                while k>=0 and not f[k,x]:k-=1
                if k<0 or not 4<=y-k<=8:continue
                if not np.isin(f[k,x-1:x+2],[2,9,13]).all():continue
                if (f[k:y,max(0,x-2):x+3]==4).any() or dock[k+1:y+2,x].any():continue
                if (b[k+1:y,x]==20).sum()<2:continue
                viable.append(x)
            if viable and rng.random()<.83:
                x=int(rng.choice(viable));k=y-1
                while not f[k,x]:k-=1
                f[k+1:y+1,x]=4

def tie_landings(a,points,w,rng,extraction,facades):
    """Merge near ledges or grow real bearing rock under detached storeys.
    Required falls are kept open, even when there is a room right underneath.
    """
    f,b=a
    H,W=f.shape
    swept=extraction|facades
    for x,y in w['points']:swept[y:y+2,x]=True
    def attempt(q):
        prior=a.copy()
        q()
        if replay(a,points[0],points[-1],w):return True
        a[:]=prior
        return False
    def join(y,x,z):
        lo,hi=sorted((x,z))
        f[y,lo+1:hi]=2
    def foot(y,l,h,height):
        trim=0
        for j in range(y-1,y-height-1,-1):
            if (y-j)%3==0 and h-l-2*trim>4:trim+=1
            sl=slice(l+trim,h-trim)
            free=(f[j,sl]==0)&~swept[j,sl]
            if j<y-1:free&=f[j+1,sl]==13
            for left,right in spans(free):
                if right-left>=2:f[j,l+trim+left:l+trim+right]=13
            if not (f[j,sl]==13).any():break
        f[y,l:h][np.isin(f[y,l:h],[1,7])]=2
    layers,n=label((f>0)|(b>0))
    for i in range(1,n+1):
        part=(layers==i)&(f>0)
        if not part.any() or (f[part]==13).any():continue
        ys,xs=np.where(part)
        # A landing can cantilever from a neighbouring building, but a long
        # empty crossing should remain a drop, not become another corridor.
        edges=[]
        for y,x in zip(ys,xs):
            if f[y,x]==4:continue
            for s in [-1,1]:
                for z in range(x+s,x+7*s,s):
                    if z<1 or z>W-2 or swept[y,z]:break
                    if f[y,z]:
                        if layers[y,z]!=i and f[y,z] in (2,9,13):
                            edges.append((abs(z-x),y,x,z))
                        break
        if any(attempt(lambda:join(y,x,z)) for _,y,x,z in sorted(edges)[:4]):continue
        # Prefer an overlap with a room on the floor below. An otherwise
        # unsupported upper platform becomes the cap of a small outcrop.
        choices=[]
        for y in np.unique(ys):
            for l,h in spans(part[y]):
                if h-l<3:continue
                height=min(y,int(rng.integers(5,10)))
                zone=np.s_[y-height:y,l:h]
                usable=~swept[zone]&(f[zone]==0)
                area=usable[::-1].cumprod(0).sum()
                choices.append((int(area)-.7*(int(y)-int(ys.min())),y,l,h,height))
        for score,y,l,h,height in sorted(choices,reverse=True):
            if score>3 and attempt(lambda:foot(y,l,h,height)):break
    # A change of level can put several floors on the very end of an exposed
    # beam. Give such a stack a wider stone footing. Keep drop shafts open.
    for y in range(6,H-13):
        air=(f[y-5:y]==0).all(0)&(b[y-5:y]==0).all(0)&~swept[y-4:y].any(0)
        above=(f[y+1:y+9]!=0)|(b[y+1:y+9]!=0)
        for l,h in spans(air&np.isin(f[y],[1,2,7])):
            if h-l<7 or above[:,l:h].sum()<16 or facades[y,l:h].any():continue
            depth=min(y,int(rng.integers(5,10)),round((h-l)*.68))
            if h-l>=10:
                xs=np.where(above[:,l:h].any(0))[0]
                lo=max(l,l+int(xs.min())-1)
                hi=min(h,l+int(xs.max())+2)
            else:lo,hi=l,h
            if hi-lo>=6:attempt(lambda:foot(y,lo,hi,min(depth,hi-lo-1)))
    # Bridges must link two banks with something actually bearing each end.
    # Short bridges can otherwise be left hanging between two stub tiles.
    for y in np.flatnonzero(np.isin(f,[1,7]).any(1)):
        for l,h in spans(np.isin(f[y],[1,7])):
            def bank(x,step):
                for col in range(x,x+4*step,step):
                    if not 0<=col<W or not f[y,col]:return False
                    if f[y-1,col] or b[y-1,col] or f[y+1,col]:return True
                return False
            if not bank(l-1,-1) or not bank(h,1):
                f[y,l:h]=2
    # Erode flat floating undersides inwards where no landing depends on them.
    for y in range(2,H-9):
        for l,h in spans((f[y]==13)&(f[y-1]==0)&(b[y-1]==0)):
            if h-l<10:continue
            if l>0 and f[y,l-1]==13 or h<W and f[y,h]==13:continue
            for x,side in [(l,1),(h-1,-1)]:
                for d in range(min(7,(h-l)//3)):
                    for j in range(y,y+max(0,4-d//2)):
                        col=x+side*d
                        if f[j,col]!=13 or f[j+1,col]!=13 or f[j+2,col]!=13:break
                        def cut():f[j,col]=0
                        if not attempt(cut):break
