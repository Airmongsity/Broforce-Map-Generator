"""Phase 9 workbench adapter. Import local first so the Phase 8 libraries are available."""
import datetime
import json
import secrets

import make
import openair
import bridge as surface
from local import ROOT as root, read, dump, plain, overview
from bridge import THEMES, MODES, validate

CAVE='underground'
KINDS=(*surface.KINDS,CAVE)
preferences=root/'preferences.json'
gallery='workshop.js'
scripts={'underground.js','underground.css'}
assets={'phase8/'+name:surface.root/name for name in surface.scripts}
def route_data(plan):
    walk=plan['walk']
    return dict(waypoints=plan['waypoints'],
                legs=make.excavation(plan),
                design=[dict(name='逐点通行',points=walk['points'])],
                moves=dict(make.Counter(t for t,j in walk['actions'])))

def cave_view(folder,seed,root=root):
    path=folder/(str(int(seed))+'.bfc')
    stem=path.with_suffix('').relative_to(root).as_posix()
    scene=path.with_suffix('.scene.json')
    if not path.with_suffix('.png').is_file():raise ValueError('预览图缺失。')
    v=read(scene)
    terrain,lanes=surface.geometry(path,path.stat().st_mtime_ns,scene.stat().st_mtime_ns,('ScaffoldingBackground',))
    p=v['plan']
    return dict(engine=CAVE,kind=CAVE,theme=v['theme'],mode=v.get('mode','standard'),
                seed=v['seed'],edition=v['edition'],title='纯地下图',terrain=terrain,
                sketch=p['waypoints'] if p['source']=='sketch' else None,
                png=stem+'.png',file=stem+'.bfc',data=stem+'.scene.json',
                routes=v['paths'],objects=v['objects'],lanes=lanes,**route_data(p))

def cave_group(folder,root=root):
    entries=[]
    for r in read(folder/'report.json'):
        v=cave_view(folder,r['seed'],root)
        entries.append(dict(engine=CAVE,new=v,created=surface.legacy.created(root/v['file'])))
    return dict(name=folder.name,kind=CAVE,entries=entries)
