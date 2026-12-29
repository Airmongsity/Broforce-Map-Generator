"""Re-staff a chosen final grid. Nothing downstream may write to either plane."""
from collections import OrderedDict
import secrets
import re
import numpy as np

_drafts=OrderedDict()
_FIELDS=('design','waypoints','legs','moves','windows')

def remember(data,a,theme,kind,sketch,*,anchors=()):
    from . import backend as api
    info=api.plain(data)
    token=secrets.token_hex(16)
    _drafts[token]=(dict(info,theme=theme,requested=kind,sketch=api.plain(sketch),
                         _anchors=api.plain(list(anchors))),a.copy())
    if len(_drafts)>32:_drafts.popitem(last=False)
    return dict(info,ticket=token)

def saved(source):
    from . import backend as api
    h=api.hills
    key=source.get('file')
    if not isinstance(key,str) or not key.endswith('.bfc'):raise ValueError('请先选中一张已保存的地图。')
    if hasattr(api,'library'):
        v,path=api.library.resolve(key)
    else:
        v=next((v for g in api.catalog(True) for e in g['entries'] for v in e.values()
                if isinstance(v,dict) and v.get('file')==key),None)
        for prefix,folder,pattern in api.mounts:
            if not key.startswith(prefix):continue
            name=key[len(prefix):]
            if not re.fullmatch(pattern,name):continue
            path=(folder/name).resolve()
            if path.is_relative_to(folder.resolve()) and path.is_file():break
        else:raise ValueError('此旧记录没有可读取的本地地图。')
    if not v or not v.get('terrain') or v['terrain']!=source.get('terrain'):
        raise ValueError('找不到对应的原图记录，请重新打开地图。')
    a=h.extract(path)
    m,=h.bfc.levels(h.bfc.load(path))
    if h.sha(a.tobytes())!=v['terrain'] or m.findtext('theme')!=v['theme']:
        raise ValueError('原图与记录不一致，已停止换布置。')
    # A depth window in the frozen background depends on its parallax backing.
    objects=[dict(type=z.findtext('type'),variation=int(z.findtext('variation')),
                  x=int(z.findtext('position/c')),y=int(z.findtext('position/r'))) for z in m.find('DoodadList')]
    route=next((r for r in v['routes'] if r['profile']=='intact'),None)
    if not route:raise ValueError('此记录没有可复核的无破坏路线。')
    s,t=route['points'][0],route['points'][-1]
    if [[z['x'],z['y']] for z in objects if z['type']=='SpawnPoint']!=[list(s)]:
        raise ValueError('存档的出生点与路线不一致。')
    anchors=[z for z in objects if z['type'] in api.depth.HIDE] if v['kind']==api.CAVE else []
    return dict(v,start=s,goal=t),a,anchors

def resolve(source,seed,kind,theme,sketch):
    from .canvas import size
    width,height=size()
    if 'ticket' in source:
        pair=_drafts.get(source['ticket'])
        if not pair:raise ValueError('原草稿已过期，请重新预览。')
        v,a=pair
        anchors=[dict(z) for z in v.get('_anchors',())]
    else:v,a,anchors=saved(source)
    # Drafts remember the menu choice. Files store the resolved structure.
    from studio import choose
    actual=lambda k:choose(seed) if k=='auto' else k
    if (v['seed'],actual(v.get('requested',v['kind'])),v['theme'],v.get('sketch'))!=(seed,actual(kind),theme,sketch) or a.shape!=(2,height,width):
        raise ValueError('原图与当前生成条件不同，无法保留地形。')
    return v,a,anchors

def place(v,a,anchors,edition,mode,*,route_seed=None,route_model='coupled'):
    from . import backend as api
    from section11 import staff
    h=api.hills
    seed,theme,kind=v['seed'],v['theme'],v['kind']
    s,t=tuple(v['start']),tuple(v['goal'])
    # Old site features use the neutral material vocabulary. This copy is
    # never used for output, collision validation or the final walk.
    lookup=np.arange(len(h.VOC),dtype=np.uint8)
    for src,dst in reversed(list(api.themes.PROFILES[theme]['tiles'].items())):
        lookup[h.VOC.index(dst)]=h.VOC.index(src)
    raw=lookup[a]
    paths=h.local.find_paths(raw,s,t)
    if not any(r['profile']=='intact' for r in paths):raise ValueError('原地形没有可独立复核的无破坏通路，未改动地图。')
    p=dict(start=s,goal=t,sketch=v.get('waypoints') or [s,t],routes=v['design'],finish=dict(gaps=[]))
    if v.get('pairedSpan'):p['pairedSpan']=v['pairedSpan']
    if v.get('trusses'):p['trusses']=v['trusses']
    protect=v['design'][0] if kind==api.CAVE or v.get('sketch') else None
    for attempt in range(4):
        number=(edition+attempt*1000003)&0x7fffffff
        base,crew=staff(raw,p,paths,seed,api.themes.base(theme),mode,number,theme,variant=number,kind=kind,protect=protect)
        try:
            deferred=[] if theme=='Hell' and kind==api.SECTION else None
            _,d,o=h.arrange_scene(base,crew,theme,fixed=a,anchors=anchors,route_seed=route_seed,route_model=route_model,
                                  deferred=deferred)
            if deferred:
                from .hell_art import finish
                d,o=finish(d,o,[('fixed',a)],deferred[0])
        except ValueError as exc:
            if '缺少可回放路线' in str(exc):continue
            raise
        lab=h.Lab(d,o)
        route=lab.ref.get(t)
        path=h.Walk(lab.b).solve(s,t)
        if not route or not path:continue
        if p.get('pairedSpan') and not all(h.crossing_routes(d,o,lab.b,p['pairedSpan']).values()):continue
        if protect and any((lab.b[0,y:y+2,x]!=a[0,y:y+2,x]).any() for x,y in protect['points']):continue
        h.local.verify(dict(d,paths=[path]),o)
        return d,o,lab,route,attempt
    raise ValueError('换布置后无法保留原路线，请换一个布置编号。原图已保留。')

def build(source,seed,kind,theme,edition,mode,sketch,folder=None,emit=None):
    from . import backend as api
    h=api.hills
    v,a,anchors=resolve(source,seed,kind,theme,sketch)
    kind=v['kind']
    a=a.view()
    a.flags.writeable=False
    try:
        seed_choice=source.get('routeSeed')
        if seed_choice is not None and (type(seed_choice)is not int or not 0<=seed_choice<2**31):
            raise ValueError('路线种子范围 0–2147483647')
        model=source.get('routeModel','coupled')
        if model not in ('coupled','contact','acquisition') or ('routeModel' in source and seed_choice is None):
            raise ValueError('路线模型需指定路线种子，支持 coupled、acquisition 和 contact')
        d,o,lab,route,attempt=place(v,a,anchors,edition,mode,route_seed=seed_choice,route_model=model)
    except AssertionError as exc:
        raise ValueError('当前布置未通过原地形的物件或路线检查，请换一个编号。原图已保留。') from exc
    shot=h.weapon(lab.b,a,lab.s,lab.t)
    routes=h.profiles(route,shot)
    extra={k:v[k] for k in _FIELDS if k in v}
    if seed_choice is not None:extra.update(routeSeed=seed_choice,guidance=d['guidance'])
    if 'routeModel' in source:extra['routeModel']=model
    if kind==api.SECTION:
        extra.update(design=[route],span=v.get('span'),branches=h.crossing_routes(d,o,lab.b,v.get('span')))
        if v.get('pairedSpan'):extra['pairedSpan']=v['pairedSpan']
        if v.get('trusses'):extra['trusses']=v['trusses']
    data=h.local.overview(seed,kind,a,d['p'])
    from . import mission,canvas
    data.update(mission=mission.check(a,d['p'],o,theme),actualWeather=canvas.resolve_weather(theme,d.get('environment')),routes=routes,units=api.surface.legacy.markers(o),**extra)
    if folder is None:return api.plain(data)
    if emit:emit(api.plain(data))
    folder.mkdir(exist_ok=False,parents=True)
    path=folder/f'{seed}.bfc'
    h.local.create_file(path,d['level'],theme,seed,a,o,underground=kind==api.CAVE,environment=d.get('environment'),plan=d['p'])
    actual,b=h.readback(path,d,o,route,route,'none',lab.t)
    if not np.array_equal(actual,a):raise ValueError('导出地形不一致，已取消保存。')
    if emit:emit(dict(type='render'))
    h.write(path.with_suffix('.input.json'),dict(sha=h.sha(path.read_bytes()),goal=list(lab.t)))
    h.render(folder)
    stem=path.relative_to(api.root).with_suffix('').as_posix()
    engine=kind if kind in (api.SECTION,api.CAVE) else 'fixed'
    view=dict(engine=engine,kind=kind,w=a.shape[2],h=a.shape[1],theme=theme,mode=mode,edition=edition,
              seed=seed,title='同图换布置',role='fixed',tag='r',terrain=h.sha(a.tobytes()),sketch=sketch,
              png=stem+'.png',file=stem+'.bfc',data=stem+'.scene.json',objects=o,
              lanes=h.solid_lines(b,o),routes=routes,armedVia=shot,**extra)
    h.write(path.with_suffix('.scene.json'),dict(view=view,sha=h.sha(path.read_bytes()),
            source=source.get('file','draft'),attempt=attempt))
    h.write(folder/'remix.json',dict(seed=seed))
    return load(folder)

def load(folder):
    from . import backend as api
    h=api.hills
    seed=int(h.read(folder/'remix.json')['seed'])
    path=folder/f'{seed}.bfc'
    row=h.read(path.with_suffix('.scene.json'))
    v=row['view']
    if v['file']!=path.relative_to(api.root).as_posix() or row['sha']!=h.sha(path.read_bytes()) or not path.with_suffix('.png').is_file():
        raise ValueError('同图换布置存档不完整。')
    e=dict(engine=v['engine'],created=api.surface.legacy.created(path),new=v,link=None,
           objective='none',target=v['routes'][0]['points'][-1])
    return dict(name=folder.name,kind=v['kind'],entries=[e])
