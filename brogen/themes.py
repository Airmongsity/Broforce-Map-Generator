"""The workbench registry. Each game theme has one validated template and tile profile."""
from pathlib import Path
import json
import numpy as np

PROFILES=json.loads(Path(__file__).with_suffix('.json').read_text(encoding='utf8'))
THEMES=tuple(PROFILES)
VISIBLE={t:dict(label=p['label'],palette=p['palette']) for t,p in PROFILES.items()}

def configure(engine):
    for t,p in PROFILES.items():
        if engine.CAMPAIGNS.setdefault(t,p['template'])!=p['template']:
            raise ValueError('Conflicting template for '+t)
        for a,b in p['tiles'].items():
            if a not in engine.VOC or b not in engine.VOC:raise ValueError((t,a,b))

def template(theme,a):return 1

def shaft_lining(ladder,solid,back,*,uniform=None):
    """The opening through a solid deck belongs to the room below.
    Keep independent rope/bridge ends and already specified materials.
    The legacy theme conversion has a single brick lining vocabulary.
    """
    deck=np.zeros_like(ladder)
    deck[:,1:]|=solid[:,:-1]
    deck[:,:-1]|=solid[:,1:]
    if uniform is None:
        # An intermediate landing may be flanked by two shafts rather
        # than a supporting slab. It is still inside a backed shaft.
        deck[1:-1]|=ladder[2:] & (back[2:]!=0)
    seal=ladder[1:] & (back[1:]==0) & deck[1:] & ladder[:-1] & (back[:-1]!=0)
    back[1:][seal]=back[:-1][seal] if uniform is None else uniform

def materialize(a,theme):
    import engine
    rules=PROFILES[theme]['tiles']
    if not rules:return a
    lut=np.arange(len(engine.VOC),dtype=a.dtype)
    for src,dst in rules.items():lut[engine.VOC.index(src)]=engine.VOC.index(dst)
    out=lut[a]
    if theme=='Desert':
        # Original decks erase background at the rung that replaces a brick.
        # Only back an indoor shaft. A freestanding ladder stays transparent.
        f,b=out
        ladder=f==engine.VOC.index('DesertLadder')
        brick=engine.VOC.index('DesertBackgroundBrick')
        solid=~np.isin(f,[0,1,4,7,51,55,56,60,61,64,74,79])
        shaft_lining(ladder,solid,b,uniform=brick)
    return out

def props(items,theme,a,seed,*,roster=None,alternatives=()):
    from .scenery import dress
    p=PROFILES[theme]
    rows=[r for r in items if r['type'] not in p['skip']]
    if 'lower' not in p:return rows
    return dress(rows,theme,p,(a,*alternatives),seed,items if roster is None else roster)

def base(theme):
    return PROFILES[theme]['base']

def style(data,theme,*,roster=None,alternatives=()):
    """Apply one material vocabulary after structural planning, before preview or save."""
    if data['theme']!=base(theme):raise ValueError('Unexpected geometry source')
    if data['theme']==theme and not PROFILES[theme]['skip']:return data
    styled=dict(data,theme=theme)
    if data['theme']!=theme:styled['level']=template(theme,data['a'])
    if roster is None:roster=data.get('current',data['items'])
    for key in ('items','current'):
        if key in data:styled[key]=props(data[key],theme,data['a'],data['seed'],roster=roster,alternatives=alternatives)
    for key in ('a','b'):
        if key in data:styled[key]=materialize(data[key],theme)
    return styled
