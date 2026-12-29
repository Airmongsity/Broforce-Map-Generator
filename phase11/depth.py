"""Shared cave pass. Reuse the cave planner, full render and camera conventions."""
import numpy as np
from scipy.ndimage import binary_dilation
import batch as hills
import workshop as legacy
from travel import clamp, variant
from cave_layout import decorate
from brogen import themes,encounters,mission,structure

make=legacy.make
HIDE={'ScaffoldingBackground','CaveParallax1','CaveParallax2','CaveParallax3'}

class _InvalidMission(ValueError):
    """Distinguish a rejected final mission from caller or inference errors."""

def _proposal(a,p,seed,theme):
    """Keep the excavated strokes even if a faster walk bypasses a corner."""
    # Include each end of a slab where it meets the rock face.
    fixed=binary_dilation(np.isin(a[0],(2,9)),structure=np.ones((1,3),bool))&(a[0]!=0)
    for x,y in make.walk(make.excavation(p)):fixed[y:y+2,x]=True
    for x,y in p['waypoints']:fixed[y-1:y+2,x]=True
    for x,y in mission.envelope(fixed.shape,p['goal'],theme)[0]:fixed[y,x]=True
    grid,meta=structure.propose(a.copy(),dict(p,_fixed=fixed),seed,theme,legacy.CAVE)
    if meta is None:return a,p
    if meta['state']!='neural':return a,dict(p,structure=meta)
    def reject(reason):
        return a,dict(p,structure=dict(state='original',reason=reason))
    if (grid.shape!=a.shape or grid.dtype!=a.dtype or grid.max()>=len(hills.VOC)
            or not np.array_equal(grid[:,fixed],a[:,fixed])
            or not np.array_equal(grid[0]==4,a[0]==4)
            or np.any((a[0]==0)&(grid[0]!=0))
            or np.any(np.isin(grid[0],(0,4))&(grid[1]==0))):
        return reject('cave-clearance')
    grid,meta=structure.select_regions(a,grid,meta,underground=True)
    if not (meta['foreground'] or meta['back']):return reject('no cave changes')
    walk=make.ordered(grid,p['waypoints']) or p['walk']
    if not make.replay(grid,p['start'],p['goal'],walk):return reject('cave-waypoints')
    return grid,dict(p,walk=walk,routes=[dict(p['routes'][0],points=walk['points'])],structure=meta)

def generate(seed,points,edition,mode,emit=None,*,theme="Jungle",archive=False):
    original=None
    pending=[]
    def section(n,requested):
        nonlocal original
        a,p=make.generate_section(n,requested,theme=theme)
        if archive or not structure.enabled():return a,p
        p['source']='automatic' if points is None else 'sketch'
        grid,plan=_proposal(a,p,n,theme)
        if plan.get('structure',{}).get('state')=='neural':original=(a,p)
        return grid,plan
    def build(planner,progress):
        scene=make.create(seed,points,themes.base(theme),edition,section=planner,landscape=theme,
                          mode='scenery' if theme=='Hell' else mode,progress=progress)
        return _finish(*scene,seed,theme,mode,archive)
    # A rejected trial must not publish even a transient preview or leave
    # its actors, movement proof or window choices on the original grid.
    def preview(event):
        if original is None:emit(event)
        else:pending.append(event)
    try:
        result=build(section,preview if emit else None)
    except (AssertionError,_InvalidMission) as exc:
        if original is None:raise
        a,p=original
        p['structure']=dict(state='original',reason='cave-mission' if isinstance(exc,_InvalidMission) else 'cave-placement')
        pending.clear()
        result=build(lambda n,requested:(a,p),emit)
    if emit:
        for event in pending:emit(event)
        emit(dict(result[-1],type='ready'))
    return result

def _finish(d,units,stats,seed,theme,mode,archive):
    if theme=='Hell':d.update(mode=mode,key='hell')
    a,p=d['a'],d['p']
    trial=p.get('structure',{}).get('state')=='neural'
    # Rear windows can only occupy unclaimed wall. Give the decorator the
    # door footprints as occupied cells and take just its background plane.
    window_space=a
    if trial:
        window_space=a.copy()
        for o in units:
            if o['type']=='MookDoor':
                for x,y in make.cells(o):window_space[0,y,x]=2
    b,extra,windows=decorate(window_space,p['walk']['points'],seed&0xffffffff)
    if trial:b=np.stack((a[0],b[1]))
    d=themes.style(d,theme,roster=units)
    units=themes.props(units,theme,a,seed)
    a=d['a']
    b=themes.materialize(b,theme)
    if not archive:encounters.specialize(d,[units],[b])
    supports=make.supports(a,units,seed)
    units=units+supports
    if not archive:units=units+encounters.extend(d,units,alternatives=[b])
    assert (a[0]==b[0]).all()
    data=make.overview(seed,legacy.CAVE,a,p)
    if trial:
        d.update(current=units,b=make.screen(d,units),items=d['items']+supports,
                 stats=dict(d['stats'],mooks=sum(o['type'] in ('Mook','HellEnemy') for o in units)))
        d['walks']=make.find_paths(d['b'],p['start'],p['goal'])
        assert any(r['profile']=='intact' for r in d['walks'])
        for grid in (a,b):
            make.verify(dict(d,a=grid,paths=d['paths']+d['walks']),units)
    try:
        report=mission.check(a,p,units,theme)
    except ValueError as exc:
        if not trial:raise
        raise _InvalidMission(str(exc)) from exc
    # Population runs on a neutral palette. The final theme determines the
    # extraction method, including Hell's portal instead of a helicopter.
    if 'structure' in p:p['mission']=report
    data.update(mission=report,routes=d['walks'],units=legacy.surface.legacy.markers(units),windows=windows,**legacy.route_data(p))
    return d,units,stats,b,extra,windows,make.plain(data)

def preview(seed,points,edition,mode,*,theme="Jungle"):
    return generate(seed,points,edition,mode,theme=theme)[-1]

def shot(folder,key):
    meta=make.read(folder/(key+'.json'))
    assert meta['view_doodads'] in ('native','symbols') and not meta['unity_errors']
    assert (folder/(key+'.view.png')).is_file()
    return dict(center=meta['center'],file=key+'.view.png')

def cameras(jobs,path,old,windows,route,single):
    """Keep interactive runs short. The research tool still sweeps every camera."""
    frames=[]
    seen={}
    def queue(src,xy):
        key=(src,xy)
        if key not in seen:
            name=path.stem+'-v'+str(len(seen))
            jobs.append(hills.bf.Job(src,1,name=name,full=False,center=xy))
            seen[key]=name
        return seen[key]
    for win in windows:
        x,y=win['x'],win['y']
        center=clamp(x,y)
        row=dict(main=queue(path,center))
        if single:
            row['before']=queue(old,center)
            near=min(range(len(route)),key=lambda i:(route[i][0]-x)**2+4*(route[i][1]+1-y)**2)
            stops=[route[min(len(route)-1,max(0,near+i))] for i in (-6,0,6)]
            row['along']=list(dict.fromkeys(queue(path,clamp(u,v+1)) for u,v in stops))
        frames.append(row)
    return frames

def capture(folder,names):
    frames=[]
    for row in names:
        frames.append({k:[shot(folder,s) for s in (seq if isinstance(seq,list) else [seq])]
                       for k,seq in row.items() if k in ('main','before','along','sweep','bare')})
    return frames

def save(folder,seed,count,sketch,edition,mode,emit,*,theme="Jungle",selected_only=False,prepared=None):
    folder.mkdir(parents=True,exist_ok=False)
    jobs=[];scenes=[];entries=[]
    for n in range(seed,seed+count):
        previous=prepared(n) if prepared else None
        d,units,stats,b,extra,windows,data=previous or generate(n,sketch,edition,mode,emit,theme=theme)
        if previous and emit:emit(dict(data,type='ready'))
        a,p=d['a'],d['p']
        level=themes.template(theme,a)
        stem=str(n)
        source=folder/(stem+'.bfc')
        if selected_only and windows:
            a,units=b,units+extra
        make.create_file(source,level,theme,n,a,units,underground=True,plan=p)
        def register(path,grid,items):
            make.check_file(path,grid,items,camera="MapExtents")
            rec=dict(id=path.stem,theme=theme,seed=n,mode=mode,edition=edition,level=level,plan=p,
                     paths=d['walks'],objects=make.plain(items),sha=make.sha(grid.tobytes()),
                     src=make.sha(path.read_bytes()),codec_sha=make.sha(make.file_for(theme).read_bytes()),
                     events=stats['events'],windows=windows if selected_only or path!=source else [])
            make.dump(path.with_suffix('.scene.json'),rec)
            jobs.append(hills.bf.Job(path,1,name=path.stem))
            scenes.append(path)
        register(source,a,units)
        info=dict(seed=n,frames=[])
        if windows and not selected_only:
            path=folder/(stem+'-depth.bfc')
            from brogen import script_export
            if script_export.enabled():
                make.create_file(path,level,theme,n,b,units+extra,underground=True,plan=p)
            else:
                variant(source,path,b,extra)
            register(path,b,units+extra)
            info['frames']=cameras(jobs,path,source,windows,p['walk']['points'],count==1)
        entries.append(info)
    if emit:emit(dict(type='render'))
    hills.bf.render_many(jobs,folder)
    for path in scenes:
        meta=make.read(path.with_suffix('.scene.json'))
        make.audit_render(folder,meta)
        if meta.get("unity") is not None:assert all(a==b==c for a,b,c in meta['unity']['types'].values())
    for item in entries:
        item['frames']=capture(folder,item['frames'])
    make.dump(folder/'depth.json',dict(kind=legacy.CAVE,theme=theme,rows=entries,sketch=sketch,mode=mode,edition=edition))

def view(root,path,v):
    """Use the exported foreground and final actors for firing lines."""
    stem=path.relative_to(root).with_suffix('').as_posix()
    a=hills.extract(path)
    if not path.with_suffix('.png').is_file() or make.sha(path.read_bytes())!=v['src'] or make.sha(a.tobytes())!=v['sha']:
        raise ValueError('地下图的文件与记录不一致。')
    p=v['plan']
    units=[u for u in v['objects'] if u['type'] not in HIDE]
    block=make.screen(dict(a=a,p=p),units)
    return dict(engine=legacy.CAVE,kind=legacy.CAVE,w=a.shape[2],h=a.shape[1],theme=v['theme'],mode=v['mode'],edition=v['edition'],
                seed=v['seed'],title='纯地下图',terrain=v['sha'],sketch=p['waypoints'] if p['source']=='sketch' else None,
                png=stem+'.png',file=stem+'.bfc',data=stem+'.scene.json',objects=units,
                lanes=make.solid_lines(block,units),routes=v['paths'],windows=v['windows'],
                **({'structure':p['structure']} if 'structure' in p else {}),**legacy.route_data(p))

def pair(root,source,result,frames,load):
    base=load(source)
    new=load(result) if frames else base
    created=legacy.surface.legacy.created(root/new['file'])
    for row in frames:
        for group in row.values():
            for f in group:f['file']=(result.parent.relative_to(root)/f['file']).as_posix()
    return dict(engine=legacy.CAVE,depth=True,created=created,new=new,control=base if frames else None,frames=frames)

def group(root,folder):
    rows=make.read(folder/'depth.json')['rows']
    entries=[]
    for item in rows:
        k=str(item['seed'])
        entries.append(pair(root,folder/(k+'.bfc'),folder/(k+'-depth.bfc'),item['frames'],
                        lambda path:view(root,path,make.read(path.with_suffix('.scene.json')))))
    return dict(name=folder.name,kind=legacy.CAVE,entries=entries)
