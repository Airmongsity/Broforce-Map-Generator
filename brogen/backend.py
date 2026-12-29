"""Stable workbench API. New planning strategies plug in here, not in the UI."""
import datetime
from collections import OrderedDict
from copy import deepcopy
from threading import Lock
import json
import os
import secrets
from contextlib import nullcontext
from pathlib import Path

import sys
from . import themes,encounters,remix,canvas,mission,structure,script_export
map_options=canvas.OPTIONS
desktop_mode=False
_plans=OrderedDict()
_plan_lock=Lock()

def _key(seed,kind,theme,variant,mode,sketch):
    return (root,structure.current_engine(),canvas.current(),seed,kind,theme,variant,mode,
            None if sketch is None else tuple(tuple(p) for p in sketch))

def _ready(args, plan):
    # Only hand off complete generation decisions. File names, export checks
    # and rendering always run for the new request. No entry for a remix.
    if desktop_mode and structure.enabled():
        payload=deepcopy(plan)
        with _plan_lock:
            k=_key(*args)
            _plans[k]=payload
            _plans.move_to_end(k)
            if len(_plans)>2:_plans.popitem(last=False)

def _take(*args):
    if desktop_mode and structure.enabled():
        with _plan_lock:return _plans.pop(_key(*args),None)
from .themes import THEMES
asset_root=Path(__file__).resolve().parents[1]/'phase11'
root=asset_root
if str(root) not in sys.path:sys.path.insert(0,str(root))
import batch as hills
import depth
import workshop as previous
from workshop import CAVE, MODES, validate, surface

theme_options=themes.VISIBLE
SECTION='section'
preferences=root/'preferences.json'
gallery='workshop.js'
scripts={'fieldwork.js','fieldwork.css'}
assets={**previous.assets,**{'phase9/'+s:previous.root/s for s in previous.scripts}}
mounts=[('',root,r'saved/[0-9a-f-]+/-?\d+(?:-[abc]|-depth)?(?:-v\d+)?\.(?:png|view\.png|bfc|json|scene\.json|input\.json)')]
plain=hills.local.plain
read=hills.read

def use_workspace(path):
    """Select writable user storage once at startup. Keep modules and UI assets fixed."""
    global root, preferences
    path=Path(path).resolve()
    (path/'saved').mkdir(parents=True,exist_ok=True)
    root=path
    preferences=root/'preferences.json'
    mounts[0]=('',root,mounts[0][2])

def section_group(folder):
    meta=read(folder/'series.json')
    entries=[]
    for seed in range(meta['seed'],meta['seed']+meta['count']):
        row=read(folder/f'{seed}.json')
        e=dict(engine=SECTION,link=row['link'],target=row['target'],objective=row['kind'])
        for tag,m in row['versions'].items():
            name=m['id']
            if name!=str(seed)+'-'+tag or tag not in ('a','b','c'):raise ValueError('山地版本编号无效。')
            base=folder/name
            if not base.with_suffix('.png').is_file():raise ValueError('山地渲染尚未完成。')
            stem=base.relative_to(root).as_posix()
            info=read(base.with_suffix('.input.json'))
            if info['sha']!=m['file'] or info['grid']!=m['digest']:raise ValueError('山地记录不匹配。')
            key='new' if m['role']=='open' or not row['link'] else m['role']
            e[key]=dict(engine=SECTION,kind=SECTION,seed=seed,theme=row['theme'],
                role=m['role'],tag=tag,title='山地通路',edition=row.get('edition',0),mode=row.get('mode','standard'),
                terrain=m['digest'],png=stem+'.png',file=stem+'.bfc',data=(folder/f'{seed}.json').relative_to(root).as_posix(),
                objects=info['objects'],lanes=m['fire'],design=[m['via']],armedVia=m.get('armed'),
                span=(row.get('land',{}).get('crossing') or {}).get('span'),branches=m.get('branches'),
                routes=hills.profiles(m['direct'],m.get('attack')))
        arch=row.get('land',{}).get('architecture',{})
        if 'materials' in row.get('land',{}):
            for view in e.values():
                if isinstance(view,dict) and 'file' in view:
                    view['structure']=row['land']['materials']
        if arch.get('span') or arch.get('trusses'):
            for view in list(e.values()):
                if not isinstance(view,dict) or 'file' not in view:continue
                if arch.get('span'):view['pairedSpan']=view['span']
                if arch.get('trusses'):view['trusses']=arch['trusses']
        e['created']=surface.legacy.created(root/e['new']['file'])
        entries.append(e)
    return dict(name=folder.name,kind=SECTION,entries=entries)

def describe(group,settings):
    # Record the selected weather separately from what the campaign actually uses.
    for entry in group['entries']:
        for v in entry.values():
            if not isinstance(v,dict) or not v.get('file'):continue
            v.update(w=settings['w'],h=settings['h'],weather=settings['weather'],
                     event=settings.get('events',{}).get(v['file'],dict(mode='off',status='off',reason='')),
                     mission=settings.get('mission',{}).get(v['file']),
                     actualWeather=settings['actual'].get(v['file']))
            if v.get('routes'):
                pts=v['routes'][0]['points']
                v.update(start=pts[0],goal=pts[-1])
    return group

def catalog(live=False):
    groups=[]
    folders=[]
    if live:folders.extend(sorted((root/'saved').glob('*'),reverse=True))
    for folder in folders:
        try:
            if (folder/'remix.json').exists():group=remix.load(folder)
            elif (folder/'series.json').exists():group=section_group(folder)
            elif (folder/'depth.json').exists():group=depth.group(root,folder)
            elif (folder/'report.json').exists():group=previous.cave_group(folder,root)
            elif (folder/'batch.json').exists():group=surface.adapt(surface.forge.catalogue(folder),root)
            else:continue
            if (folder/'canvas.json').exists():groups.append(describe(group,read(folder/'canvas.json')))
            elif not folder.name.endswith('-f'):
                groups.append(describe(group,dict(w=100,h=60,weather='auto',actual={})))
        except (OSError,ValueError,KeyError,IndexError,TypeError,AssertionError) as ex:
            print('忽略不完整的记录',folder.name,type(ex).__name__,flush=True)
    return groups

def check_kind(kind,sketch):
    if kind==SECTION and sketch is not None:raise ValueError('山地通路自动规划，请换用其他结构画路线。')

def surface_plan(seed,kind,theme,variant,mode,sketch,emit=None):
    geometry=themes.base(theme)
    draft_mode='scenery' if theme=='Hell' else mode
    if sketch is not None:
        d=previous.openair.build(seed,kind,geometry,variant,draft_mode,sketch,emit,landscape=theme)
    else:
        d=surface.base(seed,geometry,kind,variant,draft_mode,progress=emit,landscape=theme)
    if theme=='Hell':d.update(key='hell',mode=mode)
    return themes.style(d,theme)

def _surface_roster(d,ordinary):
    # Decide before any pacing experiment can change the roster or reserve
    # space for a second version. Preview and export share this exact pass.
    if desktop_mode:
        items=encounters.surface_original(d)
        meta,extra=dict(events=[],changed=[],original=True),None
    else:
        items,meta,extra=encounters.surface_plan(d,ordinary)
    surface.verify(d,items)
    return items,meta,extra

def surface_preview(seed,kind,theme,variant,mode,sketch):
    d=surface_plan(seed,kind,theme,variant,mode,sketch)
    _ready((seed,kind,theme,variant,mode,sketch),d)
    items,_,_=_surface_roster(d,surface.forge.plan)
    data=surface.overview(seed,d['kind'],d['a'],d['p'])
    data.update(mission=mission.check(d['a'],d['p'],items,theme),routes=d['walks'],units=surface.legacy.markers(items))
    if sketch is not None:
        data.update(waypoints=d['p']['waypoints'],legs=previous.make.excavation(d['p']))
    return remix.remember(data,d['a'],theme,kind,sketch)

def surface_save(folder,seed,count,kind,theme,variant,mode,sketch,emit):
    data=(_take(i,kind,theme,variant,mode,sketch) or surface_plan(i,kind,theme,variant,mode,sketch,emit) for i in range(seed,seed+count))
    name=theme_options[theme]['label']+' · '+str(seed)+(f' – {seed+count-1}' if count>1 else '')+(f'  /  {variant}' if variant else '')
    group=surface.forge.save(folder,data,name,kind,sketch,emit,output_root=root,encounters=_surface_roster)
    return surface.adapt(group,root)

def _architecture(theme):return 'truss'

def section_preview(seed,kind,theme,variant,mode,sketch):
    prepared=hills.plan(seed,theme,mode,variant,architecture=_architecture(theme))
    d,units,result,versions,_,entry=prepared
    _ready((seed,kind,theme,variant,mode,sketch),prepared)
    index=int(bool(entry['link']))
    role,a=versions[index]
    s,t=entry['start'],entry['goal']
    shot=hills.weapon(hills.screen(d,units,a),a,s,t)
    data=hills.local.overview(seed,kind,a,dict(d['p'],routes=[result[role]]))
    data.update(mission=mission.check(a,d['p'],units,theme),actualWeather=canvas.resolve_weather(theme,d.get('environment')),routes=hills.profiles(result['direct'][index],shot),units=surface.legacy.markers(units))
    data['span']=(entry['land'].get('crossing') or {}).get('span')
    if 'materials' in entry['land']:data['structure']=entry['land']['materials']
    if d['p'].get('trusses'):data['trusses']=d['p']['trusses']
    if d['p'].get('pairedSpan'):
        data.update(pairedSpan=data['span'],branches=hills.crossing_routes(d,units,hills.screen(d,units,a),data['span']))
    return remix.remember(data,a,theme,kind,sketch)

def section_save(folder,seed,count,kind,theme,variant,mode,sketch,emit):
    folder.mkdir(exist_ok=False,parents=True)
    brief=_architecture(theme)
    rows=[hills.one(i,theme,folder,mode=mode,edition=variant,progress=emit,architecture=brief,
                    selected_only=desktop_mode,prepared=_take(i,kind,theme,variant,mode,sketch)) for i in range(seed,seed+count)]
    if emit:emit(dict(type='render'))
    hills.publish(folder,rows)
    series=dict(seed=seed,theme=theme,count=count,mode=mode,edition=variant)
    if brief:series['architecture']=brief
    hills.write(folder/'series.json',series)
    return section_group(folder)

def cave_preview(seed,kind,theme,variant,mode,sketch):
    prepared=depth.generate(seed,sketch,variant,mode,theme=theme)
    d,units,_,decorated,extra,windows,data=prepared
    _ready((seed,kind,theme,variant,mode,sketch),prepared)
    # The shelf selects the parallax variant when available. A preview ticket
    # must commit to that same background and the objects behind its windows.
    anchors=[o for o in units+(extra if windows else []) if o['type'] in depth.HIDE]
    return remix.remember(data,decorated if windows else d['a'],theme,kind,sketch,anchors=anchors)

def cave_save(folder,seed,count,kind,theme,variant,mode,sketch,emit):
    depth.save(folder,seed,count,sketch,variant,mode,emit,theme=theme,selected_only=desktop_mode,
               prepared=lambda i:_take(i,kind,theme,variant,mode,sketch))
    return depth.group(root,folder)

# A single registry handles previews and exports. File codecs for historical
# batches remain independent of which planner is active for new requests.
PLANNERS={k:(surface_preview,surface_save) for k in ('auto',*surface.KINDS)}
PLANNERS.update({CAVE:(cave_preview,cave_save),SECTION:(section_preview,section_save)})
KINDS=tuple(k for k in PLANNERS if k!='auto')

def strategy(kind,theme,sketch):
    if theme not in THEMES or kind not in PLANNERS:raise ValueError('未知主题或地图结构。')
    check_kind(kind,sketch)
    return PLANNERS[kind]

def preview(seed,kind,theme,variant,mode,sketch=None,*,source=None,width=100,height=60,weather='auto',event_mode='off'):
    script_export.validate(event_mode)
    with canvas.request(width,height,weather) as spec, (structure.session() if source is None else nullcontext()):
        validate(sketch)
        plan,_=strategy(kind,theme,sketch)
        data=remix.build(source,seed,kind,theme,variant,mode,sketch) if source is not None else plan(seed,kind,theme,variant,mode,sketch)
        data.update(spec.describe())
        data.setdefault('actualWeather',canvas.resolve_weather(theme))
        if data.get('routes'):
            pts=data['routes'][0]['points']
            data.update(start=pts[0],goal=pts[-1])
        return data

def create(seed,count,kind,theme,variant,mode,sketch=None,emit=None,*,source=None,width=100,height=60,weather='auto',event_mode='off'):
    with canvas.request(width,height,weather) as spec, script_export.request(event_mode), (structure.session() if source is None else nullcontext()):
        validate(sketch)
        def progress(event):
            if event.get('type') in ('ready','preview'):event.update(spec.describe())
            emit(event)
        return _create(seed,count,kind,theme,variant,mode,sketch,progress if emit else None,source,spec)

def _create(seed,count,kind,theme,variant,mode,sketch,emit,source,spec):
    _,save=strategy(kind,theme,sketch)
    name=datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)+'-f'
    folder=root/'saved'/name
    if source is not None:
        if count!=1:raise ValueError('同图换布置只能处理一张地图。')
        group=remix.build(source,seed,kind,theme,variant,mode,sketch,folder,emit)
    else:group=save(folder,seed,count,kind,theme,variant,mode,sketch,emit)
    actual={};reports={};events={};scripts={}
    views={v['file']:v for e in group['entries'] for v in e.values() if isinstance(v,dict) and v.get('file')}
    if not views:raise ValueError('没有可读回的导出地图。')
    for name,v in views.items():
        file=root/name
        m,=hills.bfc.levels(hills.bfc.load(file))
        if (int(m.get('Width')),int(m.get('Height')))!=canvas.size():raise ValueError('导出尺寸与设置不符。')
        if m.findtext('onlyTriggersCanWinLevel')!='false':raise ValueError('导出战役的终点模式不符。')
        events[name]=script_export.verify(file,m)
        if script_export.enabled():
            from . import event_codec
            scripts.setdefault(v['data'],{})[file.stem]=dict(
                events[name], triggers=event_codec.read(m))
        if m.findtext('heroSpawnMode')!=mission.SPAWN_MODE:raise ValueError('出生模式错误。')
        pts=v['routes'][0]['points']
        items=[(z.findtext('type'),int(z.findtext('variation')),int(z.findtext('position/c')),int(z.findtext('position/r'))) for z in m.find('DoodadList')]
        reports[name]=mission.check(hills.extract(file),dict(start=pts[0],goal=pts[-1]),items,theme)
        actual[name]=m.findtext('weatherType')
        if spec.weather!='auto' and m.findtext('weatherType')!=spec.weather:raise ValueError('导出天气与设置不符。')
    # A section may share a single downloadable record across several BFCs.
    # Keep native triggers distinct from combat pacing annotations.
    for record,versions in scripts.items():
        path=(root/record).resolve()
        if not path.is_relative_to(folder.resolve()) or path.suffix!='.json':
            raise ValueError('导出记录路径无效。')
        hills.write(path,dict(read(path),scripts=versions))
    settings=dict(spec.describe(),actual=actual,mission=reports,events=events)
    hills.write(folder/'canvas.json',settings)
    return describe(group,settings)
