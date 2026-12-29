"""Strict BroGen subset of MapData.TriggerList. The caller owns BFC I/O.

Coordinates are zero-based cell indices. Area bounds include both endpoints.
Never rewrite an existing script or discard effects outside this subset.
CameraMove uses x, y, time, zoom, hold and delay. To add more segments,
pass path=[[x, y, seconds, zoom], ...] after the first destination.
"""
import struct
from xml.etree import ElementTree as ET


_XSI = "{http://www.w3.org/2001/XMLSchema-instance}type"
_WEATHER = ("Day", "Night", "Overcast", "Burning", "DampCave")
_FIELDS = {"Weather": {"weather"}, "Collapse": {"x", "y"}, "ActivateTrigger": {"target"},
           "CameraMove": {"x", "y", "time", "zoom", "hold"}}


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _list(level):
    _check(level.tag == "MapData", "Expected a MapData element")
    nodes = [n for n in level if n.tag.rsplit("}", 1)[-1] == "TriggerList"]
    if not nodes:
        return None
    node = nodes[0]
    _check(len(nodes) == 1 and node.tag == "TriggerList" and not node.attrib
           and not (node.text or "").strip(), "Ambiguous TriggerList")
    return node


def _fields(parent, **fields):
    for tag, value in fields.items():
        ET.SubElement(parent, tag).text = str(value)


def _point(parent, tag, x, y, w, h):
    _check(type(x) is int and type(y) is int and 0 <= x < w and 0 <= y < h,
           f"Invalid {tag} cell ({x}, {y})")
    _fields(ET.SubElement(parent, tag), collumn=x, row=y, c=x, r=y)


def _name(value):
    _check(isinstance(value, str) and value and value == value.strip() and value.isprintable(),
           "Invalid trigger name")
    return value.casefold()


def _number(value, field="timeOffset"):
    # These fields are Single on the native action classes.
    _check(type(value) in (int, float) and 0 <= value <= 3.4028234663852886e38,
           f"Expected a finite nonnegative {field}")
    _check(value == 0 or struct.unpack("<f", struct.pack("<f", value))[0] > 0,
           f"{field} underflows Single")
    _check(field != "zoom" or value > 0, "Invalid camera zoom")
    return "0" if not value else repr(float(value))


def _camera(node, action, w, h):
    _check(type(action["hold"]) is bool, "Invalid hold flag")
    _point(node, "targetPoint", action["x"], action["y"], w, h)
    _fields(node, zoom=_number(action["zoom"], "zoom"), time=_number(action["time"], "time"))
    # The native camera drives three parallel arrays with a single index.
    positions, times, zooms = [ET.SubElement(node, n) for n in ("posList", "times", "zooms")]
    if "path" in action:
        path = action["path"]
        _check(isinstance(path, list) and path, "Omit path for a single camera target")
        for segment in path:
            _check(isinstance(segment, list) and len(segment) == 4, "Invalid camera segment")
            x, y, seconds, zoom = segment
            _point(positions, "GridPoint", x, y, w, h)
            _fields(times, float=_number(seconds, "time"))
            _fields(zooms, float=_number(zoom, "zoom"))
    _fields(node, letterbox="false", letterboxAmount=0,
            holdPlayersInCutscene=str(action["hold"]).lower(), killOffscreenPlayers="false",
            smootherCamMovement="false", lockCameraX="false", lockCameraY="false",
            lockZoomLevel="false", unlockMapExtentsClaming="false", holdLetterBox="false",
            rail="false", allowBackwardsMovement="false")


def _build(level, events):
    w, h = int(level.get("Width", "0")), int(level.get("Height", "0"))
    _check(w > 0 and h > 0 and isinstance(events, list), "Invalid dimensions or event list")
    result = ET.Element("TriggerList")
    names, targets = set(), set()
    for event in events:
        _check(isinstance(event, dict) and event.keys() == {"name", "box", "enabled", "actions"},
               "Unexpected Area fields")
        key = _name(event["name"])
        _check(key not in names, "Duplicate trigger name")
        names.add(key)
        bounds, actions = event["box"], event["actions"]
        _check(isinstance(bounds, list) and len(bounds) == 4 and type(event["enabled"]) is bool,
               "Invalid Area box or enabled flag")
        _check(isinstance(actions, list) and actions, "Area needs at least one action")
        l, b, r, t = bounds
        trigger = ET.SubElement(result, "TriggerInfo")
        _fields(trigger, type="Area")
        _point(trigger, "bottomLeft", l, b, w, h)
        _point(trigger, "upperRight", r, t, w, h)
        _check(l <= r and b <= t, "Reversed Area bounds")
        _fields(trigger, startEnabled=str(event["enabled"]).lower(), name=event["name"],
                variableName="", evaluateAgainstValue=1, evaluateOnSmallerThan="false",
                isTerrainEmpty="true", useDefaultBrotality="false", useCustomBrotality="false",
                minBrotalityLevel=0, enemyDeathFrequency=0)
        group = ET.SubElement(trigger, "actions")
        for a in actions:
            kind = a.get("kind") if isinstance(a, dict) else None
            common = {"kind", "delay"}
            if kind == "CameraMove" and "path" in a:
                common.add("path")
            _check(isinstance(kind, str) and kind in _FIELDS
                   and a.keys() == _FIELDS[kind] | common, "Unsupported action or fields")
            ty = "LevelEvent" if kind == "ActivateTrigger" else kind
            cls = "CameraActionInfo" if ty == "CameraMove" else ty + "ActionInfo"
            node = ET.SubElement(group, "TriggerActionInfo", {_XSI: cls})
            _fields(node, name="", timeOffset=_number(a["delay"]), type=ty, onlyOnHardMode="false")
            if kind == "Collapse":
                _point(node, "targetPoint", a["x"], a["y"], w, h)
                _fields(node, damage=0)
            elif kind == "Weather":
                _check(a["weather"] in _WEATHER, "Unsupported Weather action")
                _fields(node, weatherType=a["weather"], rainType="NoChange", ambienceType="NoChange")
            elif kind == "CameraMove":
                _camera(node, a, w, h)
            else:
                targets.add(_name(a["target"]))
                _fields(node, levelActionType=kind, cutsceneNumber=0, triggerName=a["target"],
                        value1=0, value2=0, integerValue1=0, fadeInMusic="false",
                        transitionInstantly="true", targetHelicopter="false",
                        displayDecimals="false", cutscene="Rambro")
        _fields(trigger, onlyTriggerOnce="false")
    _check(targets <= names, "ActivateTrigger target not in this list")
    for embedded in level.findall("DoodadList/DoodadInfo/triggerInfo"):
        _check(embedded.findtext("name", "").casefold() not in names, "Embedded name collision")
    return result


def write(level, events):
    """Populate a new or empty TriggerList in place. Validate before committing."""
    previous = _list(level)
    _check(previous is None or len(previous) == 0, "Refusing to overwrite an existing TriggerList")
    proposed = _build(level, events)
    if previous is None:
        at = next((i for i, child in enumerate(level)
                   if child.tag in ("DoodadList", "Foreground", "Background")), len(level))
        level.insert(at, proposed)
    else:
        previous.extend(proposed)


def _xy(node, tag):
    return [int(node.findtext(tag + "/" + field, "")) for field in ("collumn", "row")]


def _action(node):
    delay = float(node.findtext("timeOffset", ""))
    kind = node.findtext("type")
    if kind == "Collapse":
        x, y = _xy(node, "targetPoint")
        return dict(kind=kind, delay=delay, x=x, y=y)
    if kind == "Weather":
        return dict(kind=kind, delay=delay, weather=node.findtext("weatherType"))
    if kind == "CameraMove":
        x, y = _xy(node, "targetPoint")
        action = dict(kind=kind, x=x, y=y, delay=delay,
                      time=float(node.findtext("time", "")), zoom=float(node.findtext("zoom", "")),
                      hold=node.findtext("holdPlayersInCutscene") == "true")
        positions = node.findall("posList/GridPoint")
        times, zooms = node.findall("times/float"), node.findall("zooms/float")
        _check(len(positions) == len(times) == len(zooms), "Unequal camera path lengths")
        if positions:
            action["path"] = [[int(p.findtext("collumn", "")), int(p.findtext("row", "")),
                               float(t.text or ""), float(z.text or "")]
                              for p, t, z in zip(positions, times, zooms)]
        return action
    if kind == "LevelEvent" and node.findtext("levelActionType") == "ActivateTrigger":
        return dict(kind="ActivateTrigger", delay=delay, target=node.findtext("triggerName"))
    raise ValueError("Unsupported trigger action")


def _signature(node):
    # Ignore XML indentation and equivalent numeric spellings of Single fields.
    text = node.text or ""
    if node.tag in ("timeOffset", "time", "zoom", "float"):
        text = _number(float(text), node.tag)
    elif len(node) and not text.strip():
        text = ""
    return node.tag, node.attrib, text, [_signature(c) for c in node]


def read(level):
    """Read the generated subset. Reject partial decoding of arbitrary native scripts."""
    source = _list(level)
    if source is None:
        return []
    events = [dict(name=t.findtext("name"), enabled=t.findtext("startEnabled") == "true",
                   box=_xy(t, "bottomLeft") + _xy(t, "upperRight"),
                   actions=[_action(a) for a in t.findall("actions/TriggerActionInfo")])
              for t in source]
    # Also verify xsi:type, mirrored coordinates, difficulty and all constant fields.
    _check(_signature(source) == _signature(_build(level, events)),
           "Unsupported or inconsistent native TriggerList")
    return events
