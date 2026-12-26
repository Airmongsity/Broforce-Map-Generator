"""Conditional traversal for the atlas. Neither the source arrays nor legacy
static replay are modified. Each graph is a single snapshot of moving objects.
"""
from motion import Walk, collision_rows, AIR, HELD, hits_spike, loc
import math

def cable_height(bottom,dy,width,step):
    """One rounding at tile centres, identical when traversed in reverse."""
    return round((bottom*width+step*dy-2*min(step,width-step))/width)

class SceneWalk(Walk):
    """Replay against the chosen snapshot's graph. Not a physics replay."""
    def check_plan(self,start,end,out):
        if out.get('snapshot',self.gear['phase'])!=self.gear['phase']:return False
        pts=list(map(tuple,out['points']))
        if not pts or pts[0]!=start or pts[-1]!=end or out['breaks']:return False
        j=0;price=0
        for k,stop in out['actions']:
            if not j<stop<len(pts):return False
            a,b=pts[j],pts[stop]
            if self.paths.get((a,b))!=(k,tuple(pts[j+1:stop+1])):return False
            price+=self.g[a][b];j=stop
        return j==len(pts)-1 and round(price,5)==out['cost']

    def output(self,nodes):
        return dict(super().output(nodes),snapshot=self.gear['phase'])

def pairs_in(m):
    # Map.GetOtherZiplinePoint handles tags before the fallback to list order.
    # Restrict this version to unambiguous untagged pairs.
    items=[d for d in m.find('DoodadList') if d.findtext('type')=='Zipline'
           and d.findtext('onlyInHardMode')!='true']
    if len(items)%2 or any(d.findtext('tag') or d.findtext('Tag') for d in items):return []
    pts=[loc(d.find('position'))for d in items]
    return [(a,b) for a,b in zip(pts[::2],pts[1::2]) if a[0]!=b[0]]

def vehicle_perches(f,items):
    """Local Platform BoxCollider top faces, px relative to settled base.
    Retain column centres inside the collider and snap to the nearest row.
    Omit the moving rear ramp (truck facing and tilt are unknown).
    """
    faces={8:[(-29,29,24),(-16,20,52)],9:[(-4,12,16)],10:[(-4,12,16)],
           11:[(-29,29,51)]}
    seats=set()
    for kind,x,y,v in items:
        if kind!='Vehicle' or v not in faces or not 0<=x<len(f[0]) or not 0<y<len(f):continue
        ground=next((j for j in range(y-1,max(-1,y-5),-1) if f[j][x] not in AIR),None)
        if ground is None:continue
        for a,b,h in faces[v]:
            row=ground+1+math.floor(h/16+.5)
            for col in range(x+math.ceil(a/16),x+math.floor(b/16)+1):
                if 0<=col<len(f[0]) and row+1<len(f) and all(f[j][col] in AIR for j in range(ground+1,row+2)):
                    seats.add((col,row))
    return seats

def scene(b,items,cables,spikes,lower=False,*,omit_top=()):
    f=collision_rows(b)
    terrain=b.copy()
    h,n=b.shape[1:]
    baskets=set();tops=set()
    for kind,x,y,v in items:
        if kind!='Vehicle' or v!=7 or not 2<=x<n-2 or not 0<y<h:continue
        # MookBlimpAI's hover target is 64px above the ground beneath the centre.
        # Snap the gondola and balloon separately. Only the basket has side collision.
        if lower:
            j=next((j for j in range(y-1,-1,-1) if f[j][x] not in AIR),None)
            if j is not None:y=min(y,j+5)
        if y+2>=h or any(f[y][u] not in AIR for u in range(x-1,x+2)):continue
        for u in range(x-1,x+2):
            terrain[0,y,u]=30
            baskets.add((u,y+1))
        if y+6<h and (x,y) not in omit_top:
            tops.update((u,y+5) for u in range(x-2,x+3))
    vehicles=vehicle_perches(f,items)
    w=SceneWalk(terrain,spikes=spikes,perches=tops|vehicles)
    w.gear={'basket':sorted(baskets&w.stand),'top':sorted(tops&w.stand),'rides':[],
            'vehicles':sorted(vehicles&w.perches),'cables':cables,'phase':'lower' if lower else 'spawn','grabs':[]}
    def connect(a,z,trace,kind,price):
        if a not in w.g or z not in w.g or trace[0]!=a or trace[-1]!=z:return False
        if not all(p in w.g and p not in w.low for p in trace):return False
        if hits_spike(kind,a,trace[1:],w.spikes):return False
        if any(math.dist(p,q)!=1 for p,q in zip(trace,trace[1:])):return False
        if price>=w.g[a].get(z,math.inf):return False
        w.g[a][z]=w.r[z][a]=price
        w.paths[a,z]=kind,tuple(trace[1:])
        return True

    # Allow the last part of a sprint jump to meet the outside face of a
    # gondola. Do not invent a floor in midair. Subsequent mantle is separate.
    for u,v in sorted(baskets):
        for sign in (-1,1):
            z=(u-sign,v-1)
            if z not in w.g or z in w.stand:continue
            for arc,_ in HELD.values():
                dx,dy=arc[-1]
                a=(z[0]-sign*dx,z[1]-dy)
                if a not in w.stand or dy>0:continue
                trail=[a]+[(a[0]+sign*x,a[1]+y)for x,y in arc]
                if connect(a,z,trail,'catch_basket',dx+.6):
                    w.gear['grabs'].append(trail)

    # An atomic cable traversal keeps the hanging states separate from free
    # flight. A player may jump to catch from either end. Walking through a
    # cable cell must not grant a new floor or permit a reversal in the air.
    for p,q in w.gear['cables']:
        for a,z in ((p,q),(q,p)):
            def bank(p):
                return next(((p[0],p[1]-d) for d in (1,2) if (p[0],p[1]-d) in w.stand),None)
            start=bank(a);end=bank(z)
            if not start or not end:continue
            dx=z[0]-a[0];dy=z[1]-a[1]
            if abs(dx)<4 or abs(dy)>abs(dx):continue
            sign=1 if dx>0 else -1
            x,y=start
            # First jump over the rope, then cross its attachment height
            # from above. Foot height along the chord is one tile below it.
            trail=[start,(x,y+1),(x,y+2),(x+sign,y+2)]
            x+=sign;y+=2
            for j in range(1,abs(dx)+1):
                h1=cable_height(a[1]-1,dy,abs(dx),j)
                if j>1:
                    x+=sign;trail.append((x,y))
                while y!=h1:
                    y+=1 if y<h1 else -1;trail.append((x,y))
            # Use a short dismount jump onto the bank when the last
            # hanging position is below the lip.
            if dy>0:
                split=next(j for j,pt in enumerate(trail) if pt[0]==end[0])
                x,y=trail[split-1]
                trail=trail[:split]
                if end[1]-y>2:continue
                while y<end[1]+1:
                    y+=1;trail.append((x,y))
                trail.extend([(end[0],y),end])
            elif trail[-1]!=end:
                if trail[-1]!=(end[0],end[1]+1):continue
                trail.append(end)
            kind='climb_rope' if dy>0 else 'slide_rope'
            cost=3+math.hypot(dx,dy)*(110/(60 if dy>0 else 200))
            if connect(start,end,trail,kind,cost):
                w.gear['rides'].append(trail)
    return w
