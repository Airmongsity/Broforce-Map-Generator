"""Final terrain pass, before spawning any objects. Coordinates are x right, y up."""
import copy
import numpy as np
from pathfinder import _board,_search,replay,find_paths
EARTH=(12,13,35)

def seams(a):
    """Only extend a backed wall at transparent floors. Leave open sky spans alone."""
    f,b=a
    patches={}
    def apply(key,mask,value):
        y,x=np.where(mask)
        patches.setdefault(key,[]).extend([[int(i),int(j)] for i,j in zip(x,y)])
        b[y,x]=value
    def up(m):return np.roll(m,-1,0)
    def down(m):return np.roll(m,1,0)
    def left(m):return np.roll(m,1,1)
    def right(m):return np.roll(m,-1,1)
    interior=np.zeros_like(f,bool);interior[1:-1,1:-1]=1
    air=(f==0)&(b==0)
    # Recessed cut-outs can leave a single horizontal spur at the bottom.
    thin=interior&(f==0)&(b==20)&up(air)&down(air)
    apply('spur',thin&((left(air)&right(b==20))|(right(air)&left(b==20))),0)
    # Upper rooms can project past their floor. Pull an unsupported wing back
    # to its shaft when it is open to the sky on the outer side.
    empty=(f==0)&(b==0)
    wall=(f==0)&(b==20)
    wings=np.zeros_like(wall)
    for y,x in zip(*np.where(interior&wall&down(empty))):
        for d in (-1,1):
            if not empty[y,x-d]:continue
            h=0
            while y+h<len(f) and wall[y+h,x] and h<7:h+=1
            if h not in range(3,7) or y+h>=len(f) or f[y+h,x] not in (9,2):continue
            if not empty[y:y+h,x-d].all():continue
            cols=[]
            for col in range(x,x+5*d,d):
                if not 0<col<f.shape[1]-1:break
                if f[y,col]==4 and b[y,col]==20 and f[y-1,col] in (2,4,9):
                    if len(cols)>=2:wings[y:y+h,cols]=True
                    break
                if not (empty[y-1,col] and wall[y:y+h,col].all() and f[y+h,col] in (9,2)):break
                cols.append(col)
    apply('wing',wings,0)
    bridge=np.isin(f,[1,7])
    def joints():
        m=bridge&(b==0)&up(b==20)
        m[-1]=0
        while m.any():
            apply('bridge',m,20)
            m=bridge&(b==0)&up(b==20);m[-1]=0
        apply('ladder',interior&(f==4)&(b==0)&up(b==20)&down(b==20),20)
    joints()
    # A one-cell daylight pinhole enclosed on all sides between masonry and soil.
    # Never extend a wall into a free-standing outdoor ladder or a larger opening.
    air=(f==0)&(b==0)
    solid=~np.isin(f,[0,1,4,7])
    edge=solid|(b==20)
    joint=interior&air&left(edge)&right(edge)&up(edge)&down(edge)
    touch=left(b==20)|right(b==20)|up(b==20)|down(b==20)
    apply('pinhole',joint&touch&(up(solid)|down(solid)),20)
    joints()
    return patches

def stairs(f,under=False):
    """Maximal exposed one-by-one runs, normalized from the low end to the high end."""
    outside=np.roll(f,1 if under else -1,0)
    m=np.isin(f,EARTH)&((outside==0) if under else np.isin(outside,(0,4)))
    m[[0,-1]]=False
    for d in (1,-1):
        cont=m&np.roll(np.roll(m,-1,0),-d,1)
        cont[:, -1 if d==1 else 0]=False
        first=cont&~np.roll(np.roll(cont,1,0),d,1)
        for y,x in zip(*np.where(first)):
            u,v=int(x),int(y);line=[(u,v)]
            while cont[v,u]:
                u+=d;v+=1;line.append((u,v))
            if len(line)>=4:yield line

def bottom(f,x,y):
    while y>0 and f[y-1,x] in EARTH:y-=1
    return y

def local(a,start,goal):
    """A short no-damage crossing between the actual banks, not a global detour."""
    x0=max(0,min(start[0],goal[0])-2);x1=max(start[0],goal[0])+3
    y0=max(0,min(start[1],goal[1])-4);y1=max(start[1],goal[1])+8
    relative=lambda p:(p[0]-x0,p[1]-y0)
    part=a[:,y0:y1,x0:x1]
    path=_search(_board(part),relative(start),relative(goal),'intact')
    if not path:return
    path['points']=[[x+x0,y+y0] for x,y in path['points']]
    if not replay(a,start,goal,path):return
    if len(path['points'])>28 or min(y for x,y in path['points'])<min(start[1],goal[1])-1:return
    return path

def proof(a,first,last):
    there=local(a,first,last)
    if there:
        back=local(a,last,first)
        if back:return [there,back]

def drop_link(a,line,lock):
    """Cut across a shallow suspended neck. Keep substantial landing shoulders."""
    f,b=a;n=len(line)
    if n<5:return
    step=line[1][0]-line[0][0]
    def shelf(i,direction):
        x,y=line[i];z=x+step*direction
        # At least one usable approach column behind the edge.
        if not 0<=z<f.shape[1] or lock[y,x] or b[y,x]:return 0
        if not any(f[k,z] in EARTH and not f[k+1:k+3,z].any() for k in range(y-1,y+2) if k>=1 and k+2<len(f)):return 0
        return y-bottom(f,x,y)+1
    sizes=[]
    for x,y in line:
        low=bottom(f,x,y)
        if low<3 or f[low-3:low,x].any() or b[low:y+1,x].any() or lock[low:y+1,x].any():
            sizes.append(None)
        else:sizes.append(y-low+1)
    options=[]
    for width in (3,2):
        for s in range(1,n-width):
            end=s+width
            depth=sizes[s:end]
            if None in depth or max(depth)>5 or min(depth)>3:continue
            low,high=shelf(s-1,-1),shelf(end,1)
            if min(low,high)<2:continue
            # Prefer a centered gap with an approach on both sides.
            value=(abs((s+end)-n)*.78+sum(depth)/width*.28+
                   (1.4 if min(s,n-end)<2 else 0)-1.32*width-.24*min(10,low+high))
            options.append((value,s,end))
    for _,s,end in sorted(options):
        new=a.copy();t=new[0];edited={}
        for i in range(s,end):
            x,y=line[i]
            t[y-sizes[i]+1:y+1,x]=0
        # Cut back the higher member of each pair by one, for a flat lip.
        for i in [s-1,end+1]:
            if i==0 or i>=n:continue
            x,y=line[i];u,v=line[i-1]
            if not lock[y,x] and not b[y,x] and bottom(t,x,y)<=y-2:
                t[y,x]=0;t[y-1,x]=13;edited[x,y+1]=y
            elif i==s-1 and not t[v+1:v+5,u].any() and not b[v+1:v+5,u].any() and not lock[v+1:v+5,u].any():
                t[v+1,u]=13;edited[u,v+1]=v+2
        def anchor(i):
            x,y=line[i];return [x,edited.get((x,y+1),y+1)]
        l=anchor(s-1);r=anchor(end)
        if min(l[1],r[1])<3:continue
        # The player must have an open edge, not an intervening wall of earth.
        if any(t[min(l[1],r[1])-1:max(l[1],r[1])+1,x].any() for x,y in line[s:end]):continue
        routes=proof(new,l,r)
        if not routes:continue
        a[:]=new
        return dict(banks=[l,r],cut=[list(p) for p in line[s:end]],routes=routes),edited

def crossing(f,x,y):
    # Number of corner-only contacts involving this cell.
    count=0
    for c in (x-1,x):
        for r in (y-1,y):
            box=f[r:r+2,c:c+2]
            if box.shape!=(2,2):continue
            u,v,w,z=box.ravel()
            if ((u in EARTH and z in EARTH and v==w==0) or
                (v in EARTH and w in EARTH and u==z==0)):count+=1
    return count

def terrace(a,line,under,lock,rng,alternate):
    """Replace a diagonal with unequally spaced landings. Retain nearby rooms and headroom."""
    f,b=a
    n=len(line)
    # Partition the contour into short horizontal shelves. Upper runs prefer
    # two to four cells; adjust a singleton at the far end if one remains.
    bands=[];i=0
    while i<n:
        width=min(n-i,int(rng.choice([2,2,3,3,4])))
        if i+width==n-1 and width>2:width-=1
        if n==4:width=2
        bands.append(range(i,i+width));i+=width
    edit={}
    for ids in bands:
        mid=(ids.start+ids.stop-1)//2
        if ids.start==0:mid=0
        elif ids.stop==n:mid=n-1
        elif len(ids)%2==0:mid+=int(rng.integers(2))
        if alternate:mid=ids.start+ids.stop-1-mid
        for k in ids:
            x,y=line[k]
            if k==mid or f[y,x] not in EARTH:continue
            dy=max(-1,min(1,mid-k))
            v=y+dy
            if not (2<=x<f.shape[1]-2 and 1<=v<f.shape[0]-4 and 1<=v+dy<len(f)):continue
            if lock[y,x] or lock[v,x] or b[y,x] or b[v,x]:continue
            if f[y-1 if under else y+1,x]!=0:continue
            step=v if (under and dy==-1) or (not under and dy==1) else y
            old_y,old_v=f[y,x],f[v,x]
            corners=crossing(f,x,step)
            if (under and dy==-1) or (not under and dy==1):
                # Extend away from soil. Never steal the headroom over an adjacent route.
                if under and v<3:continue
                space=slice(v-3,v+1) if under else slice(v,v+4)
                if f[space,x].any() or b[space,x].any() or lock[space,x].any():continue
                f[v,x]=13
            else:
                if f[v,x] not in EARTH or f[v+dy,x] not in EARTH:continue
                f[y,x]=0;f[v,x]=13
            if crossing(f,x,step)>corners:
                f[y,x],f[v,x]=old_y,old_v
                continue
            if not under:edit[x,y+1]=v+1
    return edit

def seat(a,gap,changes):
    """Rework a tiny remnant above a ladder or just above another bank."""
    from scipy.ndimage import label
    f,b=a
    (x,y),(u,v)=gap['banks']
    cc,_=label(np.isin(f,EARTH))
    if not cc[y-1,x]:return
    rows,cols=np.where(cc==cc[y-1,x])
    if len(rows)>8 or b[rows,cols].any():return
    left,right,base=map(int,(min(cols),max(cols)+1,min(rows)))
    w=right-left
    if w<2 or w>4 or base<6 or max(rows)!=y-1 or y-base!=2 or w*2!=len(rows):return
    if x not in (left,right-1):return
    def try_bank(t,new_y,style,high=None):
        high=high or [u,v]
        routes=proof(t,[x,new_y],high)
        if not routes:return False
        a[:]=t
        gap.update(banks=[[x,new_y],high],routes=routes,landing=style)
        for i in range(left,right):
            for k in list(changes):
                if k[0]==i and changes[k]==y:changes[k]=new_y
            changes[i,y]=new_y
        return True
    empty=a.copy();empty[0,rows,cols]=0
    near=f[base-1,max(0,left-1):right+1]
    if (b[base-1,left:right]==20).all() and 4 in near:
        # The landing sits on a ladder shaft. Use a floor drawn from the
        # shaft's existing construction, not a cube of lawn on the roof.
        ref=f[max(0,base-7):base-1,max(0,left-1):right+1]
        floors=ref[np.isin(ref,(2,9))]
        if len(floors):
            empty[0,base,left:right]=floors[-1]
            try_bank(empty,base+1,'shaft')
        return
    # Prefer deleting the whole fragment and jumping directly from the
    # bank underneath. Only then test a lower lip with a reachable wall.
    d=1 if x>u else -1
    for depth in range(1,4):
        bottom_y=base-depth-1
        if not np.isin(f[bottom_y,left:right],EARTH).all():continue
        if a[:,bottom_y+1:base,left:right].any():return
        for rise in range(depth+1):
            for extension in range(0,3):
                t=empty.copy()
                new_y=bottom_y+1+rise
                t[0,bottom_y+1:new_y,left:right]=13
                if extension:
                    floor=bottom(f,u,v-1)
                    if floor-extension<3:continue
                    inner=bottom(f,u-d,v-1)
                    if f[v-1,u-d] not in EARTH or inner>floor+1:continue
                    if any(t[:,floor-extension-2:top,col].any() for col,top in [(u,floor),(u-d,inner)]):continue
                    for col,top in [(u,floor),(u-d,inner)]:t[0,floor-extension:top,col]=13
                # Retract an exposed one-step tooth if the next, broader
                # shelf still works. Do not cut into masonry or a backed room.
                if (abs(u-x)<4 and 4<=u<f.shape[1]-4 and v>6 and f[v,u-d] in EARTH
                        and f[v,u-2*d] in EARTH and not b[v-2:v,u].any()
                        and bottom(f,u,v-1)>=v-2):
                    trial=t.copy()
                    edge=bottom(t[0],u,v-1)
                    trial[0,edge:v,u]=0
                    inside=bottom(f,u-2*d,v)
                    if edge>=3 and inside<=edge+3 and not trial[:,edge-2:inside,u-2*d].any():
                        trial[0,edge:inside,u-2*d]=13
                        notch=u-3*d
                        if (trial[0,edge,notch-d] in EARTH and trial[0,edge+1,notch] in EARTH
                                and not trial[:,edge-2:edge+1,notch].any()):
                            trial[0,edge,notch]=13
                        if try_bank(trial,new_y,'lower',[u-d,v+1]):
                            gap['cut'].append([u,v-1])
                            return
                if try_bank(t,new_y,'lower'):return
        return

def adapt_plan(p,changes,jumps):
    # Keep the high-level route overlays in phase with the new terrain.
    for route in p['routes']:
        pts=[[x,changes.get((x,y),y)] for x,y in route['points']]
        for gap in jumps:
            for r in gap['routes']:
                line=r['points'];s,t=line[0],line[-1]
                for j,z in enumerate(pts):
                    if z!=s:continue
                    length=abs(t[0]-s[0])
                    if j+length<len(pts) and pts[j+length]==t:
                        pts[j:j+length+1]=line
                        break
        route['points']=pts

def redraw(a,plan,seed,gaps=True,shape=True):
    a=a.copy();p=copy.deepcopy(plan)
    f,b=a
    lock=np.zeros_like(f,bool)
    for x,y in [p['start'],p['goal']]:
        lock[max(0,y-2):y+4,max(0,x-2):x+3]=1
    rng=np.random.default_rng([seed&0xffffffff,0xb7e])
    jump=[];changes={}
    if shape:
        for line in sorted(stairs(f),key=len,reverse=True):
            if any(f[y,x] not in EARTH or f[y+1,x]!=0 for x,y in line):continue
            # Do not split one approach twice, even if a flat tile separated the ramps.
            overlap=any(min(max(abs(x-u),abs(y-v)) for x,y in line for u,v in gap['cut'])<5 for gap in jump)
            chosen=drop_link(a,line,lock) if gaps and not overlap else None
            if chosen:
                gap,edit=chosen;jump.append(gap);changes.update(edit)
                for r in gap['routes']:
                    for x,y in r['points']:lock[y-1:y+2,x]=1
                for x,y in gap['cut']:lock[max(0,y-6):y+2,x]=1
                for x,y in gap['banks']:
                    lock[y-1:y+2,max(0,x-1):x+2]=1
        for alternate in (False,True):
            for under in (False,True):
                for line in list(stairs(f,under)):
                    changes.update(terrace(a,line,under,lock,rng,alternate))
        # After a cut, an isolated strip may end in a one-cell tooth or
        # touch another mass only at a corner. Pare that end back to its
        # own shelf. Never add a land bridge across an intentional gap.
        from scipy.ndimage import label
        soil=np.isin(f,EARTH)
        cc,num=label(soil)
        for gap in jump:
            for x,y in gap['banks']:
                c=cc[y-1,x]
                if not c:continue
                ys,xs=np.where(cc==c)
                if len(xs)>20 or len(xs)<5 or b[ys,xs].any():continue
                if np.any(f[ys.clip(1)-1,xs]==4):continue
                # Retain the landing and all supporting columns with at
                # least a full layer of soil level with it.
                for i in sorted(set(xs),key=lambda i:-abs(x-i)):
                    col=ys[xs==i]
                    if abs(x-i)<2 or lock[col,i].any():continue
                    if max(col)<y-1:
                        f[col,i]=0
                    elif len(col)>2 and min(col)<y-2:
                        f[col[col<y-2],i]=0
        for gap in jump:seat(a,gap,changes)
        for x,y in changes:
            if f[changes[x,y]-1,x]==0:changes[x,y]=y
        before=f.copy()
        # Freshly exposed soil with an internal cave material should use
        # the same surface treatment as its neighbours.
        air=(f==0)
        exposed=air.copy()
        exposed[1:]|=air[:-1];exposed[:-1]|=air[1:]
        exposed[:,1:]|=air[:,:-1];exposed[:,:-1]|=air[:,1:]
        if p.get('turns'):
            f[(before==12)&exposed]=13
    marks=seams(a)
    adapt_plan(p,changes,jump)
    p['finish']=dict(gaps=jump,background=marks,passes=['walls']+(['terraces'] if shape else [])+(['jumps'] if gaps and shape else []))
    return a,p

def finish(a,plan,seed):
    """Preserve every originally feasible global movement profile."""
    start,goal=plan['start'],plan['goal']
    original=find_paths(a,start,goal)
    for gaps,shape in [(True,True),(False,True),(False,False)]:
        new,p=redraw(a,plan,seed,gaps,shape)
        if any(not replay(new,g['banks'][i],g['banks'][1-i],r)
               for g in p['finish']['gaps'] for i,r in enumerate(g['routes'])):continue
        present=find_paths(new,start,goal) if not np.array_equal(a[0],new[0]) else original
        if {r['profile'] for r in original}.issubset(r['profile'] for r in present):
            p['finish']['before']=[r['profile'] for r in original]
            return new,p,present
    raise ValueError('Terrain traversal check failed')
