"""One extra intervention, without changing the underlying map arrays."""
from arrange import *
from pathfinder import _search,_board

def with_items(d,items):
    # Re-run physical checks and routes when supply objects move.
    b=screen(d,items)
    walks=find_paths(b,d['p']['start'],d['p']['goal'])
    if not {r['profile'] for r in d['walks']}<={r['profile']for r in walks}:return
    if not check_paths(dict(d,paths=[]),b):return
    if 'walk' in d['p'] and not replay(b,d['p']['start'],d['p']['goal'],d['p']['walk']):return
    return dict(d,items=items,b=b,walks=walks,paths=walks)
def experiment(d,items,m):
    if not m['reward']:
        # Seek a lever against real fire, not a suit for a single stray dog.
        trial=offer_reward(d,items,d['edition'])
        if trial is None:return
        q=reward_info(d,trial)
        if q['v'] not in (3,13) or q['crossing'] or q['pre']:return
        if any(any([p['x'],p['y']] in e['zone'] for e in m['events']) for p in trial if is_suit(p)):return
        # Require that the approach has not already met the target, even if
        # bypassing a firefight by one row.
        if any(abs(x-q['target'][0])<=2 and abs(y-q['target'][1])<=1 for x,y in q['via']):return
        verify(d,trial)
        return d,trial,'mech'
    q=m['reward']
    if not q['pre']:return
    old=next(o for o in items if is_suit(o))
    gun=next(o for o in people(items) if list(point(o))==q['target'])
    gx,gy=q['target']
    if not isgun(gun):return
    s=Space(d['a'])
    locked=s.mask([c for o in items for c in cells(o)])
    land=s.mask([p for g in d['p']['finish']['gaps'] for p in g['banks']])
    # Use existing low crates only. Try both offsets under the first contact.
    for u,v in q['pre']:
        for x in [u,u-1]:
            if not 1<=x<s.w-2 or gy<=1 or not s.zero[gy:gy+2,x:x+2].all():continue
            if not s.stand[gy,x:x+2].all() or s.f[gy-1,x:x+2].min()==0:continue
            if (locked|land)[gy,x:x+2].any():continue
            for t in sorted([o for o in items if o['type']=='Crate' and o['variation'] in (1,2)],
                           key=lambda o:abs(o['x']-x)+abs(o['y']-gy)):
                alt=copy.deepcopy(items);alt[items.index(t)].update(x=x,y=gy,role='低箱掩护')
                try:e=with_items(d,alt)
                except AssertionError:continue
                if e is None:continue
                b=e['b']
                route=_search(_board(b),d['p']['start'],old['lip'],'intact')
                if not route or trace(Watch(b,24).line(gun),route['points']).any():continue
                if trace(Watch(d['a'],24).line(gun),route['points']).any():continue
                suit=next(o for o in alt if is_suit(o));suit['approach']=route
                if not valid_approach(b,d['p'],suit,alt):continue
                verify(e,alt)
                return e,alt,'crate'
def check_stops(d,items,m):
    # A ray crossing through a SINGLE destructible tile can erase a respite.
    for e in m['events']:
        x,y=e['rest'];weak=[]
        for o in people(items):
            a,b=point(o)
            if o['variation'] not in MAIN:continue
            h=b+int(o['variation']==13)
            if not (y<=h<=y+1) or abs(a-x)>24 or (o['variation']==13 and x>a):continue
            wall=[[i,h]for i in range(min(a,x)+1,max(a,x)) if int(d['a'][0,h,i]) not in (0,4,51,55,56,60,79)]
            if len(wall)==1 and d['a'][0,h,wall[0][0]] not in (30,65):
                cut=d['a'].copy();cut[0,h,wall[0][0]]=0
                if Watch(cut,24).line(o)[y,x]:weak+=wall
        e['weak']=weak
        marks=m['after'][e['profile']]
        e['fireAt']=next((p for p in marks['fire']if p>e['j']),None)
        e['off']=[key for key,u in m['after'].items()if not any(h['gun']==e['at'] and h['type']=='Mook' for h in u['encounters'])]
def pack(d,items,m,tag):
    return dict(seed=d['seed'],tag=tag,
         objs=[o for o in items if actor(o)],walks=d['walks'],stats=describe(d,items),mech=reward_info(d,items))
def plan(d):
    items,m=arrange(d);verify(d,items)
    assert all((q['type'],q['variation'])==(o['type'],o['variation'])and(q['type']=='Mook' or q==o)for q,o in zip(items,d['current']))
    check_stops(d,items,m)
    extra=experiment(d,items,m)
    return items,m,extra
