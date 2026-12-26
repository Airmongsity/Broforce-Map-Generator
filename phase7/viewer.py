"""Publish paired full BFC renders. Local references are never copied into new campaigns."""
import datetime,uuid,json
from build import *
from campaign import KINDS,THEMES,TITLES
from populate import MODES
from sketch import validate

def created(path):
    # Stable across variant switches and any later PNG re-render or metadata edits.
    try:stat=path.stat()
    except OSError:return 0
    return round(getattr(stat,'st_birthtime',stat.st_mtime)*1000)

def markers(items):
    return [[o['type'],o['variation'],o['x'],o['y']] for o in items
            if o['type'] in COMBAT or o['type'] in ('Cage','CheckPoint','Crate','AmmoCrate')]
