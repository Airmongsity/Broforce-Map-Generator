"""Choose real theme variants at existing sites. Work on the pre-material grid.

The game's similarly named arrays have different contents. Sizes here are
conservative tile reservations from the local game and BfcRender probes.
They are not extra collision geometry.
"""
import numpy as np
from collections import Counter

INDOOR='IndoorDoodad'
OUTDOOR='OutdoorDoodad'
BACK='TreeFoliageBackground'
# variation, left, right, clear height. No hanging fixtures on the floor.
ROOM={
    'Desert':[(15,1,1,2),(16,1,0,2),(7,0,0,2),(8,0,0,2),
              (2,0,0,1),(3,0,0,1),(4,0,0,1),(5,0,0,1)],
    'City':[(10,1,1,2),(11,1,1,2),(13,1,1,2),(16,1,1,3),(17,1,1,3),
            (0,0,0,3),(14,0,0,3),(1,0,0,2),(2,0,0,2)],
    'Hell':[(v,0,0,1) for v in (0,1,2,5,6,7)]
}
STREET={
    'City':[(4,1,0,5),(17,1,1,2),(21,1,1,2),(6,0,0,2),(7,0,0,2),
            (30,0,0,1),(31,0,0,1),(32,0,0,2),(33,0,0,2)],
    'Desert':[(30,0,0,1),(31,0,0,2),(1,0,0,2),(2,0,0,2),(5,0,0,1),
              (6,0,0,1),(37,0,0,1),(40,0,0,1),(43,0,0,1)],
    'Hell':[(v,0,0,2) for v in (1,3,4,7)]
}
CARS={'City':(5,11,16),'Desert':(32,33,34,35)}
# Foreground silhouettes with the ground buried one or two rows. The
# second number is the half-width including an allowance for parallax.
SILHOUETTES={
    'Desert':[((0,1,2,3,4,6,7,8),2,1,6,'枯树')],
    'City':[((0,1,2,3,4,5),6,3,6,'废轮胎堆')],
    'Hell':[((8,10,11),5,2,10,'遗迹')]
}
DESERT_LANDMARKS=(
    ((10,11),8,2,9,'风蚀岩'),
    ((14,15,16,19,20),6,2,4,'风蚀岩'),
    ((26,),8,2,7,'油田设施'),
    ((30,36),5,2,6,'油田设施'),
    ((31,),6,2,12,'油田设施'))

def dress(rows,theme,profile,grids,seed,roster):
    from battle import cells
    # Use one common mask across paired terrain versions. A wide prop must
    # keep its support when the proposed passage opens.
    f,b=grids[0]
    h,w=f.shape
    solid=np.logical_and.reduce([np.isin(a[0],(2,6,9,12,13,35)) for a in grids])
    free=np.logical_and.reduce([a[0]==0 for a in grids])
    wall=np.logical_and.reduce([a[1]!=0 for a in grids])
    outside=np.logical_and.reduce([a[1]==0 for a in grids])
    earth=np.isin(f,(12,13,35))
    occupied=np.zeros_like(solid)
    for item in roster:
        for x,y in cells(item):
            if 0<=x<w and 0<=y<h:occupied[y,x]=True
    def fits(x,y,l,r,n,indoor):
        if x<l or x+r>=w or y<1 or y+n>h:return False
        span=slice(x-l,x+r+1)
        area=(slice(y,y+n),span)
        return (solid[y-1,span].all() and free[area].all() and not occupied[area].any()
                and (wall if indoor else outside)[area].all())
    def back(x,y,r,n,drop):
        if x<r or x+r>=w or y<drop or y+n>h:return False
        span=slice(x-r,x+r+1)
        # Keep the feet behind mass even looking a few columns to either side.
        return (solid[y-drop:y,span].all() and free[y:y+n,x-1:x+2].all()
                and outside[y:y+n,x-1:x+2].all() and not f[y+n:,x].any()
                and all(abs(x-u)>r+radius+2 for u,radius in skyline))
    result=[];skyline=[];cars=[];uses=Counter()
    terrain=int(seed)&0xffffffff
    if theme=='Desert' and any(z['type']=='Parallax1' for z in rows):
        # Large silhouettes need a plateau of their own. Conditioning on
        # the positions of Jungle trees almost entirely removes the rocks.
        rng=np.random.default_rng([terrain,121])
        tops=np.max(np.where(f!=0,np.arange(1,h+1)[:,None],0),axis=0)
        sites=[(x,int(y)) for x,y in enumerate(tops) if y>=3 and earth[y-1,x]]
        families=['风蚀岩','油田设施']
        if rng.random()<.38:families.reverse()
        for family in families:
            options=[]
            for variants,r,drop,n,label in DESERT_LANDMARKS:
                if label!=family:continue
                for x,y in sites:
                    if not back(x,y,r,n,drop) or not earth[y-drop:y,x-r:x+r+1].all():continue
                    if any(abs(x-u)<30 for u,_ in skyline):continue
                    # Penalize bases cut in half by the next rise.
                    level=int(np.count_nonzero(tops[x-r:x+r+1]==y))
                    options.append((level+rng.uniform(0,6),x,y,r,drop,variants))
            if options:
                _,x,y,r,drop,choices=max(options)
                result.append(dict(type=BACK,x=x,y=y-drop,variation=int(rng.choice(choices)),role=family))
                skyline.append((x,r))
    for row in rows:
        k,x,y=row['type'],row['x'],row['y']
        if k in ('Parallax1','Parallax2','Parallax3'):
            if row.get('role')=='谷底远景':continue
            i=int(k[-1])-1
            rng=np.random.default_rng([terrain,117,i,x,y])
            # Desert Parallax1[5] is a flagpole, not a near mountain.
            result.append(dict(row,variation=int(rng.integers(profile['parallax'][i])),
                               y=max(0,y-profile['lower'][i])))
        elif k==BACK:
            # Jungle foliage arrives at floor-1. Re-evaluate the ground, then
            # select by silhouette, never by a random index in this mixed array.
            rng=np.random.default_rng([terrain,113,x,y])
            pool=SILHOUETTES[theme]
            for i in rng.permutation(len(pool)):
                variants,r,drop,n,label=pool[i]
                if not back(x,y+1,r,n,drop):continue
                result.append(dict(row,y=y+1-drop,variation=int(rng.choice(variants)),role=label))
                skyline.append((x,r))
                break
        elif k in (INDOOR,OUTDOOR):
            indoor=k==INDOOR
            rng=np.random.default_rng([terrain,119,x,y,int(indoor)])
            pool=(ROOM if indoor else STREET)[theme]
            options=[pool[i] for i in rng.permutation(len(pool))]
            # Keep the random order for ties. A room with only one free
            # column can otherwise use the same bin at every site.
            options.sort(key=lambda p:uses[k,p[0]])
            if not indoor and theme in CARS and 3<=x<w-3 and y>=3:
                # A skyline road on a solid mass, never a roof or bridge.
                land=earth[y-1,x-3:x+4].all() and solid[y-3:y,x-3:x+4].all()
                road=(5<=x<w-5 and solid[y-1,x-5:x+6].all() and free[y:y+3,x-5:x+6].all())
                if land and road and not f[y:,x].any() and all(abs(x-u)>22 for u in cars):
                    options.insert(0,(int(rng.choice(CARS[theme])),2,2,3))
            for v,l,r,n in options:
                if not fits(x,y,l,r,n,indoor):continue
                if not indoor and v in CARS.get(theme,()):cars.append(x)
                uses[k,v]+=1
                occupied[y:y+n,x-l:x+r+1]=True
                result.append(dict(row,variation=v,scenerySpan=[l,r,n]))
                break
        else:result.append(row)
    return result
