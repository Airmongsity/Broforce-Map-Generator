"""Terrain generation and portable campaign adapter."""
from pathlib import Path
import os,sys,hashlib,json,importlib,time,functools
import numpy as np
P=Path(__file__).resolve().parent
LAB=P.parent
import portable_bfc as bfc, portable_render as bf
from pathfinder import find_paths,replay
def read(f):return json.loads(f.read_text(encoding='utf8'))
def default(v):
    if isinstance(v,np.ndarray):return v.tolist()
    if isinstance(v,np.generic):return v.item()
    raise TypeError(str(type(v)))
def dump(f,v):
    tmp=f.with_suffix('.tmp')
    tmp.write_text(json.dumps(v,default=default,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    tmp.replace(f)
def sha(b):return hashlib.sha256(b).hexdigest()
VOC=read(LAB/'data'/'tiles.json')
assert set(VOC)==set(bfc.TERRAIN)
def stage_hash(a):
    return sha(' '.join(VOC[int(k)] for k in a.transpose(0,2,1).ravel()).encode('ascii'))
CAMPAIGNS={}
def file_for(theme):return Path(bfc.__file__)
def levels(t):return [bfc.blank(t)]
def template(a,t):return 1
def generate(seed,kind='ridge',theme='Forest',**kw):
    module={'ridge':'ridge','forma':'forma.terrain','branch':'branch.terrain','fold':'fold'}[kind]
    grid,plan=importlib.import_module(module).generate(int(seed)%(1<<64),theme,**kw)
    from brogen.canvas import size
    width,height=size()
    assert grid.shape==(2,height,width) and grid.dtype==np.uint8 and grid.max()<len(VOC)
    if 'theme' in plan:plan['theme']=theme
    plan=json.loads(json.dumps(plan,default=default,ensure_ascii=False))
    assert len(plan['routes']) and all(0<=x<width and 0<=y<height for r in plan['routes'] for x,y in r['points'])
    return grid,plan
