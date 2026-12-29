"""Create and check a standalone one-map BroGen campaign."""
from collections import Counter
from pathlib import Path
import re
import struct
import sys
from xml.etree import ElementTree as ET

import numpy as np

ROOT = Path(__file__).resolve().parent
PRE = ROOT.parent / "phase5"
sys.path.insert(1, str(PRE))
from engine import bfc, bf, VOC, generate, file_for, find_paths, replay, template, read, dump, sha
from studio import choose, KINDS, TITLES, THEMES

# The cave decoration pass uses the same writer to preserve a generated header.
bfio = bfc


def entry(parent, row):
    item = ET.SubElement(parent, "DoodadInfo")
    pos = ET.SubElement(item, "position")
    for key, axis in (("collumn", "x"), ("row", "y"), ("c", "x"), ("r", "y")):
        ET.SubElement(pos, key).text = str(int(row[axis]))
    ET.SubElement(item, "type").text = row["type"]
    ET.SubElement(item, "variation").text = str(int(row["variation"]))
    ET.SubElement(item, "onlyInHardMode").text = "false"


def _objects(level):
    result = []
    for node in level.find("DoodadList"):
        pos = node.find("position")
        x, y = pos.findtext("c"), pos.findtext("r")
        if pos.findtext("collumn") != x or pos.findtext("row") != y:
            raise ValueError("Doodad coordinates disagree")
        result.append((node.findtext("type"), int(x), int(y), int(node.findtext("variation"))))
    return result


def _expected(objects):
    return [(o["type"], o["x"], o["y"], o["variation"]) for o in objects]


def create_file(path, source, t, seed, arr, objects, *, underground=False, environment=None, plan=None):
    # Legacy callers still pass the previous template index in source.
    if arr.ndim != 3 or arr.shape[0] != 2 or arr.dtype.kind not in "ui":
        raise ValueError("Expected two integer terrain planes")
    if arr.min() < 0 or arr.max() >= len(VOC):
        raise ValueError("Invalid terrain ID")
    height, width = arr.shape[1:]
    level = bfc.blank(t, width, height)
    from brogen.canvas import campaign_names
    name = campaign_names.get().get(seed) or f"BroGen {t} {path.stem}"
    camera = "MapExtents" if underground else "Normal"
    level.find("cameraFollowMode").text = camera
    level.find("levelDescription").text = name
    from brogen.canvas import resolve_weather
    if environment and set(environment) != {"weatherType"}:
        raise ValueError("Unexpected environment")
    weather = resolve_weather(t,environment)
    level.find("weatherType").text = weather
    for row in objects:
        entry(level.find("DoodadList"), row)
    grids = np.asarray(VOC)[arr.transpose(0, 2, 1)]
    bfc.replace_grids(level, *grids.tolist())
    from brogen import script_export
    script_export.prepare(path, level, arr, objects, t, plan)
    bfc.save(path, level, name)
    check_file(path, arr, objects, camera=camera)


def check_file(path, arr, objects, *, camera=None):
    level, = bfc.levels(bfc.load(path))
    from brogen import script_export
    script_export.verify(path, level)
    if level.findtext("heroSpawnMode") != "Auto":
        raise ValueError("Unexpected spawn mode")
    if camera is not None and level.findtext("cameraFollowMode") != camera:
        raise ValueError("Camera setting changed during export")
    if _objects(level) != _expected(objects):
        raise ValueError("Doodad list changed during export")
    names = [[[cell.text for cell in col] for col in level.find(key)]
             for key in ("Foreground", "Background")]
    if not np.array_equal(names, np.asarray(VOC)[arr.transpose(0, 2, 1)]):
        raise ValueError("Terrain changed during export")


def audit_render(folder, v):
    """Check output identity in both modes. Native spawn logs only exist in BfcRender."""
    name = v["id"]
    meta = read(folder / (name + ".json"))
    path = folder / (name + ".bfc")
    level, = bfc.levels(bfc.load(path))
    if sha(path.read_bytes()) != v["src"] or meta["source_sha256"] != v["src"]:
        raise ValueError("Preview is from a different campaign")
    if meta["theme"] != v["theme"] or level.findtext("theme") != v["theme"]:
        raise ValueError("Preview theme mismatch")
    from brogen import script_export
    script_export.verify(path, level)
    if meta.get("run_triggers") or meta.get("triggers", 0) != len(level.find("TriggerList")):
        raise ValueError("Preview ran events or loaded a different trigger count")
    if _objects(level) != _expected(v["objects"]) or meta["objects"] != len(v["objects"]):
        raise ValueError("Preview object mismatch")
    with (folder / (name + ".png")).open("rb") as fp:
        signature, chunk, width, height = struct.unpack(">8s4x4sII", fp.read(24))
    if signature != b"\x89PNG\r\n\x1a\n" or chunk != b"IHDR":
        raise ValueError("Expected a PNG preview")
    if meta["pixels"] != [width, height] or [width, height] != [32*int(level.get("Width")), 32*int(level.get("Height"))]:
        raise ValueError("Preview dimensions disagree")
    if meta.get("renderer") == "structure-v1":
        v.update(renderer="structure-v1", unity=None)
    else:
        if meta["full_doodads"] != "auto" or meta["center"] is not None or meta["arrays"]:
            raise ValueError("Expected default BfcRender output")
        log = (folder / (name + ".log")).read_text("utf8", errors="replace")
        counts = {kind: [int(x), int(y), int(spawned)]
                  for kind, x, y, spawned in re.findall(r"objects (\w+) (\d+)/(\d+) spawned (\d+)", log)}
        expected = Counter(row["type"] for row in v["objects"])
        if meta["unity_errors"] or any(counts.get(k) != [n, n, n] for k, n in expected.items()):
            raise ValueError(f"Native object loading differs from export in {name}.log")
        v["unity"] = {"errors": 0, "types": counts}
    dump(folder / (name + ".scene.json"), v)
