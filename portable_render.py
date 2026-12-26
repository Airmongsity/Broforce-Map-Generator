"""Draw the exported terrain as an original, static planning diagram.

No game files, network calls or external fonts are needed. Positions are grid
coordinates, with (0, 0) at bottom left. Environmental symbols are schematic.
For native artwork explicitly set BFC_RENDER_DIR to a trusted, configured
BfcRender installation. Its software and assets are not included here.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
from random import Random
import sys

from PIL import Image, ImageDraw
import portable_bfc as bfc


@dataclass(frozen=True)
class Job:
    campaign: str | Path
    level: int
    center: tuple | None = None
    full: bool = True
    name: str | None = None


TILE = 32
EMPTY = {"Empty", "Air"}
BRIDGE = {"Bridge", "Bridge2", "MetalBridge", "MetalBridge2", "SacredBridge", "AlienBridge"}
SOIL = {"Earth", "CaveEarth", "CaveRock", "Sand", "HellEarth", "HellRock",
        "CityEarth", "DesertCaveEarth", "DesertCaveRock", "DesertEarth", "DesertSand", "Quicksand"}
# sky at zenith / horizon, silhouettes, earth, deep earth, rim, masonry,
# masonry trim, interior, interior stroke, metal.
PALETTES = {
    "Forest":        "33719f 97d5d7 5597a9 344850 283944 98d6a4 546779 9ab5be 142432 243849 e3b575",
    "Jungle":        "14656e a0d7a3 488f80 314b3d 243a34 b4db69 56685a a9b693 152b2a 29413b d8a667",
    "BurningJungle": "8b2f46 ffaa56 bb5440 4c3033 372531 ffad4d 795044 db966c 241c2b 432837 e5a465",
    "City":          "686c98 f7c289 9b8390 52445b 3a334c d59186 775568 cc8c86 241f35 392f48 ecc174",
    "Desert":        "5b99b4 f8deaf c9b591 ba7c48 965c38 ffda95 8c6148 e2ae72 392937 543944 c79768",
    "Hell":          "352643 b85747 673944 3e3349 2e273d ef7351 554559 ac8794 1b1727 35283d d8a06b",
}
INK = "#101926"
PALE = "#fff0c5"
CYAN = "#5ef4ed"
GOLD = "#ffcc54"


def blend(a, b, amount):
    return tuple(round(int(a[i:i+2], 16)*(1-amount)+int(b[i:i+2], 16)*amount)
                 for i in (1, 3, 5))


def sky(image, theme, top, horizon, ridge):
    d = ImageDraw.Draw(image)
    w, h = image.size
    for y in range(0, h, 4):
        d.rectangle((0, y, w, y+3), blend(top, horizon, min(1, y/h*1.55)))
    rng = Random(theme)
    # Distant shapes stay low contrast for route overlays.
    for layer in (0, 1):
        shade = blend(horizon, ridge, .44+.39*layer)
        edge = int(h*(.47+.08*layer))
        for x in range(-112, w, 112):
            y = edge + rng.randrange(-5, 6)*16
            if theme in ("City", "Hell"):
                d.rectangle((x, y, x+114, h), shade)
                d.rectangle((x+20, y-24, x+76, y), shade)
                if theme == "Hell":
                    d.polygon([(x+18, y), (x+48, y-72), (x+78, y)], shade)
                else:
                    d.line((x+32, y-52, x+32, y), shade, 4)
            elif theme == "Desert":
                d.polygon([(x-230, y+256), (x, y), (x+82, y), (x+370, y+256),
                           (x+370, h), (x-230, h)], shade)
            else:
                d.rectangle((x, y+128, x+112, h), shade)
                d.polygon([(x-90, y+185), (x+18, y-64), (x+155, y+185)], shade)


def foliage(d, x, y, theme, color):
    if theme == "City":
        d.rectangle((x-12, y-32, x+12, y), color)
        d.line((x, y, x, y-86, x+18, y-86), color, 4)
    elif theme == "Desert":
        d.polygon([(x-26,y), (x-16,y-18), (x+8,y-26), (x+26,y)], color)
    elif theme == "Forest":
        d.line((x, y, x, y-126), color, 8)
        for i in (0, 1, 2):
            b = y-20-i*36
            r = 52-i*10
            d.polygon([(x-r,b), (x,b-80), (x+r,b)], color)
    else:
        d.line((x, y, x-18, y-72, x, y-132), color, 7)
        for dx in (-70,-34,34,70):
            d.polygon([(x,y-114), (x+dx//2,y-142), (x+dx,y-84), (x+dx//3,y-113)], color)


def draw_architecture(image, fg, bg, items, theme, palette):
    top, horizon, ridge, earth, lower, rim, slab, trim, wall, seam, metal = palette
    sky(image, theme, top, horizon, ridge)
    d = ImageDraw.Draw(image)
    w, h = len(fg), len(fg[0])
    for kind, _, c, r in items:
        if kind in ("TreeBackground", "TreeFoliageBackground"):
            foliage(d, c*TILE+16, (h-r)*TILE, theme, blend(ridge, horizon, .16))
    for c, col in enumerate(bg):
        for r, tile in enumerate(col):
            if tile in EMPTY:
                continue
            x, y = c*TILE, (h-r-1)*TILE
            d.rectangle((x,y,x+31,y+31), wall)
            if "Earth" in tile:
                d.line((x+8,y+12,x+14,y+14), seam, 3)
            else:
                dx = (r%2)*16
                d.line((x,y,x+31,y), seam, 2)
                d.line((x+dx,y,x+dx,y+31), seam, 2)
    # All supports are drawn before actors. Preserve each contiguous
    # upright's alternating directions independently of nearby ladders.
    starts = {}
    for k,v,c,r in sorted(items):
        if k not in ("Scaffolding", "ScaffoldingBackground"):
            continue
        x, y = c*TILE, (h-r)*TILE
        front = k == "Scaffolding"
        big = not front and v in ((7,) if theme == "City" else (3,4,5,6,7,8))
        size = 64 if big else 32
        a,b = x+4, x+size-4
        seen = starts.get((k,c))
        sign = 1 - seen[1] if seen and seen[0]==r-1 else 0
        starts[k,c] = (r,sign)
        faces = ([0,1] if v >= 5 else [int(v==4)]) if big else [sign]
        color = metal if front else blend(trim, INK, .17)
        lines = [(a,y,a,y-size), (b,y,b,y-size)]
        for direction in faces:
            lines.append((a,y,b,y-size) if direction else (b,y,a,y-size))
        for width, shade in ((9,INK), (5,color)):
            for line in lines:
                d.line(line,shade,width)
    ropes = [(x*TILE+16,(h-y)*TILE-16) for k,v,x,y in items if k=="Zipline"]
    for p,q in zip(ropes[::2],ropes[1::2]):
        d.line((p,q), INK, 6)
        d.line((p,q), PALE, 2)
        for x,y in (p,q):
            d.ellipse((x-7,y-7,x+7,y+7), metal, INK, 3)
    for c,col in enumerate(fg):
        for r,tile in enumerate(col):
            if tile in EMPTY:
                continue
            x,y = c*TILE, (h-r-1)*TILE
            if tile.endswith("Ladder"):
                for dx in (5,27):
                    d.rectangle((x+dx-3,y,x+dx+3,y+31), metal, INK, 1)
                for dy in (5,16,27):
                    d.line((x+6,y+dy,x+26,y+dy), INK, 7)
                    d.line((x+6,y+dy,x+26,y+dy), PALE, 3)
            elif tile in BRIDGE:
                d.rectangle((x,y,x+31,y+9), metal)
                d.line((x,y+10,x+16,y+27,x+32,y+10), INK, 6)
                d.line((x,y+10,x+16,y+27,x+32,y+10), trim, 3)
            elif tile in SOIL:
                exposed = r==h-1 or col[r+1] in EMPTY or col[r+1].endswith("Ladder")
                deep = not exposed and "Rock" in tile
                d.rectangle((x,y,x+31,y+31),lower if deep else earth)
                if exposed:
                    d.rectangle((x,y,x+31,y+7),rim)
                    d.rectangle((x+2,y+7,x+10,y+9+(c*7)%6),rim)
                if (c*17+r*29)%7 < 3:
                    u = x+4+(c+r*3)%12
                    d.rectangle((u,y+19,u+7,y+21),earth if deep else lower)
                for edge,dx in ((c-1,0),(c+1,30)):
                    if 0<=edge<w and fg[edge][r] in EMPTY:
                        d.rectangle((x+dx,y,x+dx+1,y+31),lower)
            else:
                steel = tile in ("Steel","Metal")
                d.rectangle((x,y,x+31,y+31), "#56677e" if steel else slab, INK, 1)
                d.rectangle((x+1,y+1,x+30,y+5), "#bdcad9" if steel else trim)
                d.rectangle((x+1,y+26,x+30,y+30), blend(slab,INK,.46))
                d.line((x+4,y+11,x+7,y+11),INK,3)
                if steel:
                    d.line((x+4,y+26,x+26,y+5),INK,3)
                if "Barrel" in tile:
                    d.rectangle((x+2,y+2,x+29,y+29),"#f26c4a",INK,2)
                    d.line((x+3,y+14,x+29,y+14), PALE, 4)


def symbols(image,items,goal,palette):
    d = ImageDraw.Draw(image)
    metal = palette[-1]
    enemy = {"Mook","HellEnemy","Miniboss","PureEvil"}
    for k,v,c,r in sorted(items,key=lambda i:i[0] in enemy):
        x,y = c*TILE+16, image.height-r*TILE
        if k in enemy:
            # Diamonds mark enemies. A central plate means a larger unit.
            big = k=="Miniboss" or (k=="Mook" and v in (3,6,13,19,20,23))
            color = "#ff7194" if k=="HellEnemy" else "#ff6849"
            if big:
                d.rectangle((x-24,y-36,x+24,y-2), color, INK, 4)
                d.rectangle((x-13,y-45,x+13,y-26), PALE, INK, 4)
                d.rectangle((x-10,y-19,x+10,y-11), INK)
            else:
                d.polygon([(x,y-35),(x+16,y-16),(x,y),(x-16,y-16)],INK)
                d.polygon([(x,y-29),(x+11,y-16),(x,y-5),(x-11,y-16)],color)
                d.line((x-5,y-17,x+5,y-17), PALE, 4)
        elif k=="MookDoor":
            d.rectangle((x-26,y-63,x+26,y), "#6f3037",INK,4)
            d.rectangle((x-21,y-58,x+21,y-48), "#f47457")
            d.line((x,y-45,x,y), INK, 4)
            for dx in (-11,11):
                d.rectangle((x+dx-4,y-26,x+dx+4,y-21), PALE)
        elif k=="WallOfGuns":
            d.rectangle((x-15,y-63,x+47,y), "#3c475c", INK, 4)
            for dy in (16,32,48):
                d.line((x-6,y-dy,x+38,y-dy),"#ff764f",6)
        elif k=="Cage":
            d.rectangle((x-15,y-31,x+47,y+31), "#265767", INK, 3)
            d.rectangle((x-11,y-27,x+43,y+27),outline=CYAN,width=4)
            for dx in (3,16,29):
                d.line((x+dx,y-25,x+dx,y+25),CYAN,3)
        elif k=="CheckPoint":
            d.line((x,y,x,y-74),INK,6)
            d.polygon([(x,y-74),(x+33,y-62),(x,y-51)], PALE, INK, 2)
        elif k in ("Crate","AmmoCrate"):
            a,b=x-14,x+(14 if k=="AmmoCrate" else 46)
            height=61 if k=="Crate" and v==0 else 29
            d.rectangle((a,y-height,b,y), "#755448", INK, 3)
            if k=="AmmoCrate":
                d.line((x-8,y-15,x+8,y-15),CYAN,5)
                d.line((x,y-23,x,y-7),CYAN,5)
            else:
                for side,opp in ((a+5,b-5),(b-5,a+5)):
                    d.line((side,y-5,opp,y-height+5),metal,3)
        elif k=="Fence":
            for dx in (-13,14):
                d.line((x+dx,y,x+dx,y-25), INK, 3)
            d.line((x-16,y-20,x+16,y-20), INK, 3)
        elif k=="BackgroundWindowStone":
            d.rectangle((x-14,y-28,x+14,y-4), "#ffe4a3", INK, 4)
            d.line((x,y-26,x,y-6), INK, 3)
        elif k in ("IndoorDoodad","OutdoorDoodad","HellDecoration","PureEvilDecor"):
            d.rectangle((x-10,y-19,x+10,y-1),palette[6],INK,3)
            d.line((x-7,y-15,x+7,y-15),metal,3)
        elif k=="HangingDoodads":
            d.line((x,y-30,x,y-7),metal,3)
            d.ellipse((x-6,y-12,x+6,y),GOLD,INK,2)
        elif k in ("TreeBushes","TreeBushBackground"):
            d.polygon([(x-18,y),(x-22,y-18),(x-8,y-9),(x-6,y-28),
                       (x+2,y-13),(x+16,y-21),(x+14,y)], palette[5],INK,2)
    for c,r in [(c,r)for k,v,c,r in items if k=="SpawnPoint"]:
        x,y = c*TILE+16,image.height-r*TILE-16
        d.ellipse((x-20,y-20,x+20,y+20), CYAN, INK, 4)
        d.polygon([(x-5,y-10),(x+11,y),(x-5,y+10)], INK)
    if goal is not None:
        x,y = goal[0]*TILE+16, image.height-goal[1]*TILE-16
        d.polygon([(x,y-25),(x+25,y),(x,y+25),(x-25,y)], GOLD, INK, 4)
        d.ellipse((x-7,y-7,x+7,y+7), INK)


def render_one(job, out, overwrite):
    src = Path(job.campaign)
    stem = job.name or f"{src.stem}.{job.level:03}"
    if not stem or Path(stem).name!=stem or ":" in stem or stem in {".",".."}:
        raise ValueError("Expected a single filename stem")
    files = [".json"] + ([".png"] if job.full else []) + ([".view.png"] if job.center is not None else [])
    if len(files)==1:
        raise ValueError("Expected a full map or a camera center")
    if not overwrite and any((out/(stem+suffix)).exists() for suffix in files):
        raise FileExistsError(stem)
    digest = sha256(src.read_bytes()).hexdigest()
    levels = bfc.levels(bfc.load(src))
    if not 1<=job.level<=len(levels):
        raise ValueError("Level is outside the campaign")
    level = levels[job.level-1]
    theme = level.findtext("theme")
    palette = ["#"+s for s in PALETTES[theme].split()]
    fg, bg = [[[z.text for z in col] for col in level.find(name)] for name in ("Foreground","Background")]
    width,height = int(level.get('Width')),int(level.get('Height'))
    if not 1<=width<=bfc.MAX_WIDTH or not 1<=height<=bfc.MAX_HEIGHT or len(fg)!=width or len(bg)!=width or any(len(col)!=height for col in fg+bg):
        raise ValueError("Invalid terrain dimensions")
    items = [(obj.findtext("type"),int(obj.findtext("variation")),int(obj.findtext("position/c")),
              int(obj.findtext("position/r"))) for obj in level.find("DoodadList")]
    # A route end is a planner annotation. Never infer it from an arbitrary flag.
    goal = None
    info = src.with_suffix(".input.json")
    if info.is_file():
        row = json.loads(info.read_text("utf8"))
        if row.get("sha")==digest:
            goal = row.get("goal")
    scene = src.with_suffix(".scene.json")
    if goal is None and scene.is_file():
        row = json.loads(scene.read_text("utf8"))
        if row.get("src") == digest:
            goal = row.get("plan",{}).get("goal")
    image = Image.new("RGB",(TILE*width,TILE*height))
    draw_architecture(image,fg,bg,items,theme,palette)
    symbols(image,items,goal,palette)
    if job.full:
        image.save(out/(stem+".png"),compress_level=2)
    if job.center is not None:
        x,y = job.center
        left = round((x+.5)*TILE)-454
        top = round((height-.5-y)*TILE)-256
        image.crop((left,top,left+908,top+512)).save(out/(stem+".view.png"),compress_level=2)
    meta = dict(renderer="structure-v1", theme=theme, w=width, h=height, weather=level.findtext('weatherType'), pixels=list(image.size),
                level=job.level, center=job.center, source_sha256=digest, campaign=src.name,
                objects=len(items), types=dict(Counter(row[0] for row in items)),
                triggers=len(level.find("TriggerList")), run_triggers=False, goal=goal,
                full_doodads="symbols", view_doodads="symbols", unity_errors=None)
    (out/(stem+".json")).write_text(json.dumps(meta,indent=2),"utf8")
    return meta


def render_many(jobs,out="renders",*,overwrite=False,timeout=90):
    external = os.environ.get("BFC_RENDER_DIR")
    if external:
        # BfcRender imports local helper modules by name. Only opt in to
        # trusted installations with a previously configured runtime.
        root = Path(external).resolve()
        if not all((root/part).is_file() for part in
                   ("bfcrender.py","bfc.py",".bfc-runtime","runtime/Broforce_beta.exe")):
            raise FileNotFoundError("BFC_RENDER_DIR is missing its configured runtime")
        sys.path.insert(0,str(root))
        try:
            import bfcrender
            if Path(bfcrender.__file__).resolve()!=root/"bfcrender.py":
                raise RuntimeError("A different renderer has already been loaded")
            queue = [bfcrender.Job(j.campaign,j.level,name=j.name,center=j.center,full=j.full) for j in jobs]
            return bfcrender.render_many(queue,out,overwrite=overwrite,timeout=timeout)
        finally:
            sys.path.remove(str(root))
    out = Path(out)
    out.mkdir(exist_ok=True,parents=True)
    return [render_one(j,out,overwrite) for j in jobs]
