"""Keep the roster and all non-Mook objects. Match displaced soldiers to existing floors."""
from flow import *

def place(p,events,protect,watch):
    zone=protect.copy()
    for e in events:
        for i,j in e['zone']:zone[j,i]=True
    # No new crossing from an old combat lane into the pause, even after
    # that route's cuts. Protect the reward lip too.
    bad=near(zone,3,2)
    wide=near(zone,4,2)
    rear=p.s.mask(p.suit['approach']['points'][-14:]) if p.suit else p.w.blank
    def crosses(pt):
        return any((w.ray(*pt,3)&(zone|rear)).any() for w in watch)
    locked=p.reserve.copy()
    taken=[]
    out=copy.deepcopy(p.items)
    old=p.items
    ids={id(q):k for k,q in enumerate(old)}
    pending=[ids[id(q)] for q in p.crew if id(q) not in p.frozen]
    def put(i,x,y,role):
        if (x,y)!=point(out[i]):
            out[i].update(x=x,y=y,role=role)
            out[i].pop('partner',None);out[i].pop('gate',None)
        taken.append(i)
        for u,v in cells(out[i]):
            if locked[v,u] and not any(shared_gate(out[i],q) and (u,v) in cells(q) for q in p.fixed):return False
            locked[v,u]=True
        return True
    for q in p.crew:
        if id(q) in p.frozen and not put(ids[id(q)],*point(q),q['role']):return
    guns=[k for k in pending if isgun(old[k])]
    if len(guns)<len(events):return
    def gunfits(x,y):
        return not (wide[y,x] or crosses((x,y)) or locked[y:y+2,x-1:x+2].any())
    def delta(k,pos):
        x,y=point(old[k]);a,b=pos
        return abs(x-a)+2*abs(y-b)
    for e in events:
        x,y=e['at']
        if not gunfits(x,y):return
        # Prefer an existing gun on that floor, or one currently preventing a pause.
        i=min(guns,key=lambda k:delta(k,(x,y))-(18 if crosses(point(old[k])) else 0))
        if not put(i,x,y,'出口机枪'):return
        guns.remove(i)
    movable=[]
    for i in guns:
        x,y=point(old[i])
        if not gunfits(x,y):movable.append(i)
        elif not put(i,x,y,'机枪兵'):return
    for i in movable:
        options=[xy for xy in sites(p.firing) if gunfits(*xy)]
        if not options:return
        x,y=min(options,key=lambda z:delta(i,z)+10*any(abs(z[0]-a)<8 and abs(z[1]-b)<=1 for a,b in [point(out[t]) for t in taken if isgun(out[t])])-8*int(p.routepoints[z[1],z[0]]))
        if not put(i,x,y,'邻层机枪'):return
    moved=[]
    for i in pending:
        if isgun(old[i]):continue
        x,y=point(old[i])
        if (wide if old[i]['variation']==1 else bad)[y,x] or (locked[y:y+2,x].any() and 'gate' not in old[i]):
            moved.append(i);continue
        if not put(i,x,y,old[i]['role']):return
    choices=p.space&~locked&~offset(locked,0,1)&~bad&(p.start>=8)&(p.end>=3)
    spots=sites(choices)
    if len(spots)<len(moved):return
    if moved:
        # Existing individual groups may split. Avoid introducing fake partner metadata.
        cost=np.zeros((len(moved),len(spots)))
        cluster=near(p.s.mask([point(out[i])for i in taken]),1,0)
        for j,(x,y) in enumerate(spots):
            for k,i in enumerate(moved):
                z=old[i]
                if z['variation']==1 and (wide[y,x] or p.start[y,x]<=13 or p.end[y,x]<6 or near_by_local(p.rescue,x,y,4,2)):
                    cost[k,j]=1e6;continue
                cost[k,j]=delta(i,(x,y))+3*cluster[y,x]+4*int(not p.stable[y,x])-3*int(p.routepoints[y,x])
                if events and any(abs(y-gy)<=1 and 2<=abs(x-gx)<=5 for gx,gy in [e['at'] for e in events]):cost[k,j]-=3
        ii,jj=linear_sum_assignment(cost)
        for k,j in zip(ii,jj):
            if cost[k,j]>1e5 or not put(moved[k],*spots[j],'侧翼驻兵'):return
    for o in out:
        if 'partner' in o and not any(list(point(q))==o['partner'] and q['y']==o['y'] for q in people(out)):
            o.pop('partner');o['role']='楼层驻守'
    for e in events:
        # A spot remains independently reachable on its own route, including
        # when a different route is a shortcut.
        r=p.d['walks'][e['ir']]
        for w in (watch[0],watch[e['ir']+1]):
            if not trace(w.clear(out),e['zone']).all():return
    if p.suit:
        m=next(q for q in out if is_suit(q))
        if any(o['type']=='Mook' and list(point(o))==m['lip'] for o in out):return
    return out

def near_by_local(mask,x,y,r,h):
    return mask[max(0,y-h):y+h+1,max(0,x-r):x+r+1].any()

def arrange(d):
    p=Pacer(d)
    p.protect_reward()
    cs=p.candidates()
    watch=[p.w]+[Watch(modify(d['a'],r),24) for r in d['walks']]
    maxevents=2 if len(d['walks'][0]['points'])>=110 else 1
    accepted=[]
    for e in cs:
        if len(accepted)>=maxevents:break
        if any((f['ir']!=e['ir'] or abs(f['j']-e['j'])<35 or
               np.linalg.norm(np.subtract(e['at'],f['at']))<15 or
               np.linalg.norm(np.subtract(e['rest'],f['rest']))<13) for f in accepted):continue
        attempt=place(p,accepted+[e],p.protect,watch)
        if attempt:accepted.append(e)
    items=place(p,accepted,p.protect,watch) if accepted or p.suit else None
    if not items:items=copy.deepcopy(p.items);accepted=[]
    a=describe(d,p.old);b=describe(d,items)
    for e in accepted:
        key=e['profile'];e['before']=e['j'] in a[key]['stop']
        e['change']=not any(g['gun']==e['at'] and g['type']=='Mook'for g in a[key]['encounters'])
        assert e['j'] in b[key]['stop'] and e['k'] in b[key]['fire']
    changes=[[o['variation'],list(point(o)),list(point(q))]for o,q in zip(p.old,items) if point(o)!=point(q)]
    accepted.sort(key=lambda q:q['j'])
    return items,plain(dict(events=accepted,changed=changes,rewardBefore=p.before,reward=reward_info(d,items),
                    before=a,after=b,why=p.note))
