"""
compositing.py — the seam between amanim (Manim) and a Blender/Resolve pipeline.

Manim and Blender never share a camera rig; they agree on a **data contract**
instead. When a Manim shot uses a MovingCamera, a *fixed world point* traces a
moving, resizing path across the frame. This module exports that path as per-frame
keyframes so a Blender plate (or any composited element) can be tracked onto the
Manim render in Resolve — position and apparent size, frame by frame.

amanim writes the handoff; a pipeline like mbr reads it. amanim never imports the
pipeline, so this module stays dependency-light (numpy + stdlib) and publishable.
"""

from __future__ import annotations

import csv
import pathlib
from collections.abc import Callable, Sequence
from itertools import pairwise

import numpy as np

# A camera keyframe: (time_seconds, (center_x, center_y), frame_width_world).
# Times are relative to the start of the move; between consecutive keys the centre
# and width interpolate under `ease`.
CameraKey = tuple[float, tuple[float, float], float]


def smoothstep(a: float) -> float:
    """Cubic smoothstep a²(3 − 2a) — a dependency-free ease. NOTE: this is *close to*
    but NOT identical to Manim's `smooth` (which is sigmoid-based), so for a
    frame-exact track pass your camera's actual `rate_func` as `ease` instead."""
    return a * a * (3 - 2 * a)


def project_world_point(world_xy, cam_center, frame_width, *, px=(1920, 1080)):
    """Pixel position of a world point for ONE camera state, plus pixels-per-world.

    Manim frames stay 16:9, so the scale is isotropic: ppw = px_w / frame_width, and
    the same ppw governs both axes and any object's apparent size.
    """
    px_w, px_h = px
    ppw = px_w / frame_width
    x = px_w / 2 + (world_xy[0] - cam_center[0]) * ppw
    y = px_h / 2 - (world_xy[1] - cam_center[1]) * ppw
    return x, y, ppw


def _interp_camera(keys: Sequence[CameraKey], t: float, ease: Callable[[float], float]):
    """Camera centre and width at time t, easing within the bracketing segment."""
    if t <= keys[0][0]:
        _, c, w = keys[0]
        return c, w
    if t >= keys[-1][0]:
        _, c, w = keys[-1]
        return c, w
    for (ta, ca, wa), (tb, cb, wb) in pairwise(keys):
        if ta <= t <= tb:
            a = ease((t - ta) / (tb - ta)) if tb > ta else 0.0
            c = (ca[0] + (cb[0] - ca[0]) * a, ca[1] + (cb[1] - ca[1]) * a)
            return c, wa + (wb - wa) * a
    _, c, w = keys[-1]
    return c, w


def world_point_track(world_point, keys: Sequence[CameraKey], *, radius: float | None = None,
                      fps: int = 60, px=(1920, 1080), frame_offset: int = 0,
                      ease: Callable[[float], float] | None = None, path=None):
    """Per-frame screen track of a fixed world point across a MovingCamera move.

    `keys` is a list of camera keyframes [(t, (cx, cy), width), …], t in seconds
    relative to the start of the move. Two keys = a simple pan/zoom; more keys = a
    multi-beat move, each segment eased by `ease`. If `radius` (a world radius) is
    given, the object's apparent diameter in pixels is included too — so you can
    keyframe a composited plate's scale.

    `ease` MUST match the `rate_func` of your actual camera move or the track drifts
    mid-move. It defaults to Manim's `smooth` (the camera default); pass `linear`,
    `rush_into`, etc. if your move used those.

    Returns rows and, if `path` is given, writes them as CSV. `frame_offset` is the
    absolute frame where the move begins (a beat may run first), so the `frame`
    column is absolute in the final render.

        world_point_track(G, [(0, (0,0), 14.22), (5, (16,0), 22)],
                          radius=3.6, frame_offset=492, path="renders/globe_track.csv")
    """
    if ease is None:                       # match Manim's camera default exactly
        from manim import smooth
        ease = smooth
    wp = np.asarray(world_point, dtype=float)[:2]
    keys = sorted(keys, key=lambda k: k[0])
    dur = keys[-1][0] - keys[0][0]
    nframes = int(round(dur * fps))

    rows = []
    for i in range(nframes + 1):
        t = keys[0][0] + i / fps
        center, width = _interp_camera(keys, t, ease)
        x, y, ppw = project_world_point(wp, center, width, px=px)
        row = [frame_offset + i, round(frame_offset / fps + i / fps, 4),
               round(float(x), 1), round(float(y), 1)]
        if radius is not None:
            row.append(round(float(2 * radius * ppw), 1))
        rows.append(tuple(row))

    if path is not None:
        header = ["frame", "time_s", "x_px", "y_px"] + (["diam_px"] if radius is not None else [])
        p = pathlib.Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)
    return rows
