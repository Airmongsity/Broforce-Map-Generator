"""One command for a new deterministic, locally rendered comparison series."""
from links import *
from dataclasses import asdict
import argparse,shutil
from motion import collision_rows
from brogen import encounters
from skyways import branches

def weapon(b,a,s,t):
    c=b.copy()
    c[0][b[0]!=a[0]]=30
    path=attack(c,s,t)
    if path:
        assert all(a[0,y,x]==b[0,y,x]for x,y in path['breaks'])
        return path

def extract(path):
    level,=bfc.levels(bfc.load(path))
    return np.array([[[VOC.index(z.text) for z in col]for col in level.find(k)]
                     for k in ('Foreground','Background')],np.uint8).transpose(0,2,1)

def through(b,a,s,t,kind,mark):
    if kind=='end' or kind=='none':return weapon(b,a,s,t)
    x,y=mark
    targets=[(x-1,y-1),(x+2,y-1)] if kind=='Cage' else [mark]
    paths=[]
    for p in targets:
        if b[0,p[1],p[0]]not in AIR or b[0,p[1]-1,p[0]] in AIR:continue
        first=weapon(b,a,s,p)
        if not first:continue
        # Apply all previous cuts. Props keep their occupied footprint, even
        # when a destroyed ground tile might make them drop in the game.
        aa=a.copy();bb=b.copy()
        for u,v in first['breaks']:aa[0,v,u]=bb[0,v,u]=0
        last=weapon(bb,aa,p,t)
        if last:
            paths.append(dict(points=first['points']+last['points'][1:],turn=len(first['points'])-1,
                        breaks=first['breaks']+last['breaks'],cost=first['cost']+last['cost'],via=p))
    return min(paths,key=lambda x:x['cost'],default=None)

def choice(d,o,*,draft=None,feedback=True):
    lab=Lab(d,o,draft=draft,feedback=feedback)
    result=lab.compare()
    if 'j' in result:return result
    return dict(**result,kind='none',target=lab.t,first=lab.ref[lab.t],direct=[lab.ref[lab.t]])

def prepare_scene(seed,theme,mode='standard',edition=0,progress=None,*,deferred=None,architecture=None):
    raw,roster=produce(seed,themes.base(theme),mode=mode,edition=edition,layout=theme,architecture=architecture)
    if not raw['p'].get('pairedSpan'):
        return arrange_scene(raw,roster,theme,progress,deferred=deferred)
    from brogen.ridgeline import routes
    from section11 import staff
    for attempt in range(4):
        if attempt:
            raw,roster=staff(raw['a'],raw['p'],raw['paths'],seed,themes.base(theme),mode,edition,theme,
                             variant=attempt*1000003+edition)
        tentative=[] if deferred is not None else None
        _,d,o=arrange_scene(raw,roster,theme,progress,deferred=tentative)
        w=traversal(d['b'],o)
        if all(routes(w,d['p']['start'],d['p']['goal'],d['p']['pairedSpan']).values()):
            if tentative:deferred.extend(tentative)
            d['p']['section']['architecture']['staffingAttempt']=attempt
            return raw,d,o
    raise ValueError('当前物件布置未能保留上下两条通路。')

def crossing_routes(d,o,board,span):
    s,t=d['p']['start'],d['p']['goal']
    if d['p'].get('pairedSpan'):
        from brogen.ridgeline import routes
        return routes(traversal(board,o),s,t,span)
    return branches(board,s,t,span)

def arrange_scene(raw,roster,theme,progress=None,*,fixed=None,anchors=(),route_seed=None,route_model='coupled',deferred=None):
    seed=raw['seed']
    d=themes.style(raw,theme,roster=roster)
    if fixed is not None:d=dict(d,a=fixed)
    if progress:progress(local.plain(local.overview(seed,'section',d['a'],d['p'])))
    base=themes.props(roster,theme,raw['a'],seed)
    if anchors:
        base=base+list(anchors)
        d=dict(d,items=d['items']+list(anchors))
    encounters.specialize(d,[base])
    if route_seed is not None and fixed is None:raise ValueError('联合分岔布置需要定稿地形')
    units=base+encounters.extend(d,base,route_seed=route_seed,route_model=route_model,deferred=deferred)
    # Freeze before choosing a route. Indices are already in export order.
    d=dict(d,current=units,stats=dict(d['stats'],mooks=sum(u['type'] in ('Mook','HellEnemy') for u in units)))
    d['b']=screen(d,units,d['a'])
    d['walks']=local.find_paths(d['b'],d['p']['start'],d['p']['goal'])
    if not d['walks']:raise ValueError('最终布置缺少可回放路线')
    return raw,d,units

def plan(seed,theme,mode='standard',edition=0,progress=None,*,lighting=True,architecture=None):
    deferred=[] if lighting and theme=='Hell' else None
    raw,d,o=prepare_scene(seed,theme,mode,edition,progress,deferred=deferred,architecture=architecture)
    result=choice(d,o,draft=raw);j=result.pop('j',None)
    s,t=d['p']['start'],d['p']['goal']
    versions=[('first',d['a'])]
    if j:
        versions+=[(name,themes.materialize(j.apply(raw['a'],close),theme))
                   for name,close in [('open',False),('shut',True)]]
    if deferred:
        from brogen.hell_art import finish
        d,o=finish(d,o,versions,deferred[0])
    # Balanced across consecutive pairs, deterministic order inside each.
    bit=int(np.random.default_rng([(seed&0xffffffff)//2,56417]).integers(2))^(seed%2)
    tags=['ba'[bit],'ab'[bit],'c'] if j else ['a']
    entry=dict(seed=seed,theme=theme,attempt=d['p']['attempt'],start=s,goal=t,kind=result['kind'],
          target=result['target'],link=asdict(j) if j else None,versions={},sites=result['log'],
          candidateCount=result['all'],land=d['p']['section'])
    if mode!='standard' or edition:entry.update(mode=mode,edition=edition)
    if j and themes.base(theme)!=theme:
        entry['link']['change']=[(x,y,int(versions[1][1][0,y,x])) for x,y,_ in j.change]
    return d,o,result,versions,tags,entry

def readback(path,d,o,expected,via,kind,target):
    """Reconstruct terrain, occupancy, actors and route evidence from disk."""
    a=extract(path)
    m,=bfc.levels(bfc.load(path))
    from brogen import script_export
    assert m.findtext('theme')==d['theme']
    script_export.verify(path,m)
    from brogen.canvas import resolve_weather
    env=dict(d.get('environment',{}),weatherType=resolve_weather(d['theme'],d.get('environment')))
    assert all(m.findtext(k)==v for k,v in env.items())
    read_units=[dict(type=z.findtext('type'),variation=int(z.findtext('variation')),
                     x=int(z.findtext('position/c')),y=int(z.findtext('position/r'))) for z in m.find('DoodadList')]
    assert len(o)==len(read_units)
    assert all(all(z[k]==v for k,v in disk.items()) for z,disk in zip(o,read_units))
    units=[dict(z,**disk)for z,disk in zip(o,read_units)]
    s,t=tuple(d['p']['start']),tuple(d['p']['goal'])
    assert [(z['x'],z['y']) for z in read_units if z['type']=='SpawnPoint']==[s]
    state=dict(d,a=a)
    lab=Lab(state,units)
    bits=[(z['type'],z['x'],z['y'],z['variation'])for z in read_units]
    assert np.array_equal(with_props(a,bits),lab.b)
    if any(z['type']=='Zipline'for z in units):
        from equipment import pairs_in
        assert pairs_in(m)==lab.w.gear['cables']
    assert local.plain(lab.ref[t])==local.plain(expected)
    alt=lab.best(lab.ref,kind,tuple(target)) if kind!='none' else lab.ref[t]
    assert local.plain(alt)==local.plain(via)
    if d['p'].get('pairedSpan'):
        assert all(crossing_routes(d,units,lab.b,d['p']['pairedSpan']).values())
    # Preserve the stronger independent check that a cable is never mandatory.
    local.verify(dict(state,paths=[Walk(lab.b,grounded=True).solve(s,t)]),units)
    return a,lab.b

def one(seed,theme,folder,*,mode='standard',edition=0,progress=None,architecture=None,selected_only=False,prepared=None):
    d,o,result,versions,tags,entry=prepared or plan(seed,theme,mode,edition,progress,architecture=architecture)
    s,t=entry['start'],entry['goal']
    if progress:
        i=int(len(versions)>1)
        name,grid=versions[i]
        info=local.overview(seed,'section',grid,dict(d['p'],routes=[result[name]]))
        progress(local.plain(info))
    for index,(name,arr) in enumerate(versions):
        # Desktop shelves expose only the selected layout. Keep the original
        # index for its routes, readback, digest and edition identifiers.
        if selected_only and index!=int(len(versions)>1):continue
        key=str(seed)+'-'+tags[index]
        path=store(folder,key,d,o,arr)
        actual_route=result['direct'][index]
        actual,b=readback(path,d,o,actual_route,result[name],result['kind'],result['target'])
        assert np.array_equal(actual,arr)
        assert result[name]['points'][-1]==t and result[name]['points'][0]==s
        shot=weapon(b,actual,s,t)
        if progress and name==('open' if entry['link'] else 'first'):
            from viewer import markers
            progress(local.plain(dict(type='ready',seed=seed,design=[result[name]],units=markers(o),
                                     routes=profiles(actual_route,shot))))
        lines=solid_lines(b,o)
        entry['versions'][tags[index]]=dict(id=key,role=name,via=result[name],direct=actual_route,
                armed=through(b,actual,s,t,result['kind'],result['target']),
                fire=lines,attack=shot,digest=sha(actual.tobytes()),file=sha(path.read_bytes()),
                branches=crossing_routes(d,o,b,(entry['land'].get('crossing') or {}).get('span')))
    write(folder/(str(seed)+'.json'),entry)
    print(seed,d['p']['attempt'],result['kind'],entry['link'] and entry['link']['kind'],result['target'],
          [(v['role'],round(v['via']['cost']-v['direct']['cost'],2),v['via']['repeat'])for v in entry['versions'].values()],flush=True)
    return entry
def profiles(direct,shot):
    routes=[dict(direct,profile='intact',breaks=[])]
    if shot:routes.append(dict(shot,profile='rifle'))
    return routes

def publish(folder,rows):
    render(folder)
