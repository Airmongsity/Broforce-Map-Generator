"""Read Phase 7 as a library. Every new artifact goes into phase8."""
from pathlib import Path
import sys, json
HERE=Path(__file__).resolve().parent
SEVEN=HERE.parent/'phase7'
sys.path.insert(1,str(SEVEN))
from build import *
from arena import near,strip,sites,offset
from pathfinder import _search,_board
from engine import default

from scipy.spatial.distance import cdist
from scipy.optimize import linear_sum_assignment
def plain(obj):return json.loads(json.dumps(obj,default=default))
def base(seed,theme='Forest',kind='auto',edition=0,mode='standard',repair=True,sketch=None,progress=None,*,builder=None,landscape=None):
    if builder is not None and sketch is not None:
        d=builder(seed,kind,theme,mode,sketch,progress)
    else:
        d=oldmap(seed,kind,theme,mode=mode,sketch=sketch,emit=progress,landscape=landscape)
    items=Director(d,edition).run() if mode!='scenery' else d['items']
    roll=lambda salt:np.random.default_rng([seed&0xffffffff,edition,salt]).random()
    armed=any(o['type']=='WallOfGuns' for o in items) and roll(707)<(.65 if mode=='busy' else .30)
    alt=offer_reward(d,items,edition) if mode!='scenery' else None
    gift=bool(alt and (any(map(is_suit,items)) or roll(708)<.15))
    key=('gift' if armed else 'free') if gift else ('new' if armed else 'plain')
    current=alt if gift else items
    if not armed:current=[o for o in current if o['type']!='WallOfGuns']
    d.update(current=plain(current),key=key,b=screen(d,current),edition=edition)
    d['walks']=find_paths(d['b'],d['p']['start'],d['p']['goal'])
    d['repairs']=[];d['original_sha']=sha(d['a'].tobytes())
    if repair:
        from structure import fix
        held={(x,y-1) for o in d['items']+d['current']for x,y in cells(o) if y>0 and d['a'][0,y-1,x]}
        held.update((x,y-1) for x,y in [d['p']['start'],d['p']['goal']])
        held.update((x,y-1) for g in d['p']['finish']['gaps'] for x,y in g['banks'])
        if sketch:
            held.update((x,y-1) for x,y in d['p']['walk']['points'])
        a,edits=fix(d['a'],held)
        if edits:
            revised=dict(d,a=a,repairs=edits)
            b=screen(revised,d['current'])
            if any(e['reason'].startswith('ladder_') for e in edits):
                paths=find_paths(b,d['p']['start'],d['p']['goal'])
                # A newly open corridor can invalidate the old action sequence
                # (e.g. breaking a wall that no longer exists). Test reachability.
                # A side exit can remove the wall used by the ordered climb,
                # even when a different route still reaches the end.
                required=paths+([d['p']['walk']] if sketch else [])
                if {r['profile'] for r in paths}>={r['profile']for r in d['walks']} and check_paths(dict(revised,paths=required),b):
                    revised.update(walks=paths,paths=required)
                else:
                    a,edits=fix(d['a'],held|{(e['x'],e['y']) for e in edits if e['reason'].startswith('ladder_')})
                    revised.update(a=a,repairs=edits)
                    b=screen(revised,d['current'])
            assert check_paths(revised,b)
            revised['b']=b
            d=revised
    if progress and d['repairs']:progress(overview(seed,d['kind'],d['a'],d['p']))
    return d
def people(items):return [o for o in items if o['type']=='Mook']
def xy(o):return (o['x'],o['y'])
