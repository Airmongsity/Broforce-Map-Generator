"""Independent placement checks in game coordinates, with a conservative obstacle overlay."""
import math
def occupied(a,plan,objects):
    out=a.copy();fg,bg=a;H,W=fg.shape
    taken={};start=tuple(plan['start']);spawns=[]
    def reserve(item,x,y,h=2):
        assert 0<=x<W and 1<=y<=H-h and fg[y-1,x] not in (0,4,51,55,56,60,79),(x,y,item)
        assert not fg[y:y+h,x].any(),(item,x,y)
        assert (x,y) not in taken or {item['type'],taken[x,y]['type']}=={'CheckPoint','PureEvil'},(item,taken.get((x,y)))
        taken[x,y]=item
    for item in objects:
        kind,x,y=item['type'],item['x'],item['y']
        assert 0<=x<W and 0<=y<H,item
        if kind.startswith(('Parallax','CaveParallax')) or kind=='TreeFoliageBackground':continue
        if kind in ('TreeBushBackground','TreeBackground'):
            assert not fg[y,x] and fg[y-1,x] in (12,13,35) and not bg[y,x]
            continue
        if kind=='SpawnPoint':
            assert (x,y)==start;spawns.append(item)
        if kind in ('Mook','MookDoor'):
            assert math.dist(start,(x,y))>=8
        if kind=='MookDoor':
            d=item['exit'];assert d in (-1,1)
            for n in [-1,0,1,2,3]:
                c=x+n*d
                reserve(item,c,y,3 if n<2 else 2)
                if n<2:assert bg[y:y+2,c].all(),item
        elif kind=='Mook' and item['variation']==3:
            for c in range(x-1,x+2):reserve(item,c,y)
        elif kind in ('Crate','Cage','AmmoCrate'):
            w=1 if kind=='AmmoCrate' else 2
            h=2 if kind=='Cage' or kind=='Crate' and item['variation']==0 else 1
            y-=int(kind=='Cage')
            for u in range(w):reserve(item,x+u,y)
            out[0,y:y+h,x:x+w]=9
        elif kind=='Fence':
            reserve(item,x,y);reserve(item,x+1,y)
        else:reserve(item,x,y)
    assert len(spawns)==1
    return out
