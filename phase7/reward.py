"""An optional, paired intervention. Change exactly one placement, never the terrain."""
from battle import *
from pathfinder import _search,_board

def is_suit(o):
    return o['type']=='Mook' and o['variation']==6

def valid_approach(b,p,o,items):
    x,y=point(o);z,v=o['lip'];r=o['approach'];target=o['use']
    if r['profile']!='intact' or not replay(b,p['start'],[z,v],r):return False
    # Do not use the suit itself as a wall or step. Run the same path with
    # and without an imaginary obstacle at its initial position.
    box=b.copy();box[0,y:y+3,x-1:x+2]=30
    if not replay(box,p['start'],[z,v],r):return False
    if any(abs(i-x)<=1 and y-1<=j<y+3 for i,j in r['points']):return False
    s=Space(b)
    if not s.room[v,min(x,z):max(x,z)+1].all():return False
    if not 3<=v-y<=11 or not 0<=abs(z-x)<=3:return False
    blocks=[[x,j]for j in range(y+3,v)if not s.clear[j,x]]
    if blocks!=o['cut'] or len(blocks)>1:return False
    if blocks and (x!=z or blocks[0][1]!=v-1 or b[0,v-1,x] in (30,65)):return False
    if not any(q['type']=='Mook' and list(point(q))==target for q in items):return False
    u,t=target
    if any(min(x,u)<=i<=max(x,u) and y-1<=j<=y+1 for i,j in r['points']):return False
    # Reserve 3 high for placement, land on a 2-high proxy for the sprite.
    box[0,y+2,x-1:x+2]=b[0,y+2,x-1:x+2]
    drop=o.get('drop')
    if not drop or drop['profile']!=('rifle' if blocks else 'intact') or drop['breaks']!=blocks:return False
    if blocks:
        # The general replay requires an initially clear two-cell goal, so
        # verify the strictly vertical case independently after opening the roof.
        if drop['points']!=[[x,j]for j in range(v,y+1,-1)]:return False
        if drop['actions']!=[['down',1]]+[['fall',i] for i in range(2,v-y-1)]:return False
        if not s.clear[y+2:v-1,x].all() or not s.room[v,x] or not s.stand[v,x]:return False
    elif not replay(box,[z,v],[x,y+2],drop):return False
    if any(j<y+2 or abs(i-x)>3 for i,j in drop['points']):return False
    return (t==y and 4<=abs(u-x)<=16 and
            bool(s.clear[y:y+2,min(x,u):max(x,u)+1].all()))

def offer_reward(data,items,edition):
    """Optional comparison with exactly one suit moved or one rifleman exchanged."""
    rng=np.random.default_rng([data['seed']&0xffffffff,edition,697])
    if data['mode'] in ('quiet','scenery'):return
    p=data['p'];a=data['a'];b=screen(data,items);s=Space(b);bare=Space(a)
    plain=screen(data,[o for o in items if o['type']!='WallOfGuns'])
    units=[o for o in items if o['type']=='Mook']
    suit=next((o for o in units if is_suit(o)),None)
    if len(units)<8:return
    # Prefer to trade one ordinary enemy in the same area, unpaired if possible.
    pairs={tuple(o['partner']) for o in units if 'partner' in o}
    trade=[suit] if suit else [o for o in units if o['variation']==0 and 'partner' not in o and point(o) not in pairs]
    if not trade:return
    locked=s.mask([z for q in items if q is not suit for z in cells(q)])
    Y,X=np.indices(s.f.shape)
    start=np.hypot(X-p['start'][0],Y-p['start'][1])
    end=np.hypot(X-p['goal'][0],Y-p['goal'][1])
    land=s.mask([z for gap in p['finish']['gaps'] for z in gap['banks']])
    floor=offset(~np.isin(a[0],[0,1,4,7,51,55,56,60,61,64,79]),0,-1)
    mask=strip(s.zero&~locked&~land,-1,1,0,2)&strip(floor,-1,1)&(start>=9)&(end>=12)
    choices=[]
    for x,y in sites(mask):
        # An existing same-floor target in an open lane. No free-standing
        # suit in a dead end just to fill a quota.
        candidates=[]
        for q in units:
            u,j=point(q)
            if q is suit or j!=y or not 4<=abs(x-u)<=16:continue
            if not s.clear[y:y+2,min(x,u):max(x,u)+1].all():continue
            if not any(t is not q for t in trade):continue
            candidates.append(q)
        if not candidates:continue
        q=max(candidates,key=lambda o:(o['variation'] in (3,13),end[y,x]>end[y,o['x']],-abs(o['x']-x)))
        u=q['x']
        # Prefer the endward engagement and an unobstructed drop.
        score=1+1.6*(q['variation'] in (3,13))+1.2*(end[y,x]>end[y,u])+.35*min(3,len(candidates))
        score+=.8*bare.stand[y,min(x,u):max(x,u)+1].mean()
        for v in range(y+3,min(y+12,s.h-1)):
            if not s.room[v,x]:
                if s.clear[v,x] and v+1<s.h-1 and not s.clear[v+1,x]:continue
                if v+1<s.h-1 and bare.stand[v+1,x] and not bare.clear[v,x] and s.f[v,x] not in (30,65):
                    choices.append((score*rng.uniform(.9,1.1),x,y,x,v+1,[[x,v]],q))
                break
            for z in range(x-3,x+4):
                if not (1<=z<s.w-1 and z!=x and bare.stand[v,z] and s.stand[v,z]):continue
                if not s.room[v,min(x,z):max(x,z)+1].all():continue
                # No path across a second ledge masquerading as an open drop.
                if not s.clear[v-1,min(x,z)+1:max(x,z)].all():continue
                choices.append(((score+3)*rng.uniform(.9,1.1),x,y,z,v,[],q))
    cached={};board=_board(b)
    for _,x,y,z,v,cut,q in sorted(choices,key=lambda row:-row[0]):
        if (z,v) not in cached:cached[z,v]=_search(board,p['start'],[z,v],'intact')
        r=cached[z,v]
        if not r:continue
        box=b.copy();box[0,y:y+2,x-1:x+2]=30
        drop=_search(_board(box),[z,v],[x,y+2],'rifle' if cut else 'intact')
        if not drop:continue
        replace=min((m for m in trade if m is not q),key=lambda m:abs(x-m['x'])+abs(y-m['y']))
        o=object_at('Mook',x,y,6,'可夺机甲',lip=[z,v],use=list(point(q)),cut=cut,approach=r,
                    overhead=overhead(bare,x,y),previous=[*point(replace),replace['variation']],drop=drop)
        alt=[o if t is replace else t for t in items]
        if all(valid_approach(grid,p,o,alt)for grid in (b,plain)):return alt
