"""One immutable set of map settings per request, safe for concurrent previews."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

# Match the editor's upper bounds. The smallest surface layout still
# needs two banks, an underpass and room for a landing above the ridge.
MAX_WIDTH,MAX_HEIGHT=384,256
OPTIONS = dict(minWidth=64,maxWidth=MAX_WIDTH,minHeight=40,maxHeight=MAX_HEIGHT,
               routeBudget=dict(width=180,height=100,length=420),
               weathers=['auto','NoChange','Day','Night','Burning','Overcast','DampCave'])

@dataclass(frozen=True)
class Canvas:
    width: int = 100
    height: int = 60
    weather: str = 'auto'

    def __post_init__(self):
        for axis,value in [('Width',self.width),('Height',self.height)]:
            lo,hi=OPTIONS['min'+axis],OPTIONS['max'+axis]
            if type(value)!=int or not lo<=value<=hi:
                raise ValueError(f'地图{"宽" if axis=="Width" else "高"}度必须为 {lo} 到 {hi} 格的整数。')
        if self.weather not in OPTIONS['weathers']:
            raise ValueError('未知天气设置。')

    def describe(self):
        return dict(w=self.width,h=self.height,weather=self.weather)

_current=ContextVar('canvas',default=Canvas())
# Optional titles chosen by the desktop library before authoring the BFC.
campaign_names=ContextVar('campaign_names',default={})

def current():
    return _current.get()

def size():
    spec=current()
    return spec.width,spec.height

def route_limit():
    """Keep the original budget on existing maps. Allow long folds on either axis."""
    w,h=size()
    base=OPTIONS['routeBudget']
    return (base['length']*max(w,base['width'])*max(h,base['height'])
            // (base['width']*base['height']))

def resolve_weather(theme,environment=None):
    from .themes import PROFILES
    setting=current().weather
    if setting!='auto':return setting
    return (environment or {}).get("weatherType",PROFILES[theme]['weatherType'])

@contextmanager
def request(width=100,height=60,weather='auto'):
    spec=Canvas(width,height,weather)
    token=_current.set(spec)
    try:
        yield spec
    finally:
        _current.reset(token)
