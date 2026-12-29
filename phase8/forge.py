"""Build independent, paired campaigns and an offline catalogue. No game install writes."""
from experiment import *
from engine import file_for
from studio import TITLES,KINDS,THEMES
from populate import MODES
import argparse
def emit(folder,d,tag,items,m,variant):
    id=str(d['seed']) if tag=='new' else f"{d['seed']}-{tag}"
    dest=folder/(id+'.bfc');a=d['a'];theme=d['theme']
    if 'walk' in d['p'] and not replay(screen(d,items),d['p']['start'],d['p']['goal'],d['p']['walk']):
        raise ValueError('该布置挡住手绘路线，请调整布置编号。')
    create_file(dest,d['level'],theme,d['seed'],a,items,plan=d['p'])
    v=dict(id=id,kind=d['kind'],theme=theme,seed=d['seed'],edition=d['edition'],mode=d['mode'],baseline=d['key'],
        level=d['level'],codec_sha=sha(file_for(theme).read_bytes()),version=tag,objects=items,plan=d['p'],
        sha=sha(a.tobytes()),src=sha(dest.read_bytes()),paths=d['walks'],stats=variant['stats'],experiment=m,repairs=d['repairs'],original_sha=d['original_sha'])
    dump(dest.with_suffix('.scene.json'),v)
    return bf.Job(dest,1,name=id)
def catalogue(folder):
    meta=read(folder/'batch.json')
    entries=[read(folder/(str(n)+'.map.json')) for n in meta['seeds']]
    return dict(name=meta['name'],kind=meta.get('kind','auto'),entries=entries)
def save(folder,data,name,kind='auto',sketch=None,progress=None,output_root=HERE,*,encounters=None):
    folder.mkdir(parents=True,exist_ok=False)
    jobs=[];seeds=[]
    for d in data:
        seed=d['seed'];seeds.append(seed)
        items,m,extra=encounters(d,plan) if encounters else plan(d)
        if progress:
            from viewer import markers
            progress(plain(dict(type='ready',seed=seed,routes=d['walks'],design=d['p']['routes'],units=markers(items))))
        if m.get('original'):
            choices={'new':(d,items,'baseline')}
        else:
            choices={'a':(d,d['current'],'baseline'),'b':(d,items,'pacing')}
            if m.get('single'):del choices['a']
            if extra:choices['c']=extra
        changes=[]
        if extra:
            changes=[dict(type=a['type'],old=point(a),new=point(b),v=b['variation'])for a,b in zip(items,extra[1])if point(a)!=point(b) or a['variation']!=b['variation']]
            assert len(changes)==1
        row=dict(seed=seed,theme=d['theme'],title=TITLES[d['kind']],kind=d['kind'],edition=d['edition'],mode=d['mode'],base=d['key'],
                 events=m['events'],changes=m['changed'],extra=changes,repairs=d['repairs'],
                 sketch=d['p'].get('sketch'),design=d['p']['routes'],start=d['p']['start'],end=d['p']['goal'],views={})
        if d['p'].get('method'):row['surfacePlan']=d['p']['method']
        if 'structure' in d['p']:row['structure']=d['p']['structure']
        for tag,(grid,objs,label) in choices.items():
            variant=pack(grid,objs,m,label)
            job=emit(folder,grid,tag,objs,m,variant);jobs.append(job)
            variant['stem']=(folder.relative_to(output_root)/job.name).as_posix()
            row['views'][tag]=variant
        dump(folder/(str(seed)+'.map.json'),row)
        print(seed,'moves',len(m['changed']),'rests',len(m['events']),extra and extra[2],flush=True)
    if progress:progress(dict(type='render'))
    bf.render_many(jobs,folder)
    for job in jobs:
        v=read(folder/(job.name+'.scene.json'))
        audit_render(folder,v)
        if v.get("unity") is not None:assert all(n==a==b for n,a,b in v['unity']['types'].values())
    dump(folder/'batch.json',dict(seeds=seeds,name=name,kind=kind,sketch=sketch))
    return catalogue(folder)
