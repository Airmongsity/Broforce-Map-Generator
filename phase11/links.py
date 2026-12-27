"""Search for a second way past a real landmark. Never move scenery or NPCs."""
from section11 import *
from dataclasses import dataclass
from motion import with_props
from brogen.encounters import validate,observation
from scipy.ndimage import label
@dataclass(frozen=True)
class Joint:
    kind:str
    p:tuple
    q:tuple
    change:tuple
    cap:tuple
    def key(self):return (self.kind,self.p,self.q)
    def apply(self,original,shut=False):
        a=original.copy();f,bg=a
        for x,y,val in self.change:
            if f[y,x] not in AIR and (self.kind!='roof' or bg[y-1,x] or bg[y+1,x] or f[y,x] in (12,35,13)):
                bg[y,x]=20
            f[y,x]=val
        if shut:
            for x,y in self.cap:
                f[y,x]=original[0,y,x]
        return a

def proposals(d,o):
    f,bg=d['a'];H,W=f.shape;s,t=d['p']['start'],d['p']['goal']
    reserved=set()
    for item in o:
        if item['type'].startswith('Parallax'):continue
        for x,y in list(local.cells(item))+[(item['x'],item['y'])]:
            reserved.update([(x,y),(x,y-1)])
    for x,y in (s,t):
        reserved.update((x+j,y-1)for j in range(-2,3))
    for y,x in np.argwhere(f==4):
        reserved.update([(x,y),(x,y-1)])
    for y,x in np.argwhere(np.isin(f,[1,7])):
        reserved.update([(x-1,y),(x+1,y)])
    stone=np.isin(f,[2,6,9,13,35,12])
    free=f==0
    # Require a walkable floor and headroom at the mouth on both sides.
    land=free&np.roll(free,-1,axis=0)&np.roll(stone,1,axis=0)
    # Offset chambers. The two mouths define the cross-section, not the
    # route traced before construction. A step inside rock may climb, drop
    # or use a short shaft. Keep surface and room floors at both ends.
    for j in lateral(f,land,stone,reserved):yield j
    for y,x in np.argwhere(land):
        x,y=int(x),int(y)
        if not 7<=x<=W-9 or not 3<=y<H-9:continue
        if stone[y,x+1] and stone[y+1,x+1]:
            v=x+1
            while v<W-6 and v-x<=19 and stone[y,v] and stone[y+1,v] and stone[y-1,v]:v+=1
            if land[y,v] and v-x>=2 and v<W-6:
                height=3 if np.all(stone[y+2,x+1:v]) and free[y+2,x] and free[y+2,v] else 2
                if not np.all(stone[y+height-1,x+1:v]):continue
                if not np.all(stone[y+height,x+1:v]) and v-x>4:continue
                if v-x>12 and height==2:continue
                cells=[(i,j,0) for i in range(x+1,v) for j in range(y,y+height)]
                if any((i,j)in reserved for i,j,k in cells):continue
                u=(x+v)//2
                yield Joint('wall',(x,y),(v,y),tuple(cells),tuple((u,j)for j in range(y,y+height)))
        # A new shaft is allowed through rock and masonry, not through a
        # string of inhabited intermediate air floors.
        z=y+2
        while z<min(H,y+10) and free[z,x]:z+=1
        if z>=H or z>y+9 or not stone[z,x]:continue
        high=z
        while high<min(H,y+15) and stone[high,x]:high+=1
        if high>=H-6 or high>y+14 or high-y<3 or not land[high,x]:continue
        if not all(stone[high-1,x-1:x+2]) or not (free[high,x-1] or free[high,x+1]):continue
        if np.any(f[y:high+1,x-1:x+2]==4):continue
        if any((x,j) in reserved for j in range(y,high+1)):continue
        # The top of an installed ladder must intersect the deck.
        cells=[(x,j,4) for j in range(y,high)]
        yield Joint('roof',(x,y),(x,high),tuple(cells),((x,high-1),))

def lateral(f,land,stone,reserved):
    left=[(int(x),int(y))for y,x in np.argwhere(land)if 6<x<f.shape[1]-9 and y<f.shape[0]-3 and stone[y,x+1]]
    right=[(int(x),int(y))for y,x in np.argwhere(land)if 9<x<f.shape[1]-6 and y<f.shape[0]-3 and stone[y,x-1]]
    for (x,y),(u,v) in itertools.product(left,right):
        if not 3<=u-x<=22 or abs(y-v)>12:continue
        if y==v and u-x<5:continue
        # Vary the vertical transition around the midpoint, respecting
        # marked support. The cap can be one block in a vertical shaft.
        for mid in sorted(range(x+1,u),key=lambda i:abs(2*i-x-u)):
            low,high=sorted((y,v));touched={};blocked=False
            for i in range(x+1,u):
                lo=hi=y if i<mid else v
                if i==mid:lo,hi=low,high
                if not stone[lo-1,i]:blocked=True;break
                height=2 if u-x<=5 else 3
                if not stone[hi+height,i] and hi-lo>=4:height=2
                for z in range(lo,hi+height):
                    if not stone[z,i] or (i,z) in reserved:blocked=True;break
                    touched[i,z]=4 if lo+2<hi and z<hi-1 else 0
                if blocked:break
            if blocked:continue
            if high-low>=3:cap=((mid,high-1),)
            else:cap=tuple(p for p in touched if p[0]==mid)
            yield Joint('bend',(x,y),(u,v),tuple((i,z,k)for (i,z),k in touched.items()),cap)
            break

def board(d,o,a):
    return screen(d,o,a)

def traversal(b,units):
    from equipment import scene
    ends=[(z['x'],z['y']) for z in units if z['type']=='Zipline']
    if not ends:return Walk(b,grounded=True)
    assert len(ends)==2
    w=scene(b,[],[tuple(ends)],{})
    assert w.gear['rides']
    return w

class Lab:
    def __init__(self,d,o,*,draft=None,feedback=True):
        self.draft=draft
        self.feedback=feedback
        self.d,self.o=d,o;self.s,self.t=map(tuple,(d['p']['start'],d['p']['goal']))
        self.a=d['a']
        self.b=board(d,o,self.a)
        self.w=traversal(self.b,o)
        self.marks=[]
        for i,item in enumerate(o):
            x,y,k=item['x'],item['y'],item['type']
            if k=='Cage':targets=[(x-1,y-1),(x+2,y-1)]
            elif k=='CheckPoint' and (x,y)!=self.t:targets=[(x,y)]
            else:continue
            for pt in targets:
                self.marks.append((k,pt,(x,y)))
        self.marks.append(('end',self.t,self.t))
        forward=self.w.search(self.s);reverse=self.w.search(self.t,True)
        self.src,self.end=forward[0],reverse[0]
        self.ref=self.measure(self.w,forward,reverse)
    def best(self,plans,kind,mark):
        return min((plans[p]for k,p,q in self.marks if q==mark and k==kind and p in plans),key=lambda a:a['cost'],default=None)
    def measure(self,w,forward=None,reverse=None):
        a,b=forward or w.search(self.s)
        c,e=reverse or w.search(self.t,True)
        out={}
        for k,p,_ in self.marks:
            if p not in w.stand or p not in a or p not in c:continue
            left=chain(b,p)[::-1];right=chain(e,p)
            turn=sum(len(w.paths[u,v][1])for u,v in itertools.pairwise(left))
            # Measure revisited footprint on the incoming and outgoing legs.
            plan=w.output(left+right[1:]);points=list(map(tuple,plan['points']))
            repeated=set(points[:turn])&set(points[turn+1:])
            out[p]=dict(points=points,via=p,cost=round(a[p]+c[p],2),turn=turn,repeat=len(repeated),
                        fire=self.rays(w,points),**observation(self.o,points))
        return out
    def rays(self,w,pts):
        seen=set()
        for i,x,y,u,v,k in solid_lines(w.a,self.o):
            if self.o[i]['type']=='Mook' and self.o[i]['variation']==6:continue
            for a,b in pts:
                if min(x,u)<=a<=max(x,u) and min(y,v)-1<=b<=max(y,v):
                    seen.add(i);break
        return sorted(seen)
    def shortlist(self):
        # Upper estimate using a hypothetical edge. Rank before building
        # the expensive exact collision graph. No changes to the world here.
        rows=[];D={}
        for k,pt,_ in self.marks:
            if pt in self.ref and pt not in D:
                D[pt]=(self.w.search(pt)[0],self.end if pt==self.t else self.w.search(pt,True)[0])
        for j in proposals(self.draft if self.draft is not None else self.d,self.o):
            best=0;dist=math.dist(j.p,j.q)
            for p,q in ((j.p,j.q),(j.q,j.p)):
                if p not in self.src or q not in self.end:continue
                for k,pt,_ in self.marks:
                    if pt not in self.ref:continue
                    a,b=D[pt]
                    if p not in a or q not in b:continue
                    saving=max(self.src[pt]-self.src[p]-dist-b[q],self.end[pt]-a[p]-dist-self.end[q])
                    best=max(best,saving*(1.45 if k=='Cage' else 1))
            if best>=1:rows.append((round(best,2),j))
        return sorted(rows,key=lambda e:(-e[0],e[1].key()))
    def grid(self,j,shut=False):
        if self.draft is None:return j.apply(self.a,shut)
        return themes.materialize(j.apply(self.draft['a'],shut),self.d['theme'])
    def checked(self,a):
        if self.draft is not None:
            local.verify(dict(self.d,a=a,paths=[]),self.o)
        else:validate(dict(self.d,a=a),self.o)
        return board(self.d,self.o,a)
    def evaluate(self,j):
        a=self.grid(j)
        try:w=traversal(self.checked(a),self.o)
        except AssertionError:return []
        forward=w.search(self.s);reverse=w.search(self.t,True)
        plans=self.measure(w,forward,reverse)
        if not self.ref.keys()<=plans.keys():return []
        if self.d['p'].get('pairedSpan'):
            from brogen.ridgeline import routes
            if not all(routes(w,self.s,self.t,self.d['p']['pairedSpan']).values()):return []
        # No new exit should strand a previously serviceable room.
        F=forward[0];R=reverse[0]
        lost=self.w.stand & self.src.keys() & self.end.keys() - (F.keys()&R.keys())
        if any(abs(x-j.p[0])>1 or j.kind!='roof' for x,y in lost):return []
        ans=[]
        for k,mark in sorted(set((k,q)for k,_,q in self.marks)):
            old=self.best(self.ref,k,mark);new=self.best(plans,k,mark)
            if not old or not new:continue
            p=new['via']
            gain=old['cost']-new['cost']
            relative=(old['cost']-self.ref[self.t]['cost'])-(new['cost']-plans[self.t]['cost'])
            if gain<3 or not set(j.cap)&set(new['points']):continue
            if k!='end' and relative<3:continue
            changed=len(set(old['points'])-set(new['points']))
            repeat=old['repeat']-new['repeat']
            score=(min(relative if k!='end' else gain,48)+min(changed,25)*.48+max(-12,min(16,repeat))*1.3+
                   (16 if k=='Cage' else 0)+4*len(set(old['fire'])-set(new['fire']))-
                   .12*len(j.change))
            ans.append((round(score,2),k,p,mark,j,old,new,plans[self.t]))
        return ans
    def compare(self):
        rows=self.shortlist()
        pool=[];examined=[]
        # Also examine other parts of the map when several positions
        # on the same floor could hold essentially the same ladder.
        indices=[]
        for idx,(_,j) in enumerate(rows):
            if any(math.dist(rows[t][1].p,j.p)<4 for t in indices):continue
            indices.append(idx)
        indices=indices[:12]+[i for i in range(min(len(rows),6)) if i not in indices[:12]]
        for idx in indices:
            _,j=rows[idx];found=self.evaluate(j)
            pool+=found;examined.append([j.key(),round(max((q[0]for q in found),default=0),2)])
        # Among geometrically useful links, prefer a different set of
        # encounters. No assumed damage weight for a spawn or a sprite.
        def priority(row):
            score,_,_,_,_,old,new,_=row
            changed=(old['contact']!=new['contact'] or old['fire']!=new['fire'])
            return (not (self.feedback and changed),-score)
        for score,k,p,mark,j,old,new,main in sorted(pool,key=priority):
            closed=self.grid(j,True)
            try:cw=traversal(self.checked(closed),self.o)
            except AssertionError:continue
            sealed=self.measure(cw)
            foil=self.best(sealed,k,mark)
            if not foil or self.t not in sealed or foil['cost']-new['cost']<3:continue
            if self.d['p'].get('pairedSpan'):
                from brogen.ridgeline import routes
                if not all(routes(cw,self.s,self.t,self.d['p']['pairedSpan']).values()):continue
            if k!='end' and foil['cost']-sealed[self.t]['cost']-(new['cost']-main['cost'])<3:continue
            # Re-open the cap with its specified tile. Shooting a block won't
            # create ladder rungs. That separate test uses actual cuts.
            original=self.a if self.draft is None else self.draft['a']
            healed=j.apply(original,True)
            for x,y in j.cap:healed[0,y,x]=next(k for i,z,k in j.change if (i,z)==(x,y))
            assert np.array_equal(healed,j.apply(original))
            return dict(kind=k,pt=p,target=mark,j=j,first=old,open=new,shut=foil,
                        direct=[self.ref[self.t],main,sealed[self.t]],log=examined,all=len(rows))
        return dict(log=examined,all=len(rows))
