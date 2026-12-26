"""Ascending / descending switchbacks. The upper run doubles back over the lower,
one transfer may connect them much earlier. Layers share buttresses where they meet."""
import random
import numpy as np
from scipy.ndimage import label
from ridge import draw,DATA,runs,dist,clamp
def generate(seed,theme='Forest',variation=0):
    from brogen.canvas import size
    W,H=size()
    rng=random.Random(seed^0x2591)
    r=rng.randint
    # Irregularly spaced stations, two or three overlapping passes.
    turns=rng.choice([2,2,2,3])
    topology=random.Random(seed^0xDC719)
    x0=topology.choice([r(4,13),topology.randint(14,28)]);x1=r(round(.62*W),W-6)
    x2=r(7,x1-31) if turns==2 else r(10,min(38,x1-8))
    if turns==2 and topology.random()<.5:x2=topology.randint(4,13)
    ends=[x0,x1,x2]+([r(round(.76*W),W-6)] if turns==3 else [])
    grid=np.zeros((2,H,W),np.uint8);f,b=grid
    yy,xx=np.indices(f.shape)
    shelves=[]
    start=r(6,15);high=round(H/60*(r(33,46) if turns==2 else r(43,50)))
    layouts=[];main=[];transfer=[]
    for k,(beg,end) in enumerate(zip(ends,ends[1:])):
        count=max(2,round(abs(beg-end)/rng.uniform(13,21)))
        xs=np.rint(np.linspace(beg,end,count+1)).astype(int)
        xs[1:-1]+=[r(-2,2) for _ in xs[1:-1]]
        s=int(np.sign(end-beg))
        ctrl=r(1,count-1)
        t0=round(start+(high-start)*k/turns)
        t1=round(start+(high-start)*(k+1)/turns)-r(5,10) if k<turns-1 else high
        heights=np.rint(np.interp(range(count+1),[0,ctrl,count],[t0,t0+(t1-t0)*.5+r(-9,9),t1])).astype(int)
        if turns==2 and k==1 and topology.random()<.56:
            heights[1:]+=np.rint(np.linspace(3,-topology.randint(7,14),count)).astype(int)
        heights=np.clip(heights,max(5,t0-6),t1+3)
        profile={}
        pts=[]
        for i,(a,c) in enumerate(zip(xs,xs[1:])):
            gap=abs(a-c);l=r(1,4);right=r(1,4)
            u=heights[i];v=clamp(heights[i+1],u-gap+l+right,u+gap-l-right) if gap>l+right else u
            heights[i+1]=v
            h=np.rint(np.interp(np.arange(gap+1),[l,max(gap-right,l+1)],[u,v])).astype(int)
            if abs(v-u)<2 and gap>11 and rng.random()<.53:h[l:-right]=u
            for j,y in enumerate(h):
                x=int(a+j*s);profile[x]=int(y)
                if not len(pts) or pts[-1][0]!=x:pts.append((x,int(y)))
                else:pts[-1]=(x,int(y))
            if not i:shelves.append((int(a),int(u),k))
            shelves.append((int(c),int(v),k))
        layouts.append(dict(profile=profile,pts=pts))
    for i in range(1,len(layouts)):
        def margin():
            h,g=[t['profile'] for t in layouts[i-1:i+1]]
            return min(g[x]-h[x] for x in h.keys()&g.keys())
        res=max(8-margin(),0)
        if res:
            layouts[i]['profile']={x:y+res for x,y in layouts[i]['profile'].items()}
            layouts[i]['pts']=[(x,y+res) for x,y in layouts[i]['pts']]
            shelves=[(x,(y+res if j==i else y),j) for x,y,j in shelves]
    if max(y for x,y,k in shelves)>H-5:
        for j in range(len(layouts)-1,-1,-1):
            cap=H-5-8*(len(layouts)-1-j)
            layouts[j]['profile']={x:min(y,cap) for x,y in layouts[j]['profile'].items()}
            layouts[j]['pts']=[(x,min(y,cap)) for x,y in layouts[j]['pts']]
            shelves=[(x,min(y,cap) if t==j else y,t) for x,y,t in shelves]
    for i,t in enumerate(layouts):
        if i:transfer.append((ends[i],layouts[i-1]['pts'][-1][1],t['pts'][0][1]))
        main+=t['pts']
    alternatives=[]
    for i in range(turns-1):
        a,c=layouts[i]['profile'],layouts[i+1]['profile']
        options=sorted(x for x in set(a)&set(c) if abs(x-ends[i+1])>18 and min(x,W-1-x)>7)
        if not options:continue
        x=rng.choice(options)
        if variation and not i:x=max(options,key=lambda z:abs(z-x))
        x=min(options,key=lambda z:abs(z-x)+.55*min(abs(z-q) for q,y,j in shelves if j==i))
        transfer.append((x,a[x],c[x]))
        alternatives.append(main[:main.index((x,a[x]))+1]+main[main.index((x,c[x])):])
    # A single continuous envelope around horizontal and steep routes. Turn points control its thickness.
    rock=np.zeros_like(f,bool)
    protected=rock.copy()
    surface=rock.copy()
    bridges=rock.copy()
    weight=rng.uniform(.6,2.45)
    for k,L in enumerate(layouts):
        stations=[(x,y) for x,y,j in shelves if j==k]
        for i,(x,y) in enumerate(stations):
            rx=r(3,8);ry=r(4,11)
            if (k==0 and i==0) or (k==len(layouts)-1 and i==len(stations)-1):rx+=3
            skew=rng.uniform(-.6,.6)
            contour=np.abs((xx-x+(yy-y)*skew)/rx)**2.5+np.abs((yy-y+1)/ry)**1.75
            rock|=(contour<1)&(yy<y)
            if k and rng.random()<.32:
                bottom=layouts[k-1]['profile'].get(x)
                if bottom is not None:
                    offset=rng.uniform(-.25,.25)
                    stem=rng.uniform(1.8,4.6)
                    rock|=(np.abs(xx-x+offset*(yy-bottom))<stem+np.maximum(0,(yy-y+6)*.5))&(yy>bottom-1)&(yy<y-1)
            if k==0 and (i==0 or rng.random()<.48):
                stem=r(2,6)
                rock|=(np.abs(xx-x+skew*(yy-y))<=stem+np.round((yy-y)**2/56))&(yy<y-1)
        for (a,u),(c,v) in zip(stations,stations[1:]):
            use_deck=abs(u-v)<=1 and abs(a-c)>10 and rng.random()<.86
            depth=rng.choice([1,1,2,3,4,6])*weight
            for x in range(min(a,c),max(a,c)+1):
                y=L['profile'][x]
                protected[y:y+4,x]=True;surface[y-1,x]=True
                if use_deck and min(abs(x-a),abs(x-c))>3:
                    bridges[y-1,x]=True
                else:
                    d=round(depth*(.5+abs(.5-(x-a)/(c-a))))
                    rock[max(0,y-max(2,d)):y,x]=True
    # Short paired towers at a change in direction. Every intermediate landing serves the same climb.
    passages=[];risers=[];platform=[];facade=[]
    choices=[v for v in DATA['assemblies'] if v[0] in (4,5) and 4<=v[1]+v[2]<=8 and v[1]*v[2]>0]
    vocab=rng.choices(choices,weights=[v[-1] for v in choices],k=r(2,4))
    independent=rng
    for m,(x,u,v) in enumerate(transfer):
        rng=random.Random(seed*1237+m)
        count=max(1,round((v-u)/rng.choice([4,4,5])))
        landing=np.rint(np.linspace(u,v,count+1)).astype(int)
        side=1 if x<W/2 else -1
        p=x;steps=[(x,u)]
        for t,(lo,hi) in enumerate(zip(landing,landing[1:])):
            _,left,right,_,_,_=vocab[t%len(vocab)]
            q=x if t==count-1 else clamp(x+side*draw(rng,DATA['turns'],lambda z:1<=z<=3),4,W-5)
            if t==0:q=x
            if t>0:steps.append((q,int(lo)))
            steps.append((q,int(hi)))
            risers.append((q,lo,hi))
            a=max(0,min(q-left,p-1));c=min(W-1,max(q+right,p+1))
            if t==count-1:a=min(x-1,a);c=max(x+1,c)
            protected[lo:hi,a:c+1]=True
            if t<count-1:platform.append((a,c,hi-1))
            if not t:platform.append((min(p,q)-2,max(p,q)+2,lo-1))
            facade.append((a,c,lo,hi))
            if rng.random()<.54:side*=-1
            p=q
        passages.append(steps)
    rng=independent
    def expand(route):
        out=[route[0]]
        for p,q in zip(route,route[1:]):
            if p[0]==q[0]:
                idx=transfer.index((p[0],p[1],q[1]))
                out+=passages[idx][1:]
            else:out.append(q)
        return out
    rock[protected]=False
    # Open breaks near transitions on the same grade. Reject cuts under vertical transfers.
    breaks=[]
    for k,L in enumerate(layouts):
        if rng.random()>.74:continue
        profile=L['profile']
        opt=[x for x,y in profile.items() if profile.get(x-1)==profile.get(x+1)==y
             and all(abs(x-q)>3 for q,_,_ in transfer+shelves)]
        if opt:
            x=rng.choice(opt);y=profile[x]
            if not rock[y-5:y-2,x].any():
                span=topology.randint(1,4)
                for adj in [0,1,-1,2][:span]:
                    if profile.get(x+adj)==y and not rock[y-5:y-2,x+adj].any():
                        breaks.append((x+adj,y))
    f[rock]=12
    thickness=dist(rock)
    f[rock&(thickness<3)]=35
    f[rock&(thickness<2)]=13
    f[surface&~rock]=13
    f[bridges&~rock]=1
    for x,y in breaks:f[y-2:y,x]=0
    for y in range(4,H-1):
        for l,u in runs(rock[y]&protected[y-1]):
            if u-l>=2:b[y-4:y,l:u+1]=20
    for a,c,lo,hi in facade:
        a=max(0,a);c=min(c,W-1)
        b[lo:hi,a:c+1]=20
        if c-a>4 and rng.random()<.64:
            k=rng.choice([a,c-1]);b[lo+1:hi,k:k+2]=0
    for a,c,z in platform:
        f[z,max(a,0):c+1]=9
        if c-a>5 and rng.random()<.6:
            edge=clamp(rng.choice([a,c]),0,W-1)
            f[z-1:z+1,edge]=2
            if rng.random()<.7 and f[z+1,edge]==0:f[z+1,edge]=9
    for x,lo,hi in risers:
        b[lo:hi,x]=20;f[lo:hi,x]=4;f[hi:hi+2,x]=0
        if f[lo-1,x]==0:f[lo-1,x]=9
    # Other exposed surfaces may echo a turn's landing. Their depth comes from the same distribution.
    for x,y,j in shelves:
        if any(abs(x-u)<7 for u,v,w in transfer):continue
        if x<=7 or x>=W-7 or rng.random()<.34:continue
        d=rng.choice([-1,1])
        for i in range(r(1,3)):
            h,l,w,_,_,_=rng.choice(vocab)
            if y+h>H-5 or not 2<=x-l<x+w<=W-3 or not f[y-1,x]:break
            if np.any(f[y:y+h+1,x-l:x+w+1]):break
            f[y+h-1,x-l:x+w+1]=9;f[y:y+h,x]=4;b[y:y+h-1,x-l:x+w+1]=20
            if rng.random()<.57:b[y+1:y+h-1,x-l:x-l+1]=0
            if rng.random()<.6:
                j=x-l if d>0 else x+w
                f[y+h-2,j]=9
                if rng.random()<.66:f[y+h,j]=9
            if rng.random()<.42 and w>1:f[y+h-1,x+w-1]=0
            y+=h;x+=d*r(1,min(w,l))
    reverse=random.Random(seed^0x189B).random()<.36
    paths=[dict(name='折返',points=expand(main))]+[dict(name='直上'+str(i+1),points=expand(alt)) for i,alt in enumerate(alternatives)]
    if reverse:
        for path in paths:path['points'].reverse();path['name']=path['name'].replace('直上','直下')
    start,goal=paths[0]['points'][0],paths[0]['points'][-1]
    for x,y in [start,goal]:
        f[y:y+3,x-1:x+2]=0;f[y-1,x-2:x+3]=13
    cc,n=label(grid.any(0));tiny=np.bincount(cc.ravel())<18;tiny[0]=False
    tiny[cc[surface]]=False
    for x,y in [start,goal]:tiny[cc[y-1,x]]=False
    grid[:,tiny[cc]]=0
    if random.Random(seed^0xA788).random()<.5:
        grid=grid[:,:,::-1].copy()
        for path in paths:path['points']=[(W-1-x,y) for x,y in path['points']]
        start,goal=paths[0]['points'][0],paths[0]['points'][-1]
    return grid,dict(routes=paths,start=start,goal=goal,turns=turns)
