"""One optional event plan per final BFC, scoped to a single generation request."""
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from . import mission, objectives

_active = ContextVar("brogen_scripts", default=None)


def validate(mode):
    if mode not in ("off", "guide", "boss", "trap"):
        raise ValueError("未知的触发器选项。")


@contextmanager
def request(mode):
    validate(mode)
    token = _active.set(None if mode == "off" else (mode, {}))
    try:
        yield
    finally:
        _active.reset(token)


def enabled():
    return _active.get() is not None


def prepare(path, level, grid, objects, theme, plan):
    """Called on a fresh generated map, before serialization, hashing or preview."""
    if len(level.find("TriggerList")):
        raise ValueError("不能覆盖已有的关卡脚本。")
    if not enabled():
        return
    from . import events, event_codec
    mode, records = _active.get()
    start, = [(int(o["x"]), int(o["y"])) for o in objects if o["type"] == "SpawnPoint"]
    (flag, _), = objectives.links(objects)
    goal = tuple(map(int, flag))
    if plan is None or tuple(plan["start"]) != start or tuple(plan["goal"]) != goal:
        raise ValueError("关卡起终点与实际物件不符。")
    report = mission.check(grid, plan, objects, theme)
    scene = dict(objects=objects, plan=dict(plan, theme=theme), theme=theme)
    actions, reason = events.plan(grid, scene, start, goal, mode, mission=report)
    if actions:
        allowed = "Collapse" if mode == "trap" else "CameraMove"
        if len(actions) != 1 or {a["kind"] for a in actions[0]["actions"]} != {allowed}:
            raise ValueError("触发器类型与所选用途不符。")
        event_codec.write(level, actions)
    records[Path(path).resolve()] = (actions, dict(
        mode=mode, status="added" if actions else "skipped", reason=reason))


def verify(path, level):
    """Compare every serialized action with its plan, including intentionally empty cases."""
    if not enabled():
        if len(level.find("TriggerList")):
            raise ValueError("未开启触发器，导出文件中却有脚本。")
        return dict(mode="off", status="off", reason="")
    from . import event_codec
    record = _active.get()[1].get(Path(path).resolve())
    if record is None or event_codec.read(level) != record[0]:
        raise ValueError("关卡触发器与生成记录不一致。")
    return record[1]
