"""A procedural Forest landscape. All geometry, material rules and dimensions
are authored for this experiment. No layout, masks or learned weights are loaded.

See README.md for the observations used as qualitative references.
"""
import random

import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter, label

from brogen.canvas import size
AIR, BRIDGE, BUNKER, LADDER, STONE, ROCK, EARTH, BACK, SOIL = 0, 1, 2, 4, 9, 12, 13, 20, 35


def line(anchors, amp, rng):
    W,H=size()
    """A hand-cut contour, keeping specified terraces level."""
    points = sorted(anchors)
    out = np.zeros(W, int)
    for (a, h), (b, k) in zip(points, points[1:]):
        if a == b:
            out[a] = k
            continue
        t = np.linspace(0., 1., b-a+1)
        if h != k:
            # Different attack and release on either side of each shelf.
            if rng.random()<.5:
                t=t**rng.uniform(.72,1.47)
            else:
                t=1-(1-t)**rng.uniform(.75,1.35)
            t = .52*t + .48*t*t*(3-2*t)
            waves = np.array([rng.uniform(-amp,amp) for _ in range((b-a)//3+2)])
            deviations = np.interp(t,np.linspace(0,1,len(waves)),waves)*np.sin(t*np.pi)
        else:
            deviations = 0.
        out[a:b+1] = np.rint(h+t*(k-h)+deviations).astype(int)
    return out


def compressed(points):
    """Keep corners of a polyline, including right-angle turns inside buildings."""
    trace = []
    for x,y in points:
        p=[int(x),int(y)]
        if trace and p==trace[-1]:
            continue
        while len(trace)>1:
            dx,dy=p[0]-trace[-1][0],p[1]-trace[-1][1]
            u,v=trace[-1][0]-trace[-2][0],trace[-1][1]-trace[-2][1]
            if dx*v!=dy*u or dx*u+dy*v<=0:
                break
            trace.pop()
        trace.append(p)
    return trace


class Landscape:
    def __init__(self,seed):
        W,H=size()
        self.seed=int(seed)
        self.rng=random.Random(self.seed)
        # Detail choices cannot redraw the larger landforms.
        self.details=random.Random(self.seed ^ 0x37A9C5)
        self.r=self.rng.randint
        self.np=np.random.default_rng(self.seed%(1<<64))
        self.a=np.zeros((H,W),np.uint8)
        self.b=np.zeros_like(self.a)
        self.bridges=[]
        self.towers=[]
        self.anchors=[]

    def noise(self,sigma):
        W,H=size()
        n=gaussian_filter(self.np.normal(size=(H,W)),sigma)
        return n/max(float(n.std()),1e-8)

    def plot(self):
        W,H=size()
        # One major opening and a smaller, offset counterweight. The upper road
        # alternately spans the opening, roofs it, or descends into a saddle.
        r=self.r
        self.kind=k=self.rng.choice(['崖口吊桥','天生石拱','断层峡谷','山腰关隘'])
        self.left=L=r(13,min(21,W//5+1))
        self.right=R=r(W-min(24,W//4),W-15)
        self.sign=self.rng.choice((-1,1))
        self.unit=u=self.rng.choice([4,4,5])
        self.depths=(r(1,3),r(2,4))
        self.exposed=k in ('山腰关隘','断层峡谷') or r(0,3)==0
        if k=='山腰关隘':
            self.depths=(r(1,2),r(3,4))
        if k=='断层峡谷':
            self.depths=(r(3,4),r(1,2))
        low_l,low_r=r(5,10),r(5,13)
        if k=='山腰关隘':
            low_l,low_r=r(4,7),r(14,18)
        # Reserve air over the shaft exits even on a shallow canvas.
        self.depths=tuple(min(count,(H-6-low)//u)
                          for count,low in zip(self.depths,(low_l,low_r)))
        h1,h2=low_l+u*self.depths[0],low_r+u*self.depths[1]
        self.ends=(h1,h2)
        mid=r(W*35//100,W*65//100)
        span=r(12,25)
        if k=='断层峡谷':mid,span=r(W*49//100,W*60//100),r(17,29)
        self.cliffs=(p,q)=(max(L+13,mid-span//2), min(R-11,mid+(span+1)//2))
        flank=R-q
        if k=='崖口吊桥':
            h=r(max(21,h1-2,h2-5),34)
            # An incised upper crossing, one abutment recessed into the slope.
            roof=[(p-4,h),(q+5,h)]
            if flank>=17 and self.r(0,1):
                roof.extend([(q+8,h+3),(q+10,h+3)])
            self.bridges.append((p,q,h,'上'))
            self.hold=(q+2,h)
        elif k=='断层峡谷':
            h=r(15,21)
            lip=p-7
            ridge=max(h+6,h1+r(2,7))
            roof=[(L+7,h1+2),(lip-3,ridge),(lip+2,ridge),(p-2,h+1),(p,h),(q+4,h)]
            self.hold=(lip,ridge)
            self.bridges.append((p,q,h,'上'))
        elif k=='山腰关隘':
            h=max(h2,r(25,34))
            roof=[(p-5,h1+r(1,3)),(p,h1+r(4,7)),(p+2,h1+r(4,6)),(q-7,h),(q+5,h)]
            self.hold=(q-3,h)
        else:
            h=max(h1,h2,r(29,37))
            s=mid+r(-3,3)
            roof=[(p-4,h-r(6,11)),(s-6,h),(s+5,h),(q+5,h-r(2,8))]
            self.hold=(s,h)
        # Keep the two access courts free. There is just one long flat landing.
        edge1=low_l+r(-1,4) if self.exposed else h1+r(-6,4)
        edge2=h2+r(-5,7)
        if k=='断层峡谷':edge2=h2+r(5,13)
        anchors=[(0,edge1),(7,edge1),(L-5,h1),(L+5,h1),
                 *[(x,y) for x,y in roof if L+5<x<R-5],
                 (R-5,h2),(R+5,h2),(W-7,edge2),(W-1,edge2)]
        self.upper=line(anchors,1.7,self.rng)
        np.minimum(self.upper,H-6,out=self.upper)
        if k=='断层峡谷':
            self.upper[p:q+1]=h
        if self.exposed:
            self.upper[:L+5]=low_l
            self.upper[:8]=edge1
            self.upper[8:L-2]=np.rint(np.linspace(edge1,low_l,L-10)).astype(int)
        self.hold=self.hold[0],int(self.upper[self.hold[0]])
        self.mouth=self.r(max(L+13,p-4),min(q+4,R-13))
        # The underground relief moves independently of the crest. Curved
        # basins give way to narrow sheltered cuts and broad rock shelves.
        a=self.mouth
        split=r(4,8)
        basin=r(3,9)
        spur=max(L+7,a-split-6)
        ledge=min(R-6,a+split+6)
        low=[(0,low_l),(L+5,low_l),(spur,basin+r(1,5)),
             (a-split,basin),(a+split,basin),(ledge,basin+r(2,5)),(R-5,low_r),(W-1,low_r)]
        self.lower=np.minimum(line(low,1.75,self.rng),self.upper-7)
        self.lower[:L+6]=low_l
        self.lower[R-5:]=low_r
        self.lower=np.maximum(self.lower,2)
        if (not self.bridges and (k=='山腰关隘' or r(1,4)>1)) or r(1,4)==1:
            floor=int(min(self.lower[a-split:a+split+1]))
            self.lower[a-split:a+split+1]=floor
            self.bridges.append((a-split,a+split,floor,'下'))

    def rock(self):
        W,H=size()
        a,b=self.a,self.b
        L,R=self.left,self.right
        x=np.arange(W)
        Y=np.arange(H)[:,None]
        r=self.r
        ridge=self.upper
        base=self.lower
        empty=np.zeros_like(a,bool)
        # The roof breaks out to daylight at the span and returns into shadow
        # under successive shoulders. No constant-radius tunnel brushes.
        p,q=self.cliffs
        shoulder=r(1,5)
        ceiling=line([(0,base[L]+4),(L+5,base[L]+4),
                      (L+10,base[L]+r(5,9)),(p,r(12,18)),
                      ((p+q)//2,int(ridge[(p+q)//2])-r(2,5)),
                      (q+4,r(14,22)),(R-6,base[R]+shoulder+3),(R-4,base[R]+4),
                      (W-1,base[R]+4)],2.3,self.rng)
        ceiling=np.maximum(base+4,np.minimum(ridge-r(4,6),ceiling))
        ceiling[:L+5]=base[L]+self.unit-1
        ceiling[R-4:]=base[R]+self.unit-1
        corridor=(x>=L-4)&(x<=R+4)&(Y>base)&(Y<=ceiling)
        empty|=corridor
        for l,h,y,which in self.bridges:
            for d in range(y):
                yy=y-1-d
                # The abutments break into rock, not two straight walls.
                dx=round(min(4,d*.23)+1.2*np.sin(d*.45))
                left=l+1+dx
                right=h-1-round(min(3,d*.17)+np.sin(d*.55))
                if which=='下':
                    empty[yy,left:right+1]=True
                elif yy>=1:
                    for xx in range(left,right+1):
                        if yy>base[xx]:
                            empty[yy,xx]=True
        # Foreground material layering. Preserve a loose earth rind around
        # the cave core. Field variation changes the rock, never the outline.
        body=(Y<=ridge)&~empty
        depth=distance_transform_edt(np.pad(body,6,mode='edge'))[6:-6,6:-6]
        veins=self.noise((1.1,2.8))
        grain=self.noise((.42,.52))
        seam=self.noise((1.8,5.0))
        a[body]=EARTH
        core=body & (depth>=1.41) & ((depth+veins*.96+grain*.62+seam*.38)>2.45)
        a[core]=ROCK
        a[body&(depth==1)&(veins>1.23)&(grain>-.6)]=SOIL
        # Apparent deep shadow is localized at alcoves. A generous sky window
        # reads through the arch, with the background touching the lower rim.
        proximity=distance_transform_edt(~body)
        cut=(x>p-r(3,7))&(x<q+r(1,8))
        width=(R-L)*.17
        holes=((x-self.mouth)/(width*1.05))**2
        holes=holes+((Y-base-8)/(r(8,14)))**2
        dark=corridor & (holes+seam*.15>.96)
        if self.kind=='天生石拱':
            dark=corridor & ((holes+seam*.12>1.55)|(proximity<1.8))
        if any(typ=='上' for *_,typ in self.bridges):
            dark &= (x<=p+1)|(x>=q-1)|(proximity<1.6)
        if self.kind=='山腰关隘':
            dark|=corridor&(x>=q-4)
        b[dark | (empty & (proximity<=1.3) & (seam>.05) & ~cut)] = BACK
        for l,h,y,which in self.bridges:
            a[y,l+1:h]=BRIDGE
            for x0,step in [(l,1),(h,-1)]:
                a[y-1,x0+step]=BRIDGE
                if h-l>9:
                    a[y-1,x0+step*2]=BRIDGE
                a[y,x0]=BUNKER
                a[y-1,x0]=EARTH
        self.ceiling=ceiling

    def coping(self,x,y):
        W,H=size()
        # Echo a bearing wall in the floor material, without placing any object.
        if 0<=x<W and 0<y<H and self.a[y,x]==AIR:
            if self.a[y-1,x] in (ROCK,EARTH,SOIL):
                self.a[y-1,x]=BUNKER
            elif self.a[y-1,x] in (BUNKER,STONE):
                self.a[y-1,x]=SOIL

    def shaft(self,c,num,side):
        W,H=size()
        """Offset service galleries match the surface court and the cave mouth."""
        floor=int(self.lower[c])
        u=self.unit
        rng,r=self.rng,self.r
        a,b=self.a,self.b
        exterior=self.exposed and side==1
        # Carry the opening on the cave side; move the buried wall and
        # staircase inward on higher landings. Stagger the exposed seam.
        stairs=[]
        for j in range(num):
            y=floor+j*u
            pivot=c+side*(j%2)+(-side if j==0 else 0)
            left=pivot-r(4,6)
            right=pivot+r(4,6)
            if exterior:
                left=c-r(2,4)-max(0,num-2-j)
                right=c+5
            if j==0:
                if side>0:right=c+4
                else:left=c-4
            # A side-cut store opens into the slope. Pull it away from the
            # centre so the other side can retain its compact stairwell.
            if num>=2 and j==num-2 and side<0:
                right=min(W-7,right+self.details.randint(4,9))
            if exterior:
                left=max(c-5,min(c-2,left+j//2))
            x=c+side*(r(1,2) if j%2==0 else -r(1,3))
            stairs.append(x)
            for yy in range(y+1,y+u):
                a[yy,left:right+1]=AIR
                b[yy,left:right+1]=BACK
                for z in (left,right):
                    if (j==0 and (z-c)*side>0) or (exterior and z==left):continue
                    if j==0 and (z-c)*side<0 and a[yy,z-side]==AIR:continue
                    a[yy,z] = EARTH if yy==y+(u//2) else BUNKER
            for yy in [y,y+u]:
                a[yy,left:right+1]=STONE if exterior and yy>floor else BUNKER
                for z in [left+2,right-2]:
                    if r(0,3) and not exterior:a[yy,z]=EARTH
            if right-left>=13 and side<0:
                # A ledge deep in the mountain has a narrow firing slit.
                a[y+u-2:y+u,c+4]=BUNKER
                a[y,c+7]=SOIL
            if j>0 and rng.random()<.42:
                self.coping(left+1 if side>0 else right-1,y+1)
        pts=[]
        for j,x in enumerate(stairs):
            y=floor+j*u
            a[y+1:y+u+1,x]=LADDER
            b[y+1:y+u+1,x]=BACK
            pts.extend([(x,y+1),(x,y+u+1)])
        self.anchors.append(dict(x=c, floors=num, ladders=stairs))
        return pts

    def beacon(self,c,y,levels,dirn,spread):
        W,H=size()
        rng,r=self.rng,self.r
        a,b=self.a,self.b
        # The lowest gallery is broad. Upper eaves hang over the void on one
        # side while a shorter counterweight returns to the previous landing.
        y=int(y)
        start=c
        tower=[]
        w=spread
        l,h=c-w//2,c+(w-1)//2
        for x in range(l,h+1):
            if a[y,x] in [EARTH,SOIL,ROCK] and r(0,2):
                a[y,x]=BUNKER
        for j in range(levels):
            dy=self.unit if j==0 or r(0,4) else 4
            z=y+dy
            if z>H-5:break
            width=max(4,w-r(1,3))
            center=c+dirn*(r(1,3) if j==0 or width>6 else r(0,1))
            if levels>=3 and j>=1 and rng.random()<.65:
                center=c-dirn*r(1,2)
            ll,hh=center-width//2,center+(width-1)//2
            ll,hh=max(2,ll),min(W-3,hh)
            if max(l,ll)+1>min(h,hh)-1 or np.any(a[z,ll:hh+1]!=AIR):break
            choices=[x for x in range(max(l,ll)+1,min(h,hh)) if a[y,x] in (EARTH,BUNKER,STONE,SOIL)
                    and not np.any(a[y+1:z+1,x]!=AIR)]
            if not choices:break
            ladder=choices[-1] if j%2 else choices[0]
            # Keep the upper sky asymmetric, close only one side of a gallery.
            for yy in range(y+1,z+1):
                t=(yy-y)/dy
                left=round(l*(1-t)+ll*t)
                right=round(h*(1-t)+hh*t)
                b[yy,left:right+1]=BACK
            a[z,ll:hh+1]=STONE
            if width>=9 and rng.random()<.6:
                a[z,hh-2:hh]=SOIL
            if j==0 and levels>1:
                wall=(max(l,ll) if ladder>center else min(h,hh))
                if abs(wall-ladder)>=3:
                    a[z-2:z,wall]=STONE
                    if rng.random()<.5:self.coping(wall-(1 if ladder<wall else -1),y+1)
            a[y+1:z+1,ladder]=LADDER
            b[y+1:z+1,ladder]=BACK
            tower.append([ll,hh,z,ladder])
            c,l,h,y,w=center,ll,hh,z,width
        if tower:
            self.towers.append(dict(x=start, decks=tower))

    def crosscut(self,c,base,levels,direction):
        W,H=size()
        # A stair threaded across the fall line, with wider galleries at its
        # turning points. The ledges are cut first, then the connecting holes.
        r=self.r
        a,b=self.a,self.b
        y=base
        x=c
        stops=[]
        holes=[]
        first_width=r(7,12)
        for j in range(levels):
            rise=r(4,5)
            run=direction*r(3,6)
            if x+run<9 or x+run>W-10:
                direction*=-1
                run=-run
            if j==levels-1:rise=4
            if y+rise>H-5:break
            left=min(x,x+run)-r(2,5)
            right=max(x,x+run)+r(2,5)
            if j==0:
                left-=r(1,4)
                right+=r(1,3)
                left=min(left,x-first_width//2)
            left=max(6,left)
            right=min(W-7,right)
            # Leave one end open when the room looks out across empty space.
            a[y+1:y+rise,left:right+1]=AIR
            b[y+1:y+rise,left:right+1]=BACK
            for wx in (left,right):
                d=-1 if wx==left else 1
                if a[y+1,wx+d]!=AIR:
                    a[y+1:y+rise,wx]=BUNKER
                    a[y+2,wx]=EARTH
            for dy in [0,rise]:
                a[y+dy,left:right+1]=BUNKER
                a[y+dy,left+2:left+2+r(1,3)]=EARTH
                a[y+dy,right-2:right]=SOIL
            if j!=levels-1:
                self.coping(right-1 if run>0 else left+1,y+1)
            x+=run
            stops.extend([(x,y+1),(x,y+rise+1)])
            holes.append((x,y,y+rise))
            y+=rise
            if j==levels//2 or r(1,4)==1:
                direction*=-1
        for xx,y0,y1 in holes:
            a[y0+1:y1+1,xx]=LADDER
            b[y0+1:y1+1,xx]=BACK
        return stops

    def gallery_exit(self,stops,terrace,rightward):
        W,H=size()
        """Cut a real mouth for the lower store and a hatch for its upper end."""
        a,b=self.a,self.b
        x0,y0=stops[0]
        x1,y1=stops[-1]
        out=x0
        step=1 if rightward else -1
        for d in range(1,25):
            xx=x0+step*d
            if xx<7 or xx>W-8:break
            out=xx
            if d>4 and int(terrace[xx])<y0+1:break
            crown=y0+3+(d//5)%2
            a[y0:crown,xx]=AIR
            b[y0:crown,xx]=BACK
            if a[y0-1,xx]==AIR or d<=4:
                a[y0-1,xx]=BUNKER
            if d<7 and a[crown,xx] in (EARTH,ROCK):
                a[crown,xx]=BUNKER
        # Climb to daylight without burying an unrelated roof in ladder cells.
        hatch=int(terrace[x1])
        original_x=x1
        while hatch-y1>=8:
            height=self.details.randint(4,5)
            sign=1 if x1<12 else (-1 if x1>W-13 else self.details.choice([-1,1]))
            if abs(x1-original_x)>3:sign=-1 if x1>original_x else 1
            xn=x1+sign*self.details.randint(2,3)
            landing=y1+height-1
            left,right=min(xn,x1)-2,max(xn,x1)+2
            for yy in range(y1,landing):
                a[yy,x1-1:x1+2]=AIR
                b[yy,x1-1:x1+2]=BACK
            a[landing,left:right+1]=BUNKER
            a[landing+1:landing+4,left:right+1]=AIR
            b[landing+1:landing+4,left:right+1]=BACK
            a[y1:landing+1,x1]=LADDER
            b[y1:landing+1,x1]=BACK
            y1=landing+1
            stops.extend([(x1,y1),(xn,y1)])
            x1=xn
            hatch=int(terrace[x1])
        if y1<=hatch:
            a[y1:hatch+1,x1]=LADDER
            b[y1:hatch+1,x1]=BACK
        return out,max(y1,hatch+1)

    def outposts(self,surface):
        W,H=size()
        """Survey shoulders AFTER construction. A slope gets a cantilever,
        a meadow gets a pierced shelter, and a summit can remain empty."""
        rng=self.details
        a,b=self.a,self.b
        skyline=np.array([max(np.flatnonzero(a[:,x]!=0),default=0) for x in range(W)])
        built=(skyline>surface+2)
        floor_ok=np.array([a[surface[x],x] not in (AIR,LADDER,BRIDGE) for x in range(W)])
        clear=floor_ok & ~built
        clear[:8]=False
        clear[W-8:]=False
        # An existing deck needs a little sky between it and a new eave.
        clear[np.convolve(built.astype(int),np.ones(5,int),'same')>0]=False
        ids=np.flatnonzero(np.diff(clear.astype(int),prepend=0,append=0)).reshape(-1,2)
        intervals=sorted([(int(r-l),int(l),int(r-1)) for l,r in ids if r-l>=6],reverse=True)
        if not intervals:return
        target=rng.choice([2,2,3])
        sites=[]
        for n,l,r in intervals:
            if len(sites)>=target:break
            if n>=21 and not sites:
                mid=(l+r)//2
                sites.append((l,mid-2))
                sites.append((mid+2,r))
            else:sites.append((l,r))
        for j,(l,r) in enumerate(sites):
            width=min(r-l+1,rng.randint(6,10) if j==0 else rng.randint(4,7))
            l=rng.randint(l,r-width+1)
            r=l+width-1
            base=surface[l:r+1]
            low,high=int(base.min()),int(base.max())
            deck=high+3 if high>low+1 else high+4
            if deck>H-10:continue
            near=l if base[0]>base[-1] else r
            xx=min(range(l+1,r),key=lambda col:abs(deck-int(surface[col])-4)+rng.random())
            bottom=int(surface[xx])
            # On a sheer edge the bracket stops partway across the drop.
            if deck-bottom>7:continue
            a[deck,l:r+1]=STONE
            if j==0 and width>=8:
                a[deck,l+3:l+5]=BUNKER
            foot=min(near+2,r) if near==l else max(near-2,l)
            for z in range(l,r+1):
                y0=int(surface[z])
                if deck-y0<=7:
                    if abs(z-xx)<2 or abs(z-near)<2 or rng.random()<.45:
                        b[y0+1:deck+1,z]=BACK
                    else:
                        b[deck-1:deck+1,z]=BACK
                if abs(z-xx)<=1 and a[y0,z]==EARTH:
                    a[y0,z]=BUNKER
            a[bottom+1:deck+1,xx]=LADDER
            b[bottom+1:deck+1,xx]=BACK
            if j==0 and high-low<=2:
                # Horizon-facing wing, staggered against the first stair.
                ext=1 if near==l else -1
                xl=xx+2*ext
                if xl>=r or xl<=l:
                    ext=-ext
                    xl=xx+2*ext
                if l<xl<r and width>=6:
                    u=deck+4
                    e=max(l,min(xl-1 if ext>0 else xl-3,r-3))
                    f=min(r,e+rng.randint(3,5))
                    a[u,e:f+1]=STONE
                    a[deck+1:u+1,xl]=LADDER
                    b[deck+1:u+1,e:f+1]=BACK
                    if abs(xl-xx)>1:self.coping(xx,deck+1)
            elif high-low>=2:
                if abs(near-xx)>2:a[deck-1,near]=STONE
                self.coping(foot,deck+1)
            else:
                end=l if xx>(l+r)//2 else r
                a[deck-1,end]=STONE
                if rng.random()<.75:self.coping(end,deck+1)

    def recede(self):
        # Only remove unconnected background specks. Keep all foreground matter.
        cc,n=label((self.a!=0)|(self.b!=0))
        size=np.bincount(cc.ravel())
        small=(cc!=0)&(size[cc]<=4)
        self.b[small & (self.a==0)]=AIR
        # A full-height sheet of rear wall hides the angular silhouette in
        # dense forest. A cutout near a roof reads as a real window.
        for tower in self.towers:
            for left,right,z,x in tower['decks']:
                if right-left<5:continue
                edge=left+1 if x>=(left+right)/2 else right-2
                if abs(x-edge)>1 and abs(x-edge-1)>1:
                    self.b[z-2:z,edge:edge+2]=AIR

    def frontier(self,kind):
        W,H=size()
        """Compose from a central *void*. The taller bank owns the fort.
        The low road stays exposed and the two banks need not echo in mass."""
        r=self.r
        self.kind=kind
        self.unit=self.rng.choice([4,4,5])
        self.sign=self.rng.choice([-1,1])
        self.depths=()
        a,b=self.a,self.b
        high=kind=='孤崖渡口'
        city=kind=='半山营地'
        # Leave at least four columns before the far shoulder and 24
        # beyond it. A narrow map takes that space from the bridge span.
        left=r(18,max(18,min(W-57,W*40//100))) if high else r(16,W*28//100)
        right=min(W-28,left+(r(20,29) if high else r(7,16)))
        low=r(8,14)
        start=low+r(1,5)
        end=low+r(-3,5)
        peak=min(H-6,r(28,39)) if city else r(18,29)
        if high:
            start=min(H-6,r(29,40))
            peak=r(10,17)
        c=r(max(W*55//100,right+4),W-24)
        # Alternating a sharp edge with a long shelf changes which side owns
        # the airy part of the picture, while keeping a broad natural silhouette.
        if high:
            controls=[(0,start),(9,start),(left-7,start-r(2,6)),(left-3,start-r(8,12)),
                      (left,low),(right,low),(right+7,peak),(c+5,peak),
                      (W-12,end+r(0,3)),(W-7,end),(W-1,end)]
        elif city:
            end=peak-r(3,14)
            controls=[(0,start),(8,start),(left-3,low),(right,low),(right+5,low+r(2,4)),
                      (c-9,peak-r(5,11)),(c-5,peak),(c+6,peak),
                      (W-14,end+r(0,7)),(W-8,end),(W-1,end)]
        else:
            controls=[(0,start),(9,start),(left-2,low),(right+3,low),
                      (c-12,peak-4),(c-6,peak),(c+7,peak),
                      (W-14,end+r(1,5)),(W-9,end),(W-1,end)]
        surface=line(controls,1.5,self.rng)
        np.minimum(surface,H-6,out=surface)
        surface[left:right+1]=low
        y=np.arange(H)[:,None]
        x=np.arange(W)
        body=y<=surface
        if high or r(0,2)!=0:
            for yy in range(low+1):
                d=low-yy
                body[yy,left+1+int(d*.13):right-int(d*.09)]=False
            self.bridges.append((left,right,low,'渡'))
        # One overhang grows from the descending cliff. Where it detaches, a
        # tapering vein of background connects it back to the rock face.
        if high:
            xc=left+r(4,8)
            top=start-r(1,4)
            w=r(9,16)
            for dx in range(-w,w+1):
                z=xc+dx
                f=1.-(dx/(w+1))**2
                depth=round((8+r(0,1))*f+3*max(0,-dx/w))
                lip=top-round((1-f)*2)
                body[lip-depth:lip+1,z]=True
            if r(0,1):
                k=left+r(0,3)
                for yy in range(low-2,top-7):
                    pivot=k+round(1.9*np.sin(.3*yy))
                    b[yy,pivot-1:pivot+2]=BACK
            # A perch related to the overhang rather than a row of towers.
            self.hold=(xc,top)
        if not city and not high:
            # An embankment over a large irregular opening with a sunk route.
            for z in range(c-17,c+16):
                t=(z-c)/17
                floor=3+round(2.1*(1+np.cos(t*4)))
                ceiling=max(floor+3,min(surface[z]-3,round(peak-5-10*t*t)))
                body[floor+1:ceiling+1,z]=False
                b[floor+1:ceiling+1,z]=BACK
            self.hold=(c-1,peak)
        veins=self.noise((1.8,2.6))
        grain=self.noise((.52,.85))
        depth=distance_transform_edt(np.pad(body,5,mode='edge'))[5:-5,5:-5]
        a[body]=EARTH
        a[body&(depth>1.1)&(depth+veins*.9+grain*.64>2.5)]=ROCK
        a[body&(depth==1)&(veins>.88)]=SOIL
        for l,h,y0,unused in self.bridges:
            a[y0,l+1:h]=BRIDGE
            a[y0-1,l+1:l+3]=BRIDGE
            a[y0-1,h-2:h]=BRIDGE
            a[y0,l]=BUNKER
            a[y0,h]=BUNKER
        # A short weathered band at the edge of the starting terrace.
        gallery_cut=r(2,5)
        a[start,5:5+gallery_cut]=np.where(a[start,5:5+gallery_cut]==EARTH,SOIL,a[start,5:5+gallery_cut])
        if city:
            base=max(7,peak-17)
            upper=self.crosscut(c-7,base,r(4,5),1)
            # Project a small cantilever above the scarp. No matching building
            # opposite: the second group advances from the low plain instead.
            shelf=right+3
            self.beacon(shelf,int(surface[shelf]),r(1,2),-1,9)
            self.beacon(c+4,peak,r(1,2),1,11)
            if r(0,1):
                self.beacon(left-6,int(surface[left-6]),1,1,6)
        elif high:
            self.beacon(xc,top,r(1,2),-1,12)
            self.beacon(c+3,peak,r(2,3),-1,10)
            upper=self.crosscut(max(13,left-10),low+1,r(2,3),1)
        else:
            self.beacon(c-3,peak,r(1,3),-1,10)
            self.beacon(c+5,peak,1,1,7)
            self.beacon(left-4,int(surface[left-4]),r(1,2),1,8)
            upper=self.crosscut(c+9,6,r(2,3),-1)
        mouth,hatch=self.gallery_exit(upper,surface,high)
        self.outposts(surface)
        # An open slope or a crossing is the second reading, without tunneling
        # from one border to the other.
        road=[(z,int(surface[z])+1) for z in range(4,W-4)]
        if high:
            road=road[:left-7]+[(xc-w+1,top+1),(xc,top+1),(xc+w-2,top),
                                (right+1,low+1)]+road[right-3:]
        q=upper[-1][0]
        floor=upper[0][1]
        if high:
            branch=([(z,int(surface[z])+1) for z in range(4,q+1)]+[(q,hatch)]
                    +upper[::-1]+[(mouth,floor)]+[(z,int(surface[z])+1) for z in range(mouth,W-4)])
        else:
            branch=([(z,int(surface[z])+1) for z in range(4,mouth+1)]+[(mouth,floor)]
                    +upper+[(q,hatch)]+[(z,int(surface[z])+1) for z in range(q,W-4)])
        return self.finish(road,branch)

    def build(self):
        W,H=size()
        style=self.rng.randrange(9)
        if style<5:
            return self.frontier(['孤崖渡口','半山营地','山腹车站','孤崖渡口','半山营地'][style])
        self.plot()
        self.rock()
        L,R=self.left,self.right
        lpts=self.shaft(L,self.depths[0],1)
        rpts=self.shaft(R,self.depths[1],-1)
        c,y=self.hold
        side=-1 if c>W//2 else 1
        self.beacon(c,y,self.r(2,4),side,self.r(9,13))
        # A smaller echo across the basin, offset horizontally from its hatch.
        far=L if c>W//2 else R
        sign=1 if far==L else -1
        if self.exposed and far==L:
            self.beacon(far-1,self.ends[0],self.r(1,2),sign,self.r(6,9))
        else:
            self.beacon(far-sign,int(self.upper[far]),self.r(1,2),sign,self.r(6,10))
        if self.r(0,2):
            near=R if far==L else L
            self.coping(near-3*sign,int(self.upper[near])+1)
        for p,q,y,which in self.bridges:
            if which=='下':
                self.coping(p-1,y+1)
            else:
                self.coping(p-1 if side==-1 else q+1,y+1)
        self.outposts(self.upper)
        # Intent only: walking, jumping, breaking a lip, and climbing are not simulated.
        def road(x0,x1,s):
            return [(x,int(s[x])+1) for x in range(x0,x1+1)]
        if self.exposed:
            main=road(4,lpts[0][0],self.upper)+lpts+[(L+5,self.ends[0]+1)]+road(L+5,W-5,self.upper)
            head=road(4,lpts[0][0],self.upper)
        else:
            main=road(4,W-5,self.upper)
            head=road(4,lpts[-1][0],self.upper)+lpts[::-1]
        under=(head+road(lpts[0][0],rpts[0][0],self.lower)+rpts+road(rpts[-1][0],W-5,self.upper))
        return self.finish(main,under)

    def finish(self,main,under):
        W,H=size()
        self.recede()
        paths=[dict(name='山脊线',points=compressed(main)),dict(name='岩下通道',points=compressed(under))]
        flip=self.sign<0
        grid=np.stack((self.a,self.b))
        if flip:
            grid=grid[:,:,::-1].copy()
            for path in paths:
                path['points']=[[W-1-x,y] for x,y in path['points'][::-1]]
        for path in paths:
            for x,y in [path['points'][0],path['points'][-1]]:
                assert grid[0,y,x] in (AIR,LADDER) and grid[0,y+1,x] in (AIR,LADDER)
                assert grid[0,y-1,x] not in (AIR,LADDER)
        return grid,dict(start=paths[0]['points'][0],goal=paths[0]['points'][-1],
                         routes=paths,composition=self.kind,seed=self.seed,theme='Forest')


def generate(seed:int,theme:str='Forest'):
    """Return (uint8[2,height,width], JSON-compatible plan), bottom row first.

    Uses Forest materials; Jungle and BurningJungle share this terrain vocabulary.
    """
    return Landscape(seed).build()
