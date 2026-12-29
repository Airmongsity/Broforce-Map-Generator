"""Independent local study of connectivity, all input maps built from seeds."""
from pathlib import Path
import json,sys,math,itertools
from collections import Counter
HOME=Path(__file__).resolve().parent
sys.path.insert(1,str(HOME.parent))
from brogen import themes
sys.path.insert(0,str(HOME.parent/'phase10'))
from motion import Walk, attack, chain, local, bfc, bf, VOC, np, sha, replay, AIR, read
import openair
from layout import dimensions
from build import solid_lines
import engine
themes.configure(engine)

def anchors(seed):
    rng=np.random.default_rng([seed,1101])
    def pick(lo,hi):return int(rng.integers(lo,hi+1))
    # Scattered sites, with a brief reversal where two depths overlap.
    # No prescribed floors or partitions.
    n=pick(7,10)
    x=np.rint(np.linspace(6,93,n)+rng.uniform(-3,3,n)).astype(int)
    y=rng.integers(10,42,n)
    y[0]=pick(13,30);y[-1]=pick(15,33)
    order=list(range(n))
    for j in rng.choice(np.arange(2,n-1),size=pick(1,2),replace=False):
        order[j-1],order[j]=order[j],order[j-1]
    return [[int(x[k]),int(y[k])] for k in order]

def base(seed,theme='Jungle',kind='branch'):
    points=anchors(seed)
    d=openair.build(seed,kind,theme,0,'standard',points)
    o,_=local.arrange(d)
    local.verify(d,o)
    return d,local.plain(o)
def screen(d,items,a):
    return local.screen(dict(d,a=a),items)
def write(p,obj):
    p.write_text(json.dumps(local.plain(obj),ensure_ascii=False,separators=(',',':')),'utf8')
def store(folder,key,d,o,a):
    path=folder/(key+'.bfc')
    local.create_file(path,d['level'],d['theme'],d['seed'],a,o,environment=d.get('environment'),plan=d['p'])
    meta=dict(sha=sha(path.read_bytes()),grid=sha(a.tobytes()),start=d['p']['start'],goal=d['p']['goal'],objects=o,anchors=d['p']['sketch'],seed=d['seed'],theme=d['theme'])
    write(path.with_suffix('.input.json'),meta)
    return path
def render(folder):
    jobs=[bf.Job(path,1,name=path.stem) for path in sorted(folder.glob('*.bfc')) if not path.with_suffix('.png').exists()]
    if jobs:bf.render_many(jobs,folder)
    for path in sorted(folder.glob('*.bfc')):
        meta=read(path.with_suffix('.json'))
        assert not meta['unity_errors'] and meta['pixels']==[32*meta['w'],32*meta['h']] and meta['source_sha256']==sha(path.read_bytes())
