"""Weave directed excursions into a single cross section. All dimensions in tile coordinates.
A waypoint is the first free tile above a floor. No construction functions for individual rooms."""
import random,json
from pathlib import Path
import numpy as np
from scipy.ndimage import distance_transform_cdt,gaussian_filter1d,label
DATA=json.loads(Path(__file__).with_name('dimensions.json').read_text('utf8'))
def draw(r,distribution,predicate=lambda k:True):
    seq=[(int(n),m) for n,m in distribution.items() if predicate(int(n))]
    return r.choices([t[0] for t in seq],[t[1] for t in seq])[0]
def clamp(a,l,h):return min(max(a,l),h)
def runs(a):
    d=np.diff(np.pad(a.astype(int),1))
    return list(zip(np.where(d==1)[0],np.where(d==-1)[0]-1))
def interpolated(r,w,p,amp):
    return np.interp(np.arange(w),np.arange(0,w+p,p),[r.uniform(-amp,amp) for _ in range(len(np.arange(0,w+p,p)))])
def dist(a):return distance_transform_cdt(np.pad(a,1,constant_values=1),metric='taxicab')[1:-1,1:-1]
def smooth(a,scale):
    return gaussian_filter1d(a.astype(float),scale,mode='nearest')
def simplify(pts):
    result=[]
    for p in pts:
        if not result or p!=result[-1]:result.append(p)
    return result
from brogen.canvas import size

def layout(seed,variation=0):
    W,H=size()
    r=random.Random(int(seed)^0xAA8817)
    h=draw(r,DATA['rises'],lambda a:3<=a<=5)
    levels=[r.randint(3,5)]
    while levels[-1]<=H-12:levels.append(levels[-1]+(h if r.random()<.68 else draw(r,DATA['rises'],lambda t:t in (4,5,6))))
    n=max(5,round(r.choice([5,6,7,8,9])*W/100))
    coords=sorted(r.sample(range(0,W-16-(n-1)*6),n-1))
    xs=[5]+[int(x+12+6*i) for i,x in enumerate(coords)]+[W-6]
    xs[-2]=min(W-14,xs[-2])
    # Sample a long rise/fall, and a smaller echo. Deterministic interpolation does not prescribe a building.
    z0=r.choice([1,1,1,2,2,3,4]);z1=r.choice([1,1,2,2,3,4,5])
    peak=r.randrange(1,n-1);amp=r.choice([-3,-2,0,1,2,3,4])
    heights=np.interp(np.arange(n),[0,peak,n-1],[z0,clamp(z0+amp,0,7),z1])
    zs=[clamp(round(a+r.choice([-1,0,0,0,1])),0,len(levels)-3) for a in heights]
    for i in range(1,n):zs[i]=clamp(zs[i],zs[i-1]-2,zs[i-1]+2)
    if max(zs)==min(zs):zs[peak]+=1
    def route(a,b,profile,sign,back,z):
        r=random.Random(seed*83+a)
        pts=[(xs[a],levels[z])]
        shifts=[]
        for i,t in enumerate(profile):
            x=xs[i+a]
            if i or a>0:x+=sign*r.randint(-2,2)
            if i==0 and a==0:x=(xs[0]+xs[1])//2
            if i==len(profile)-1 and b==n:x=xs[-2]+3
            jump=1 if t>z else -1
            # Place multi-storey turns, sometimes stepping back across a floor.
            dx=draw(r,DATA['turns'],lambda m:m<=4)*(r.choice([-1,1]) if back else 1)
            for j in range(abs(t-z)):
                tx=clamp(x+j*dx,10,W-11)
                pts.extend([(tx,levels[z]),(tx,levels[z+jump])])
                z+=jump
                if back and j%2:dx=-dx
            pts.append((xs[a+i+1],levels[t]))
        return simplify(pts)
    main=[(xs[0],levels[zs[0]])]
    for i in range(n):
        y=zs[i];main.append((xs[i+1],levels[y]))
        if i==n-1:continue
        d=1 if zs[i+1]>y else -1
        for j in range(abs(zs[i+1]-y)):
            x=xs[i+1]+j*draw(r,DATA['turns'],lambda a:a<4)*r.choice([-1,1])
            main.extend([(x,levels[y]),(x,levels[y+d])]);y+=d
    main=simplify(main)
    # Directed graph. Additional edges join a future occurrence, even when spatial x decreases.
    def ix(k):
        return main.index((xs[k],levels[zs[k]])) if k<n and (xs[k],levels[zs[k]]) in main else next(j for j,p in enumerate(main) if p==(xs[k],levels[zs[k-1]]))
    fork=[]
    for a,b in ([(1,n-1)] if r.random()<.3 else [(0,peak+1),(peak,n-1)]):
        if b-a<2:b=min(n,a+2)
        if b-a<2:continue
        direction=-1 if min(zs[a:b])>=2 and r.random()<.67 else 1
        peakgap=r.choice([2,3,3,4])
        if variation and not fork:direction=-direction if min(zs[a:b])>=2 else 1;peakgap=1 if peakgap>2 else 4
        floor=0 if direction<0 else min(len(levels)-1,max(zs[a:b])+peakgap)
        prof=[]
        for j in range(a,b):
            env=min(zs[max(a,j-1):min(j+2,b)]) if direction<0 else max(zs[max(a,j-1):min(j+2,b)])
            target=clamp(env+direction*(1+int((peakgap-1)*np.sin((j-a+.5)/(b-a)*np.pi))),0,len(levels)-1)
            prof.append(target)
        if a==0 and b-a>2:prof[0]=zs[0]
        dest=zs[b] if b<n and (xs[b],levels[zs[b]]) in main else zs[b-1]
        prof[-1]=dest
        if prof==zs[a:b]:continue
        start=ix(a);end=ix(b)
        p=route(a,b,prof,direction,True,levels.index(main[start][1]))
        if start>=end:continue
        fork.append((start,end,p,direction))
    if not fork:
        x=xs[2];y=levels[zs[1]];e=xs[3];f=levels[zs[2]];z=levels[max(zs[1:3])+2]
        fork=[(main.index((x,y)),main.index((e,f)),[(x,y),(x,z),(e,z),(e,f)],1)]
    routes=[dict(name='主线',points=main)]
    for j,(a,b,p,d) in enumerate(fork):
        routes.append(dict(name=('高线' if d>0 else '下穿')+' '+str(j+1),points=simplify(main[:a+1]+p+main[b:])))
    # When routes need practically the same transfer, share its shaft.
    # Main line has precedence. Reconnect any displaced foot with its floor.
    shafts={}
    for path in routes:
        points=path['points'];merged=[points[0]]
        for (x,y),(u,v) in zip(points,points[1:]):
            if x==u and y!=v:
                row=shafts.setdefault(tuple(sorted((y,v))),[])
                col=next((k for k in row if abs(x-k)<=2),x)
                if col not in row:row.append(col)
                merged.extend([(col,y),(col,v),(u,v)])
            else:merged.append((u,v))
        path['points']=simplify(merged)
    return dict(start=main[0],goal=main[-1],routes=routes,levels=levels,junctions=[(a,b) for a,b,_,_ in fork])
def generate(seed,theme='Forest',variation=0):
    W,H=size()
    r=random.Random(int(seed)^0xD161)
    plan=layout(seed,variation)
    lanes=[];risers=[];levels=plan['levels'];main=plan['routes'][0]['points']
    for j,path in enumerate(plan['routes']):
        for (x,y),(u,v) in zip(path['points'],path['points'][1:]):
            if x!=u and y!=v:raise ValueError((x,y,u,v))
            if y==v:lanes.append((min(x,u),max(x,u),y,j))
            else:risers.append((x,min(y,v),max(y,v)))
    risers=sorted(set(risers))
    rows=np.zeros((H,W),bool)
    links=np.zeros_like(rows);spines=np.zeros_like(rows)
    primary=np.zeros_like(rows)
    for a,b,y,j in lanes:
        rows[y-1,a:b+1]=True
        if not j:primary[y-1,a:b+1]=True
    for x,y,v in risers:
        rows[y-1,x-1:x+2]=True;rows[v-1,x-1:x+2]=True;links[y:v,x]=True
        spines[y-1:v+1,x-1:x+2]=True
    # Share a vocabulary of measured landings across a map; independent cut lengths at each end.
    choices=[v for v in DATA['assemblies'] if v[0] in (3,4,5,6) and 3<=v[1]+v[2]<=8 and v[1]*v[2]>0]
    key=r.choices(choices,[q[-1] for q in choices],k=3)
    for x,y,v in risers:
        _,l,u,_,_,_=key[(y//4)%3]
        rows[v-1,x-l:x+u+1]=True
        if r.random()<.6:rows[y-1,x-u:x+l+1]=True
    for y in levels:
        for l,u in runs(rows[y-1]):
            rows[y-1,max(0,l-r.randint(0,2)):min(W,u+r.randint(1,3))]=True
    x0,y0=plan['start'];x1,y1=plan['goal']
    rows[y0-1,:x0+1]=True;rows[y1-1,x1:]=True
    # The ridge is the continuously deformed envelope of the graph, not a prescribed skyline.
    yy,xx=np.indices(rows.shape)
    lower=np.where(rows,yy,61).min(0);upper=(rows*yy).max(0)
    center=(primary*yy).max(0);center[:x0]=y0-1;center[x1:]=y1-1
    bias=r.uniform(-.25,1.5)+interpolated(r,W,r.randint(14,30),1.15)
    ridge=lower*(1-np.clip(bias,0,1))+upper*np.clip(bias,0,1)
    ridge+=np.minimum(bias,0)*6
    zones=interpolated(r,W,8,1.6)
    terrace=smooth(ridge,r.choice([1,1.5,2.8,4]))+zones
    terrace=np.where(np.abs(terrace-center)<3,center,terrace)
    terrace[:9]=y0-1;terrace[-9:]=y1-1
    # Allow a sweep to cut out the whole foundation. Where no mass remains, surfaces may hang from the other bank.
    faults=[]
    for j in range(r.choice([0,1,1,2,2,3])):
        x=r.randint(16,W-16)
        if any(abs(x-m)<16 for m,w in faults):continue
        w=draw(r,DATA['spans'],lambda k:5<=k<=18)
        faults.append((x,w))
    mass=yy<=np.round(terrace)
    for x,w in faults:
        depth=np.maximum(terrace-yy,0)
        edge=w/2+.24*depth+interpolated(r,H,4,1.2)[:,None]
        mass[np.abs(xx-x)<edge]=False
    # Access and clearance are cut from a single shared volume. Headroom may extend up to the next floor.
    clear=np.zeros_like(rows);lining=np.zeros_like(rows)
    for y in levels:
        for a,b in runs(rows[y-1]):
            if not rows[y-1,a:b+1].any():continue
            peak=r.randint(3,7)
            for x in range(a,b+1):
                head=min(9,int(3+(peak-3)*np.sin(np.pi*(x-a+.5)/(b-a+1))+.5))
                clear[y:y+head,x]=True
                if mass[y,x]:lining[y:y+head,x]=True
    for x,y,v in risers:
        clear[y:v+2,x-1:x+2]=True
    earth=mass&~clear
    floor=rows.copy()
    # Load-bearing spans and openings. A break in a horizontal run can become a jump, not an orphan.
    a=np.zeros((2,H,W),dtype=np.uint8);f,bg=a
    f[earth]=12;edge=dist(earth)
    f[earth&(edge<=2)]=13
    f[earth&(edge==1)&(smooth(interpolated(r,W,6,1),1)[None]>.34)]=35
    bg[lining&mass]=20;bg[spines]=20
    for y in levels:
        for l,u in runs(rows[y-1]):
            # Determine the point of contact of this shared ledge with the earth or lower floor.
            z=y-1
            contact=earth[z-1].copy() if z>0 else np.ones(W,bool)
            below=np.where(rows[:z],yy[:z],-1).max(0) if z else np.zeros(W,int)-1
            attached=spines[z]
            f[z,l:u+1]=np.where(contact[l:u+1],13,2)
            for x in range(l,u+1):
                if attached[x]:f[z,x]=2
                if not mass[z,x] and not contact[x]:f[z,x]=9
                if contact[x] and not attached[x] and zones[x]<-.7:f[z,x]=35
            for p,q in runs(~contact[l:u+1]&~attached[l:u+1]):
                p+=l;q+=l;gap=q-p+1
                if gap>=6 and (np.any(below[p:q+1]<0) or r.random()<.48):
                    u0,v0=p+r.randint(0,1),q-r.randint(0,1)
                    f[z,u0:v0+1]=1
                    if gap>=10 and r.random()<.48:
                        middle=(p+q)//2;f[z,middle:middle+r.choice([1,2])]=0
                elif gap>=3 and (p==l or q==u):f[z,p:q+1]=9
            # Generate a shared facade band with irregular insets; keep the primary outside view readable.
            supports=[]
            for x in range(l,u+1):
                if contact[x] or f[z,x] in (0,1):continue
                lo=max(int(below[x]),int(terrace[x]) if 0<=terrace[x]<z and earth[int(terrace[x]),x] else -1)
                if lo<0:continue
                if z-lo<=9:
                    bg[lo+1:z,x]=20
                    supports.append(x)
                elif x in (l,u) or attached[x]:
                    bg[lo+1:z,x]=20
            for x in [l,u]:
                base=below[x]
                if x not in supports or base<0 or z-base<4 or links[base:z+1,max(0,x-1):x+2].any():continue
                if r.random()<.62:
                    top=z-r.randint(1,2)
                    f[top:z,x]=2
                    if r.random()<.47:f[base+1,x]=2
            if z>=3 and u-l>5 and r.random()<.5:
                x=r.choice([l+1,u-1])
                if not links[z-2:z+2,x].any() and f[z,x] in (2,9) and f[z-1,x]==0:
                    bg[z-1:z+1,x]=20
    # Solid wall faces and paired lintels cut from the shared negative space.
    for mask,shift in [(np.roll(lining,1,1)|np.roll(lining,-1,1),0),(np.roll(lining,1,0),1)]:
        f[earth&mask&(f!=0)&~rows&(zones[None]<.85)]=2
    # Emphasize cross-floor communication with an echo of a local landing on the skyline.
    candidates=[]
    for x,y,v in risers:
        high=upper[x]+1
        if high==v and v<H-14 and min(x,W-1-x)>11 and all(abs(x-p[0])>8 for p in candidates):candidates.append((x,v))
    for x,y in candidates:
        if r.random()<.25:continue
        d=r.choice([-1,1]);dx=draw(r,DATA['turns'],lambda k:k<4)
        repeat=r.choice([1,1,2,2,3])
        for i in range(repeat):
            u=x+d*dx
            if not 8<=u<=W-9:break
            h,l,v,back,mat,_=r.choice(key);t=y+h-1
            if t>H-5 or f[y:t+1,u-l:u+v+1].any() or links[y:t+1,u-l:u+v+1].any():break
            if not f[y-1,u] and not links[y-1,u]:break
            f[t,u-l:u+v+1]=9
            bg[y:t,u-l:u+v+1]=20
            links[y:t+1,u]=True;bg[y:t+1,u]=20
            x=u;y=t+1
            if i==1 or r.random()<.3:d*=-1
    # A surface continues away from the building. Give each underground concourse a stone outline.
    for j in range(1,H-1):
        mask=mass[j]&clear[j]
        for l,u in runs(mask):
            for x in [l-1,u+1]:
                if 0<=x<W and earth[j,x]:f[j,x]=2
            if u-l>=4:
                for k0 in (j-1,j+1):
                    zone=slice(l,u+1)
                    f[k0,zone][earth[k0,zone]]=2
    f[links]=4
    # Share a rhythm of openings, parapets and short recessed decks above ground.
    r=random.Random(seed^0xE820)
    cadence=r.choice([5,6,7,9]);extent=r.choice([1,2,2,3])
    for y in range(2,H-3):
        for l,u in runs((f[y]==9)|(links[y]&~links[y+1])):
            if u-l<2:continue
            for x,d in [(l,1),(u,-1)]:
                if f[y,x]!=9 or not (3<x<W-4) or f[y+1,x] or links[y+1:y+3,x-1:x+2].any():continue
                if r.random()<.36 and f[y-1,x]==0:bg[y-2:y,x]=0
                if r.random()<.24: f[y+1,x]=9
                if u-l>=5 and r.random()<.33 and f[y,x+d]==9 and f[y-1,x+d]==0 and f[y+1,x+d]==0:f[y,x+d]=0
            for k0 in range(l+1,u-1,cadence):
                zone=slice(k0,min(k0+extent,u))
                if not np.any(f[y-3:y,zone]) and not np.any(mass[y-3:y,zone]) and r.random()<.67:
                    bg[y-3:y,zone]=0
    # Leave only facade that has contact with the floor or a wall. Shaft projections stop at the landing.
    for x,y,v in risers:
        for j in range(x-1,x+2):
            if f[v,j]==0 and bg[v+1,j]==0 and not mass[v,j]:bg[v,j]=0
    for j in range(1,H-1):
        for l,u in runs((f[j]==0)&(bg[j]>0)):
            if u==l and not (f[j-1,l] or f[j+1,l] or bg[j+1,l] and bg[j-1,l]):bg[j,l]=0
    # Drop hanging one-column back walls. Rest overhangs on thicker tapered abutments.
    for x in range(1,W-1):
        for y0,y1 in runs((bg[:,x]!=0)&(f[:,x]==0)):
            if y1-y0>=4 and not bg[y0:y1+1,x-1].any() and not bg[y0:y1+1,x+1].any():
                bg[y0:y1+1,x]=0
    for y in range(4,H-9):
        for l,u in runs((f[y]==9)|(f[y]==2)):
            if u-l<6 or mass[y,l:u+1].any():continue
            for x,sign in [(l,1),(u,-1)]:
                if not r.random()<.68:continue
                for depth in (1,2):
                    for dx in range(0,3-depth):
                        col=x+sign*dx
                        if not links[y-3:y+2,col].any() and not f[y-depth,col] and f[y-depth+1,col]:
                            f[y-depth,col]=9
    # Treat a long unsupported edge as a crossing. Keep it on its original
    # two banks and keep above-ground roofs distinct from cave ceilings.
    for y in range(7,H-6):
        void=(f[y]==9)&(~(f[y-4:y]!=0).any(0))&(~(bg[y-3:y]!=0).any(0))
        for l,u in runs(void):
            if u-l<4:continue
            f[y,l:u+1]=1
            for x in (l-1,u+1):
                if not (2<x<W-3 and f[y,x] in (2,9)):continue
                if not links[y-3:y+2,x-1:x+2].any() and not f[y-1,x]:
                    f[y-1,x]=9
    # A wall with no neighbouring shaft can become a stepped breakable
    # cliff. Keep the mouth of the next concourse open.
    for y in range(5,H-13):
        for l,u in runs((f[y]==2)|(f[y]==9)):
            if u-l<9:continue
            for x,d in [(l,1),(u,-1)]:
                if x<3 or x>W-4:continue
                if (np.any(f[y:y+4,x-d]) or np.any(f[y-4:y,x]) or
                    np.any(links[y-5:y+2,x-1:x+2])):continue
                if not f[y-5,x] and not bg[y-4:y,x].any():continue
                f[y-2:y,x]=2
                if not f[y-1,x+d]:f[y-1,x+d]=2
                if not f[y-4,x] and f[y-5,x]:f[y-4,x]=2
    # Heal any ungrounded singletons, never delete an island or join horizontal routes by fiat.
    cc,n=label((f!=0)|(bg!=0))
    small=np.bincount(cc.ravel())<4;small[0]=False
    a[:,small[cc]]=0
    for x,y in (plan['start'],plan['goal']):
        f[y:y+3,x-1:x+2]=0;f[y-1,x-1:x+2]=13
    if theme=='City':
        lut=np.arange(86,dtype=np.uint8);lut[[2,4,9,20,1]]=[54,60,9,62,61];a=lut[a]
    if theme=='Desert':
        lut=np.arange(86,dtype=np.uint8);lut[[2,4,9,20,1,13,12,35]]=[73,79,73,75,74,77,67,66];a=lut[a]
    return a,plan
