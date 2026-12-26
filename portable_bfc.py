"""Small, self-contained BFC codec for the single-level BroGen exporter.

The map body is a UTF-8 XML document packed as LZF. A separate header
document precedes the first literal run. No template campaign is needed.
"""
from pathlib import Path
from xml.etree import ElementTree as ET
import json
from brogen.canvas import MAX_WIDTH, MAX_HEIGHT

TERRAIN = frozenset(json.loads((Path(__file__).parent / "data" / "tiles.json").read_text("utf-8")))
THEMES = {"City", "Hell", "Jungle", "BurningJungle", "Forest", "Desert"}
HEADER_END = b"</CampaignHeader>"
# Bound work when reopening local exports. This is not a general Workshop importer.
MAX_HEADER = 64 * 1024
MAX_BODY = 16 * 1024 * 1024  # Two full XML planes plus actors at editor maximum.
MAX_FILE = MAX_HEADER + MAX_BODY + MAX_BODY // 32


class Campaign(ET.Element):
    """Expose the two XML documents through a single parsed campaign."""
    header = None


def _pack(data):
    """Emit an initial 32-byte literal and encode repeated byte sequences."""
    if len(data) < 32 or len(data) > MAX_BODY:
        raise ValueError("Invalid campaign size")
    out = bytearray()
    last = {}

    def literals(a, stop):
        for start in range(a, stop, 32):
            part = data[start:min(stop, start + 32)]
            out.append(len(part) - 1)
            out.extend(part)

    literals(0, 32)
    cursor = first = 32
    while cursor + 4 <= len(data):
        key = data[cursor:cursor + 4]
        pos = last.get(key, -8193)
        last[key] = cursor
        distance = cursor - pos
        if distance > 8192:
            cursor += 1
            continue
        # Matches may overlap the cursor, as in a repeated column of Empty.
        end = cursor + 4
        limit = min(len(data), cursor + 264)
        while end < limit and data[end] == data[end - distance]:
            end += 1
        literals(first, cursor)
        code = end - cursor - 2
        high, low = divmod(distance - 1, 256)
        out.append(min(7, code) * 32 + high)
        if code >= 7:
            out.append(code - 7)
        out.append(low)
        cursor = first = end
    literals(first, len(data))
    return bytes(out)


def _unpack(stream):
    raw = bytearray()
    cursor = 0

    def octet():
        nonlocal cursor
        if cursor >= len(stream):
            raise ValueError("Truncated BFC token")
        cursor += 1
        return stream[cursor - 1]

    while cursor < len(stream):
        run, tail = divmod(octet(), 32)
        if run:
            count = run + 2
            if run == 7:
                count += octet()
            distance = 256 * tail + octet() + 1
            if distance > len(raw):
                raise ValueError("Invalid BFC offset")
            begin = len(raw) - distance
            # LZF uses forward copies. A short match repeats cyclically.
            block = raw[begin:begin + count]
            raw.extend((block * ((count + len(block) - 1) // len(block)))[:count])
        else:
            count = tail + 1
            if cursor + count > len(stream):
                raise ValueError("Truncated BFC literals")
            raw.extend(stream[cursor:cursor + count])
            cursor += count
        if len(raw) > MAX_BODY:
            raise ValueError("Campaign exceeds the local export size limit")
    return bytes(raw)


def _xml(data, tag):
    if b"\0" in data or b"<!DOCTYPE" in data:
        raise ValueError("Expected UTF-8 XML without a DTD")
    try:
        node = ET.fromstring(data.decode("utf-8-sig"))
    except (ET.ParseError, UnicodeDecodeError) as exc:
        raise ValueError(f"Invalid {tag} XML") from exc
    if node.tag != tag:
        raise ValueError(f"Expected {tag}")
    return node


def levels(root):
    return root.findall("./levels/MapData")


def loads(data):
    if len(data) > MAX_FILE:
        raise ValueError("BFC file too large")
    split = data.find(HEADER_END, 0, MAX_HEADER)
    if split < 0:
        raise ValueError("Missing CampaignHeader")
    split += len(HEADER_END)
    header = _xml(data[:split], "CampaignHeader")
    body = _xml(_unpack(data[split:]), "Campaign")
    root = Campaign("Campaign", body.attrib)
    root.extend(body)
    root.header = header
    if not levels(root):
        raise ValueError("No level in campaign")
    return root


def load(path):
    with Path(path).open("rb") as fp:
        return loads(fp.read(MAX_FILE + 1))


def _fields(parent, **kwargs):
    for key, value in kwargs.items():
        ET.SubElement(parent, key).text = str(value)


def blank(theme, width=100, height=60):
    """Create fresh map metadata. Let the game's serializer supply optional defaults."""
    if theme not in THEMES:
        raise ValueError(f"Unsupported theme {theme!r}")
    if not (1 <= width <= MAX_WIDTH and 1 <= height <= MAX_HEIGHT):
        raise ValueError("Invalid map dimensions")
    level = ET.Element("MapData", Width=str(width), Height=str(height))
    _fields(level, cameraSpeed=32, heroSpawnMode="Auto", cameraFollowMode="Normal",
            themeScene="", levelDescription="BroGen", theme=theme, forcedBro="Random",
            forcedBros="", musicType="Default", weatherType="NoChange", forceHardMode="false",
            onlyTriggersCanWinLevel="false", ambience="None", rainType="None",
            recordDestruction="false", applyDestruction="false")
    for key in ("TriggerList", "DoodadList", "Foreground", "Background"):
        ET.SubElement(level, key)
    return level


def replace_grids(level, foreground, background):
    """Validate both column-major planes before changing the level."""
    w, h = int(level.attrib["Width"]), int(level.attrib["Height"])
    updates = []
    for name, plane in (("Foreground", foreground), ("Background", background)):
        target = level.find(name)
        if target is None or len(plane) != w or any(len(column) != h for column in plane):
            raise ValueError(f"{name} must have {w} columns of {h} cells")
        columns = []
        for values in plane:
            col = ET.Element("ArrayOfTerrainType")
            for terrain in values:
                if terrain not in TERRAIN:
                    raise ValueError(f"Unknown terrain {terrain!r}")
                ET.SubElement(col, "TerrainType").text = str(terrain)
            columns.append(col)
        updates.append((target, columns))
    for target, columns in updates:
        target[:] = columns


def save_campaign(path, header, root):
    """Create a new file exclusively, including the header and packed body."""
    if header.tag != "CampaignHeader" or root.tag != "Campaign":
        raise ValueError("Unexpected campaign documents")
    for level in levels(root):
        w, h = int(level.attrib["Width"]), int(level.attrib["Height"])
        for field in ("Foreground", "Background"):
            grid = level.find(field)
            if grid is None or len(grid) != w or any(len(col) != h for col in grid):
                raise ValueError(f"Incomplete {field}")
    head = ET.tostring(header, encoding="utf-8", xml_declaration=True)
    if len(head) > MAX_HEADER or b"\x1f" in head:
        raise ValueError("Invalid BFC header")
    payload = _pack(ET.tostring(root, encoding="utf-8", xml_declaration=True))
    with Path(path).open("xb") as fp:
        fp.write(head)
        fp.write(payload)


def save(path, level, name):
    header = ET.Element("CampaignHeader")
    _fields(header, name=name, author="BroGen", description="Generated locally by BroGen",
            length=1, hasBrotalityScoreboard="false", hasTimeScoreBoard="false",
            gameMode="Campaign")
    root = ET.Element("Campaign")
    _fields(root, name=name)
    ET.SubElement(root, "levels").append(level)
    _fields(root, brodownLevel=-1)
    save_campaign(path, header, root)
