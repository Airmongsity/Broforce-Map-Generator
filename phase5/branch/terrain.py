"""支脉构图。先定高低不同的路带与聚集点，再从上到下求支撑轮廓。"""
import numpy as np
from scipy import ndimage as ndi


from brogen.canvas import size

def _plan(r, theme):
    W,height=size()
    mode = r(0, 3)
    n = max(6,round(r(6,7)*W/100))
    X = np.rint(np.linspace(5, W-6, n)).astype(int).tolist()
    for i in range(1,n-1):
        X[i] += r(-2,2)
    left, right, high = r(13,22), r(14,21), round(r(28,36)*height/60)
    c = r(2,n-3)
    if mode == 0:
        profiles = [[0, X[c], W-1], [left, high, right]]
    elif mode == 1:
        profiles = [[0, X[c], W-1], [high, r(14,17), high-r(1,7)]]
    elif mode == 2:
        profiles = [[0, X[c-1], X[c+1], W-1], [left-2, left+2, high, high-5]]
    else:
        profiles = [[0, X[c-1], X[c+1], W-1], [left, left-r(0,4), right+5, right]]
    H = [max(12,int(np.rint(y))+r(-3,3)) for y in np.interp(X,*profiles)]
    A = [max(X[i]+5,min(X[i+1]-5, (X[i]+X[i+1])//2+r(-2,2))) for i in range(n-1)]
    # A site's road rises at its boundary. One-cell rises need no ladder.
    grade = np.zeros(W,dtype=int)
    pts = [[4,H[0]]]
    ladders = []
    for i,(x,h) in enumerate(zip(X,H)):
        if i == n-1:
            grade[A[-1]+1:] = h
            break
        k = A[i]
        grade[0 if i==0 else A[i-1]+1:k+1] = h
        j = H[i+1]
        grade[k] = min(j,h)
        if j==h:
            continue
        if abs(j-h)>3:
            pts.extend([[k,h],[k,j]])
            ladders.append((k,min(h,j),max(h,j)))
        else:
            pts.extend([[k-(j<h),h],[k+(j>h),j]])
    pts.append([W-5,H[-1]])
    # Restore downhill cells overwritten by a following interval.
    for i,k in enumerate(A):
        grade[k]=min(H[i],H[i+1])
    routes = [dict(name='翻越石脊', points=pts)]
    # Branching trail through lower recesses. It can run beneath the summit
    # or between opposite walls of a valley.
    lo, hi = max(1,c-r(1,2)), min(n-2,c+r(1,2))
    if mode == 2:
        lo,hi = n-4,n-2
    trunk = r(lo,hi)
    low = [max(3,H[j]-r(8,14)) for j in range(lo,hi+1)]
    for i in range(1,len(low)):
        low[i]=min(low[i],low[i-1]+6)
    for i in range(len(low)-2,-1,-1):
        low[i]=min(low[i],low[i+1]+6)
    u,v = X[lo]-1, X[hi]+1
    xp = [u]+X[lo+1:hi]+[v]
    channel=np.rint(np.interp(np.arange(W),xp,low)).astype(int)
    # The lower branch stays at least five cells below every local landing.
    for k in range(u,v+1):
        channel[k] = min(channel[k],grade[k]-6)
    for j in (range(u+1,v+1),range(v-1,u-1,-1)):
        for k in j:
            channel[k]=min(channel[k],1+min(channel[k-1],channel[k+1]))
    sub=[[u,H[lo]]]
    for k in range(u,v+1):
        if k in (u,v) or channel[k-1] != channel[k] or channel[k+1] != channel[k]:
            sub.append([k,int(channel[k])])
    sub.append([v,H[hi]])
    routes.append(dict(name='潜入石隙',points=sub))
    for k in (u,v):
        ladders.append((k,int(channel[k]),int(grade[k])))
    # A short high traverse straddles one edge. Its endpoints determine
    # nonuniform floor heights and the direction of the two cantilevers.
    I = r(1,n-3)
    J = I+1
    tower = [0]*n
    sky = max(H[I],H[J])+r(5,8)
    for i in (I,J):
        tower[i]=int(np.clip(round((sky-H[i])/5),1,4))
    east,west = X[I]-2,X[J]+2
    routes.append(dict(name='穿上悬廊',points=[[east,H[I]],[east,sky],[west,sky],[west,H[J]]]))
    ladders.extend([(east,H[I],sky),(west,H[J],sky)])
    for i in range(1,n-1):
        if not tower[i] and r(0,3)>0:
            tower[i] = r(1, 3 if mode!=3 else 4)
    tower[r(I,J)] += r(0,2)
    plan = dict(theme=theme,title=['悬空石林','风蚀峡谷','云梯前哨','断层矿镇'][mode],
                routes=routes,start=pts[0],goal=pts[-1])
    return plan, mode,X,H,A,grade,channel,u,v,lo,hi,trunk,I,J,sky,tower,ladders


def _foundation(seed,mode,X,R,grade,channel,u,v,trunk,tower,crown):
    """Partition the road into banks before cutting the underground route.

    The relief at a landing can be a shallow overhang. Its depth is independent
    of the bedrock shared by the neighbouring buildings. Only spans between
    landings can interrupt that bedrock. Use a separate random stream so a
    change to a cliff cannot reshuffle the roofs or reverse the entire map.
    """
    height,W=crown.shape
    rng=np.random.default_rng([seed,0x6e0])
    # An exposed bridge is a good mouth. A narrow joint can still have an
    # arch beneath it. Wider openings compete for a larger stretch of cliff.
    shelf=grade.copy()
    shelf[u:v+1]=channel[u:v+1]
    offers=[]
    for i,((_,left),(right,_)) in enumerate(zip(R,R[1:])):
        gap=right-left-1
        x=(left+right)//2 if gap>=2 else (X[i]+X[i+1])//2
        shoulder=abs(grade[X[i]]-grade[X[i+1]])
        weight=max(1,gap)*np.sqrt(shelf[x])/(1+shoulder*.22)
        offers.append((rng.exponential()/weight,x,i))
    cuts=[]
    for _,x,i in sorted(offers):
        spacing=rng.uniform(1.45,2.7)*W/len(X)
        if any(abs(x-c)<spacing for c,_ in cuts):continue
        cuts.append((x,i))
    cuts.sort()

    # Follow the upper rock envelope (not the lowest tip of a spur).
    # Gaps above a low shoulder remain open below the road. Across a bare
    # crossing interpolate from the available lips, never from the deck.
    columns=np.flatnonzero(crown.any(0))
    top=height-1-crown[::-1].argmax(0)
    roof=np.interp(np.arange(W),columns,top[columns])
    bed=np.arange(height)[:,None] < np.minimum(roof,shelf-1)
    vents=np.zeros_like(bed)
    for k,(x,i) in enumerate(cuts):
        left,right=R[i][1],R[i+1][0]
        left,right=min(left,x-1),max(right,x+1)
        depth=int(min(grade[left:right+1]))-1
        fall=depth-1-np.arange(depth)
        banks=[]
        for sign,edge,j in [(-1,left,i),(1,right,i+1)]:
            other=k+sign
            boundary=cuts[other][0] if 0<=other<len(cuts) else (0 if sign<0 else W-1)
            room=abs(x-boundary)
            # Heavy landings have broader roots. An adjacent tower can
            # share that bank, so the face may recede past its own footprint.
            load=min(4,tower[j]+2*(j==trunk))
            scale=(1.,.85,.90,.55)[mode]
            reach=min(room*.40,depth*rng.uniform(.45,1.1)*scale/(1+load*.18))
            radius=abs(edge-x)
            reach=max(radius+1,reach)
            spacing=int(rng.integers(4,9))
            knots=np.arange(0,depth+spacing,spacing)
            rough=np.interp(fall,knots,rng.uniform(-1,1,len(knots)))
            # Shoulders retreat below the lip. The foot spreads out again
            # under a deep face instead of balancing it on a narrow point.
            t=np.minimum(1,fall/min(depth*.72,max(4,reach*1.5)))
            slope=np.minimum(1,(depth-fall)/min(depth*.45,reach))
            toe=rng.uniform(.15,.85)*min(1,depth/(2*reach))
            profile=radius+(reach-radius)*(t**rng.uniform(.45,1.25))*(1-toe*(1-slope))
            profile+=rough*min(reach*.25,3)*t
            width=np.clip(np.rint(profile),radius,max(radius,int(room*.43)))
            banks.append(x+sign*width.astype(int))
        for y,(l,r) in enumerate(zip(*banks)):
            vents[y,l+1:r]=True
    # A gorge has to open at the foot. If a deep spur splits its proposed
    # outline, only excavate the part connected to the open end. This mask
    # never sees tunnels, ladders or any other playable space.
    labels,count=ndi.label(vents & ~crown)
    open_end=np.zeros(count+1,dtype=bool)
    open_end[labels[0]]=True
    open_end[0]=False
    return bed & ~open_end[labels]


def generate(seed:int,theme:str='Forest'):
    W,height=size()
    rng=np.random.default_rng(int(seed))
    def r(a,b):
        return int(rng.integers(a,b+1))
    (plan,mode,X,H,A,grade,channel,u,v,lo,hi,trunk,I,J,sky,tower,ladders)=_plan(r,theme)
    g=np.zeros((2,height,W),np.uint8)
    f,b=g
    wall,lining,deck,steel,beam = {
        'Forest': (2,47,7,9,6), 'Jungle': (9,15,1,2,6), 'City': (2,19,1,30,9)
    }.get(theme,(2,47,7,9,6))
    n=len(H)
    # Radii are derived from the available distance to both neighbours.
    R=[(max(0,x-r(4,7)), min(W-1,x+r(4,7))) for x in X]
    R[0]=(0,r(10,14))
    R[-1]=(r(W-14,W-10),W-1)
    crown=np.zeros_like(f,dtype=bool)
    def stroke(x0,y0,x1,y1,rad):
        # Broad weld at each end. Keep a throat at least three cells thick.
        for s in np.linspace(0,1,max(abs(x1-x0),abs(y1-y0))+1):
            x=round(x0+s*(x1-x0))
            y=round(y0+s*(y1-y0))
            shoulder=round(2*(1-s)**2)
            crown[max(0,y-rad-shoulder):y+2,max(0,x-rad):x+2]=True
    # First define the rock silhouette immediately below each landing.
    for i,(x,h) in enumerate(zip(X,H)):
        a,z=R[i]
        bank = i in (0,n-1)
        rooted = bank or i==trunk or mode==3 or mode==2 and i>=hi or mode==1 and i in (1,n-2)
        depth = h if rooted else r(5,9)
        pinch = r(2,5)
        drift = r(-4,4) if not bank else (1 if i==0 else -1)*(5 if mode==3 else -5)
        dl=dr=0
        for d in range(1,depth+1):
            fall = d/depth
            taper = min(1,fall*2)
            if rooted and not bank:
                taper = min(taper,0.38+1.5*(1-fall))
                taper *= .66
            if mode==3 or bank:
                taper *= .22
            sx = round(drift*fall)
            j = round(sx+taper*pinch)
            k = round(sx-taper*(pinch+1))
            if d%4==0:
                dl,dr=r(-1,1),r(-1,1)
            radius = 3 if i==trunk else (2 if rooted else 1)
            ll = 0 if i==0 else min(x+sx-radius, a+j+dl)
            rr = W-1 if i==n-1 else max(x+sx+radius, z+k+dr)
            if d<=2:
                ll,rr=a,z
            y=h-d
            crown[y,max(0,ll):rr+1]=True
        if not rooted:
            near=i+1 if i<trunk else i-1
            y0=h-depth+1
            y1=max(1,H[near]-r(4,8))
            mid=(x+X[near])//2
            dip=max(1,min(y0,y1)-r(0,4))
            stroke(x+drift,y0,mid,dip,r(1,2))
            stroke(X[near],y1,mid,dip,1)
    # Bedrock and overhangs form a single rock volume. Solve material
    # layers together, before the road, underground path or towers exist.
    bed=_foundation(seed,mode,X,R,grade,channel,u,v,trunk,tower,crown)
    volume=crown|bed
    rim=ndi.distance_transform_cdt(volume,metric="taxicab")
    f[volume]=np.where(rim[volume]>2,12,13)
    # Taper natural arches below bridge landings. Retain deep drops at
    # fractured edges instead of filling all negative space with dirt.
    for i,k in enumerate(A):
        for x in range(X[i]-1,X[i+1]+2):
            y=int(grade[x])
            if x>R[i][1]-1 and x<R[i+1][0]+1:
                f[y-1,x]=deck
            elif not f[y-1,x]:
                f[y-1,x]=13
        if H[i]!=H[i+1]:
            s=1 if H[i+1]>H[i] else -1
            for d in range(1,abs(H[i+1]-H[i])+1):
                y=max(H[i+1],H[i])-d
                w=2+min(4,d//2)
                xs=sorted([k+s,k+s*w])
                f[y,xs[0]:xs[1]+1]=13 if d<=3 else 12
            if abs(H[i]-H[i+1])>4:
                y=max(H[i],H[i+1])
                xs=sorted([k+s,k+s*3])
                f[y-1,xs[0]:xs[1]+1]=steel
    # The lower sweep has its own chords. Each grade change has stone
    # underneath. Only a short, flat air crossing warrants a suspended deck.
    chord=np.zeros(W,bool)
    if mode!=3:
        for x in range(u+4,v-5):
            run=channel[x-1:x+6]
            if run[0]==run[-1] and np.all(run==run[0]) and not f[run[0]-1,x:x+5].any():
                chord[x:x+5]=True
                break
    for x in range(u-1,v+2):
        if chord[x]:
            continue
        y=int(channel[x])
        near=min(abs(x-X[j]) for j in range(lo,hi+1))
        depth=max(3,6-near//2)
        if y-depth<=2:
            depth=y
        f[y-depth:y,x]=12
        f[y-1,x]=13 if mode!=3 else 9
        if x in (u-1,u,v,v+1) or near<=2:
            f[y+4:grade[x]-1,x]=12
            b[y:grade[x]-1,x]=20
    # Follow the lower path as a carve through rock or as a catwalk in air.
    for x in range(u-1,v+2):
        y=int(channel[x])
        z=min(y+4,int(grade[x])-1)
        solid=f[y:z,x].copy()
        f[y:z,x]=0
        b[y:z,x]=np.where(solid!=0,20,b[y:z,x])
        if f[y-1,x]==0:
            f[y-1,x]=deck
    # All built forms are variable horizontal cross-sections grown from the
    # route anchors. Alter the overhang, side of the solid pier, apertures
    # and wall setback at each change in grade.
    for i in range(1,n-1):
        x,h=X[i],H[i]
        levels=tower[i]
        if levels==0:
            continue
        width=r(7,11)
        center=x
        y=h
        stage=int(np.clip(round((sky-h)/5),1,4)) if i in (I,J) else 0
        side=1 if r(0,1) else -1
        # Each site has a prevailing side for a solid service pier.
        backing=15 if i==trunk else lining
        finish=r(0,3)
        climb=x
        for j in range(levels):
            if j<stage:
                top=round(h+(sky-h)*(j+1)/stage)
            else:
                top=y+r(4,6)
            if top>height-4: break
            if j:
                center=int(np.clip(center+r(-2,2),x-3,x+3))
                width=int(np.clip(width+r(-3,2),5,10))
            a,z=center-width//2,center+(width-1)//2
            if j==0:
                a,z=max(a,A[i-1]+1),min(z,A[i]-1)
            # At a roof junction the deck projects towards the next site.
            lip=r(0,1)
            f[top-1,a-lip:z+2]=wall if j<levels-1 else steel
            if j==0:
                f[h-1,a:z+1]=wall
            # Alternate a recess, an open-sided bay and a narrow firing slit.
            # Do not punch the same window into every floor.
            b[y:top-1,a:z+1]=backing
            post=a if side<0 else z
            free=z if side<0 else a
            if finish==1 and j==0:
                b[y:top-1,min(free,free+side*2):max(free,free+side*2)+1]=0
            elif (j+finish)%4==2 and z-a>=6:
                pane=(a+z)//2
                b[y+2,pane-1:pane+2]=0
            else:
                b[y:top-1,free]=15
            f[y if j else y+3:top-1,post]=wall
            if j:
                f[y:y+2,post-side]=wall
                f[y,free]=beam if finish==2 else steel
                if i not in (I,J) and j%2==1:
                    climb=int(np.clip(climb,a+1,z-1))
                    f[y-1:top,climb]=4
            else:
                b[y:top-1,post]=15
                if i not in (I,J) and levels>1:
                    climb=x
                    f[y:top+1,climb]=4
            if width>=7:
                f[top-2:top-1,post-side]=steel
            if j+1==levels:
                if finish==0:
                    f[top,post]=wall
                    f[top,post-side]=wall
                    f[top+1,post]=steel
                elif finish==1:
                    xs=sorted([free,free+3*side])
                    f[top,xs[0]:xs[1]+1]=wall
                    f[top+1,free+side]=beam
                elif finish==2:
                    f[top,free]=beam
                    f[top,free+side]=beam
            y=top
            if r(0,3)!=0:
                side=-side
    # High walk is broken into a bridged middle with contrasting end caps.
    for x in range(X[I]-2,X[J]+3):
        if f[sky-1,x]==0: f[sky-1,x]=deck
    # Project short support shoes from the closest abutments.
    for x,s in [(X[I],1),(X[J],-1)]:
        cut=sorted([x+s*2,x+s*5])
        if sky-int(grade[x])>=6:
            f[sky-2,cut[0]:cut[1]+1]=wall
    # Open paths and reinforce changes of direction after all sweeps.
    for x in range(W):
        h=int(grade[x])
        c=f[h:h+3,x]
        c[c!=4]=0
        if f[h-1,x]==0:
            f[h-1,x]=13 if x<=X[0] or x>=X[-1] else deck
    for x in range(X[I]-2,X[J]+3):
        f[sky:sky+3,x]=0
    for x,y,z in ladders:
        if x==u or x==v:
            for d in (-1,1):
                col=f[y+3:z-1,x+d]
                col[(col!=0)&(col!=4)] = steel
            b[y:z,x-1:x+2]=20
        elif z-y>=5:
            b[y:z,x]=15
        f[y:z+1,x]=4
        f[z+1:z+3,x]=0
    # Sealed seams are deliberate breach choices. Nearby branches bypass them.
    seams = []
    if mode in (1,2,3):
        edge = r(lo,hi-1)
        pivot = A[edge]
        sign = 1 if grade[pivot+1]>grade[pivot-1] else -1
        x = pivot + sign*2
        if abs(x-X[I])>2 and abs(x-X[J])>2 and all(xx not in (x,x-1) for xx,_,_ in ladders):
            for j in range(x-1,x+1):
                y=int(grade[j])
                f[y:y+3,j]=13 if mode==1 else 6
                seams.append([j,y])
    if mode==3:
        for x in range(X[trunk]+2,X[trunk]+4):
            if u+2<x<v-2 and x not in (a for a,_,_ in ladders):
                y=int(channel[x])
                f[y:y+4,x]=13
                seams.append([x,y])
    plan['breach']=seams
    # Remove tiny isolated remnants cut loose by intersecting sweeps.
    labels,count=ndi.label(g.any(0))
    tiny=np.bincount(labels.ravel())<6
    tiny[0]=False
    g[:,tiny[labels]]=0
    if r(0,1):
        g=g[:,:,::-1].copy()
        for route in plan['routes']:
            route['points']=[[W-1-x,y] for x,y in route['points'][::-1]]
        plan['start']=plan['routes'][0]['points'][0]
        plan['goal']=plan['routes'][0]['points'][-1]
        plan['breach']=[[W-1-x,y] for x,y in seams]
    return g,plan
