"""Read an existing campaign without trusting generated-map sidecars."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

import portable_bfc as bfc
import portable_render as renderer


def _read(path):
    with Path(path).open("rb") as stream:
        data = stream.read(bfc.MAX_FILE + 1)
    if len(data) > bfc.MAX_FILE:
        raise ValueError("战役文件过大，无法预览。")
    try:
        # Older authoring tools can leave uncompressed Campaign XML.
        if bfc.HEADER_END not in data:
            if len(data) > bfc.MAX_BODY:
                raise ValueError("Campaign exceeds the local export size limit")
            campaign = bfc._xml(data, "Campaign")
        else:
            campaign = bfc.loads(data)
    except ValueError as exc:
        if "size limit" in str(exc):
            raise ValueError(f"战役内容超过 {bfc.MAX_BODY // 1048576} MiB，无法预览。") from exc
        raise ValueError("无法读取战役，请检查文件是否完整或格式是否支持。") from exc
    maps = bfc.levels(campaign)
    if not maps:
        raise ValueError("战役里没有关卡。")
    return data, maps


def _info(m):
    try:
        w, h = int(m.get("Width")), int(m.get("Height"))
    except (TypeError, ValueError) as exc:
        raise ValueError("关卡尺寸无效。") from exc
    return dict(theme=m.findtext("theme") or "", w=w, h=h)


def describe(path):
    # A campaign's header may still list the previous number of levels.
    _, maps = _read(path)
    return [dict(level=i, **_info(m)) for i, m in enumerate(maps, 1)]


def render(path, level, folder):
    data, maps = _read(path)
    if type(level) is not int or not 1 <= level <= len(maps):
        raise ValueError(f"请选择第 1 到 {len(maps)} 关。")
    m = maps[level - 1]
    info = _info(m)
    w, h = info["w"], info["h"]
    if not (1 <= w <= bfc.MAX_WIDTH and 1 <= h <= bfc.MAX_HEIGHT):
        raise ValueError(f"关卡尺寸 {w} × {h} 超出预览范围。")
    for name in ("Foreground", "Background"):
        plane = m.find(name)
        if plane is None or len(plane) != w or any(len(col) != h or
                any(not tile.text for tile in col) for col in plane):
            raise ValueError("关卡的前景或背景数据不完整。")
    native = bool(os.environ.get("BFC_RENDER_DIR"))
    if not native and info["theme"] not in renderer.PALETTES:
        raise ValueError("离线结构预览暂不支持此关卡主题。")
    objects = []
    repack = bfc.HEADER_END not in data
    # Preserve authored order, including decorations and out-of-bounds actors.
    for obj in m.findall("./DoodadList/DoodadInfo"):
        if not obj.findtext("type"):
            raise ValueError("物件缺少类型。")
        try:
            objects.append(dict(type=obj.findtext("type"), variation=int(obj.findtext("variation", "0")),
                                x=int(obj.findtext("position/c")), y=int(obj.findtext("position/r"))))
        except (TypeError, ValueError) as exc:
            raise ValueError("物件的位置或变体无效。") from exc
        if obj.find("variation") is None:
            ET.SubElement(obj, "variation").text = "0"
            repack = True
    for tag in ("DoodadList", "TriggerList"):
        if m.find(tag) is None:
            ET.SubElement(m, tag)
            repack = True

    # Both renderers reopen their input. Isolate a bounded snapshot so even a
    # stale or malformed neighboring .scene.json cannot affect this preview.
    with TemporaryDirectory(dir=folder) as temp:
        work = Path(temp)
        source = work / "source.bfc"
        if repack and not native:
            bfc.save(source, m, "Preview")
            index = 1
        else:
            source.write_bytes(data)
            index = level
        job = renderer.Job(source, index, name="map", full=True)
        renderer.render_many([job], work)
        (work / "map.png").replace(Path(folder) / "map.png")
    title = Path(path).stem + (f" · 第 {level} 关" if len(maps) > 1 else "")
    return dict(**info, actualWeather=m.findtext("weatherType") or "NoChange",
                objects=objects, title=title)
