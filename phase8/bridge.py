"""Phase 8 adapter. The lab keeps its own map/scene schema and research UI."""
import datetime,json,secrets
from functools import lru_cache
import numpy as np
import forge
import viewer as legacy
from campaign import VOC,bfc
from forge import (HERE,SEVEN,THEMES,KINDS,base,arrange,verify,solid_lines,overview,plain,
                   read,screen,sha)
from sketch import validate

root=HERE
MODES=('standard','quiet','busy')
preferences=root/'preferences.json'
gallery='workshop.js'
scripts={'pacing.js','pacing.css'}
@lru_cache(maxsize=128)
def geometry(path,stamp,scene_stamp,decorations=(),packed=False):
    # Existing lab exports predate the workbench. Recover the exact overlay from
    # the exported BFC, not from a possibly newer terrain generator.
    level,=bfc.levels(bfc.load(path))
    a=np.asarray([[[VOC.index(node.text) for node in col] for col in level.find(k)]
                  for k in ('Foreground','Background')],dtype=np.uint8).transpose(0,2,1)
    v=read(path.with_suffix('.scene.json'))
    if sha(a.tobytes())!=v['sha']:raise ValueError('地图和记录中的地形不一致。')
    # Keep overlay indices stable when decoration is added after pathfinding.
    b=screen(dict(a=a,p=v['plan']),[o for o in v['objects'] if o['type'] not in decorations])
    # Packed A/B/C views contain actors only. A full scene has decorations
    # before those actors, so its indices cannot address the packed list.
    shown=[o for o in v['objects'] if forge.actor(o)] if packed else v['objects']
    return v['sha'],solid_lines(b,shown)

def adapt(group,root=HERE):
    entries=[]
    for row in group['entries']:
        e=dict(engine='pacing',repairs=row.get('repairs',[]),events=row['events'],changes=row['changes'],extra=row['extra'])
        views=dict(row['views'])
        if row.get('archive'):views['t']=row['archive']
        for key,v in views.items():
            stem=v['stem']
            path=(root/(stem+'.bfc')).resolve()
            if not path.is_relative_to(root) or not path.with_suffix('.png').is_file():
                raise ValueError('预览文件不完整。')
            terrain,lanes=geometry(path,path.stat().st_mtime_ns,path.with_suffix('.scene.json').stat().st_mtime_ns,packed=True)
            data={k:row[k] for k in ('seed','kind','theme','mode','edition','title','design')}
            if 'surfacePlan' in row:data['surfacePlan']=row['surfacePlan']
            if 'structure' in row:data['structure']=row['structure']
            data.update(engine='pacing',sketch=row.get('sketch'),tag=v['tag'],terrain=terrain,
                        png=stem+'.png',file=stem+'.bfc',data=stem+'.scene.json',
                        routes=v['walks'],stats=v['stats'],mech=v['mech'],objects=v['objs'],lanes=lanes)
            e['new' if key=='b' else key]=data
        e['created']=legacy.created(root/e['new']['file'])
        entries.append(e)
    return dict(name=group['name'],kind=group.get('kind','auto'),entries=entries)
