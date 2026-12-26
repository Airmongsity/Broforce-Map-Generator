"""Shared cave pass. Reuse the cave planner, full render and camera conventions."""
import batch as hills
import workshop as legacy
from travel import clamp, variant
from cave_layout import decorate
from brogen import themes,encounters

make=legacy.make
HIDE={'ScaffoldingBackground','CaveParallax1','CaveParallax2','CaveParallax3'}

def generate(seed,points,edition,mode,emit=None,*,theme="Jungle",archive=False):
    d,units,stats=make.create(seed,points,themes.base(theme),edition,landscape=theme,mode='scenery' if theme=='Hell' else mode,progress=emit)
    if theme=='Hell':d.update(mode=mode,key='hell')
    a,p=d['a'],d['p']
    b,extra,windows=decorate(a,p['walk']['points'],seed&0xffffffff)
    d=themes.style(d,theme,roster=units)
    units=themes.props(units,theme,a,seed)
    a=d['a']
    b=themes.materialize(b,theme)
    if not archive:encounters.specialize(d,[units],[b])
    units=units+make.supports(a,units,seed)
    if not archive:units=units+encounters.extend(d,units,alternatives=[b])
    assert (a[0]==b[0]).all()
    data=make.overview(seed,legacy.CAVE,a,p)
    from brogen import mission
    data.update(mission=mission.check(a,p,units,theme),routes=d['walks'],units=legacy.surface.legacy.markers(units),windows=windows,**legacy.route_data(p))
    if emit:
        emit(make.plain(dict(data,type='ready')))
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

def save(folder,seed,count,sketch,edition,mode,emit,*,theme="Jungle"):
    folder.mkdir(parents=True,exist_ok=False)
    jobs=[];scenes=[];entries=[]
    for n in range(seed,seed+count):
        d,units,stats,b,extra,windows,_=generate(n,sketch,edition,mode,emit,theme=theme)
        a,p=d['a'],d['p']
        level=themes.template(theme,a)
        stem=str(n)
        source=folder/(stem+'.bfc')
        make.create_file(source,level,theme,n,a,units,underground=True)
        def register(path,grid,items):
            make.check_file(path,grid,items,camera="MapExtents")
            rec=dict(id=path.stem,theme=theme,seed=n,mode=mode,edition=edition,level=level,plan=p,
                     paths=d['walks'],objects=make.plain(items),sha=make.sha(grid.tobytes()),
                     src=make.sha(path.read_bytes()),codec_sha=make.sha(make.file_for(theme).read_bytes()),
                     events=stats['events'],windows=windows if path!=source else [])
            make.dump(path.with_suffix('.scene.json'),rec)
            jobs.append(hills.bf.Job(path,1,name=path.stem))
            scenes.append(path)
        register(source,a,units)
        info=dict(seed=n,frames=[])
        if windows:
            path=folder/(stem+'-depth.bfc')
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
                lanes=make.solid_lines(block,units),routes=v['paths'],windows=v['windows'],**legacy.route_data(p))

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
