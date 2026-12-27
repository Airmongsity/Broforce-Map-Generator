"""Single-map CPU sampler for the structure model, using only NumPy and ORT.

This uses the same weights, spatial conditioning and schedule as accelerated.py.
NumPy supplies independent, seeded noise and hint streams. A seed is reproducible
within this backend, but the CPU and CUDA outputs need not be bit-identical.
"""
import math
from pathlib import Path
from threading import Lock

import numpy as np

from .common import columns, THEMES


_session = None
_lock = Lock()


def get_net():
    """Share a single CPU thread pool even if preview and generation start together."""
    global _session
    with _lock:
        if _session is None:
            import onnxruntime as ort
            options = ort.SessionOptions()
            options.intra_op_num_threads = 4
            options.inter_op_num_threads = 1
            options.add_session_config_entry("session.intra_op.allow_spinning", "0")
            _session = ort.InferenceSession(
                str(Path(__file__).with_name("layout.onnx")),
                sess_options=options, providers=["CPUExecutionProvider"])
        return _session


def _strokes(z, valid):
    solid = (z >= 3) & (z != 6) & valid
    free = ~solid & valid
    deck = ((z == 5) | (z == 7)) & valid
    rung = (z == 6) & valid
    room = (free & ((z == 1) | (z == 2))) | rung
    above = np.roll(free, -1, axis=0)
    above[-1] = False
    return solid, deck, rung, solid & above, room


def _region(z, valid):
    solid, deck, rung, _, room = _strokes(z, valid)
    levels = np.stack((solid & ~deck, room, deck, rung))
    # Exact 9x11 box averages, excluding the kernel's out-of-bounds area.
    sums = levels
    counts = []
    for axis, radius in ((1, 4), (2, 5)):
        n = sums.shape[axis]
        lo = np.maximum(0, np.arange(n) - radius)
        hi = np.minimum(n, np.arange(n) + radius + 1)
        prefix = np.cumulative_sum(sums, axis=axis, dtype=np.int32, include_initial=True)
        sums = np.take(prefix, hi, axis=axis) - np.take(prefix, lo, axis=axis)
        counts.append(hi - lo)
    area = counts[0][:, None] * counts[1]
    return np.divide(sums, area, dtype=np.float32), levels.mean((1, 2), dtype=np.float32)


def _shared_draw(random, mask, axis):
    # Draw once at the beginning of each contiguous deck or ladder.
    start = mask & ~np.roll(mask, 1, axis=axis)
    index = np.arange(mask.shape[axis], dtype=np.int32)
    if axis == 0:
        index = index[:, None]
    first = np.maximum.accumulate(np.where(start, index, 0), axis=axis)
    return np.take_along_axis(random, first, axis=axis)


def _hints(guide, valid, prob, uniform, obs):
    _, deck, rung, top, room = _strokes(guide, valid)
    ledge = top & (deck | np.roll(room, -1, axis=0))
    platform = ledge & (_shared_draw(uniform[0], ledge, 1) < prob)
    ladder = rung & (_shared_draw(uniform[1], rung, 0) < prob)
    head = np.roll(platform, 1, axis=0)
    head[0] = False
    return np.stack((platform | obs[0], ladder, head | obs[1], obs[2])).astype(np.float32)


def render(net, scenes, drafts, plans, seed, mode, anchor=None, allowed=None, steps=38):
    if len(scenes) != 1 or len(drafts) != 1 or len(plans) != 1:
        raise ValueError("CPU sampling expects one map")
    if mode not in ("coupled", "detail", "paired") or steps < 1:
        raise ValueError("Invalid sampling mode or step count")
    a, valid, hole, x, y, theme = scenes[0]
    h, w = a.shape
    if h % 4 or w % 4:
        raise ValueError("Pad the map dimensions to multiples of four")
    valid = np.asarray(valid, dtype=bool)
    hole = np.asarray(hole, dtype=bool)
    if allowed is not None:
        allowed = np.asarray(allowed, dtype=bool)
        if allowed.shape != (1, h, w, 8) or not allowed.any(-1).all():
            raise ValueError("Each cell must allow at least one role")
        deny = np.ascontiguousarray(~allowed[0].transpose(2, 0, 1))

    seed = int(seed)
    obs = np.zeros((3, h, w), bool) if anchor is None else np.array(anchor[0], dtype=bool, copy=True)
    heights = []
    if mode == "coupled":
        top, heights = columns(plans[0], hole, seed, True)
        obs[0] |= top
        obs[1] |= np.roll(top, 1, axis=0)
    guide = np.where(hole, plans[0], a)
    uniform = np.random.default_rng(seed + 99104).random((2, h, w), dtype=np.float32)
    hints = _hints(guide, valid, 1.0 if mode == "detail" else .66, uniform, obs)
    local, scene = _region(np.where(hole, drafts[0], a), valid)

    # Build the immutable input channels once and reuse the contiguous buffer.
    data = np.empty((1, 28, h, w), dtype=np.float32)
    channels = data[0]
    channels[:8] = np.where(np.arange(8)[:, None, None] == a, 1.75, -.25)
    channels[:8] *= valid
    channels[8:12] = hole, valid, x, y
    channels[13:16] = THEMES[theme, :, None, None]
    channels[16:20] = local * 2
    channels[20:24] = scene[:, None, None] * 2
    channels[24:] = hints * 1.5
    channels[16:] *= valid
    z = np.random.default_rng(seed).standard_normal((h, w, 8), dtype=np.float32)
    z = np.ascontiguousarray(z.transpose(2, 0, 1))
    active = hole & valid
    schedule = np.linspace(.997, .067, steps + 1) * np.pi / 2
    for i, (u, s) in enumerate(zip(schedule, schedule[1:])):
        channels[12] = u * 2 / np.pi
        np.copyto(channels[:8], z, where=active)
        out = net.run(["y"], {"x": data})[0][0]
        if allowed is not None:
            out[deny] = -1e4
        if i + 1 == steps:
            break
        # The final prediction consumes only logits. Earlier steps use the
        # same temperature and cosine residual as the training implementation.
        out /= .98
        out -= out.max(axis=0)
        np.exp(out, out=out)
        out /= out.sum(axis=0)
        out *= 2
        out -= .25
        residual = (z - math.cos(u) * out) / math.sin(u)
        z = math.cos(s) * out + math.sin(s) * residual
    result = np.where(hole, out.argmax(axis=0), a).astype(np.uint8)
    return result[None], hints[None], [heights]
