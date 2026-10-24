"""
plots.py — axes, live graphs, phase space, and the Mathieu stability diagram.

Calculate what you teach, on a plot:

- ``plot_axes`` is a quiet Axes preset with its two labels, colours as arguments.
- ``live_graph`` redraws f(x, *params) every frame from ValueTrackers, so moving a
  parameter moves the curve (and anything else that reads the same trackers).
- ``rk4`` integrates any first-order system; ``phase_portrait`` draws its
  trajectories in a plane through an Axes. The trajectories are solutions, not
  sketches: a centre closes, a spiral decays at the damping rate.
- ``mathieu_trace`` / ``mathieu_stable`` / ``mathieu_diagram`` are the Paul trap's
  stability diagram, from Floquet theory: integrate u'' + (a − 2q cos 2ξ) u = 0 over
  one period π for two independent solutions; the motion is bounded when the
  monodromy matrix has |trace| < 2. Tested against the series for the region's
  edges (Abramowitz & Stegun 20.2.25).

Brand-agnostic: every colour is an argument.

    from amanim import plot_axes, live_graph, mathieu_diagram
    ax = plot_axes((0, 1, 0.2), (-0.4, 0.4, 0.2), labels=("q", "a"), color=MUTED)
    stable = mathieu_diagram(ax, color=ACCENT)
"""

from __future__ import annotations

from typing import Callable, Sequence

import numpy as np
from manim import RIGHT, UP, WHITE, Axes, MathTex, Polygon, ValueTracker, VGroup, VMobject, always_redraw


# ── axes and live graphs ──────────────────────────────────────────────────────

def plot_axes(x_range: Sequence[float], y_range: Sequence[float], *, x_length: float = 8.0,
              y_length: float = 4.5, color=WHITE, labels: tuple[str, str] | None = ("x", "y"),
              label_size: float = 32, tips: bool = False, numbers: bool = False,
              number_size: float = 24) -> Axes:
    """Axes without the clutter: no tips, no numbers unless asked, a TeX label past each
    positive end (x to the right, y above). The labels are ``.labels`` and are part of
    the group. Every number on a plot should come from data, so ticks are plain marks."""
    ax = Axes(x_range=list(x_range), y_range=list(y_range), x_length=x_length, y_length=y_length,
              axis_config={"color": color, "include_tip": tips, "include_numbers": numbers,
                           "font_size": number_size, "stroke_width": 2})
    ax.labels = VGroup()
    if labels is not None:
        lx = MathTex(labels[0], font_size=label_size, color=color).next_to(ax.x_axis.get_end(), RIGHT, buff=0.15)
        ly = MathTex(labels[1], font_size=label_size, color=color).next_to(ax.y_axis.get_end(), UP, buff=0.15)
        ax.labels.add(lx, ly)
        ax.add(ax.labels)
    return ax


def live_graph(axes: Axes, f: Callable[..., float], *params: ValueTracker, x_range: Sequence[float] | None = None,
               color=WHITE, stroke_width: float = 4.0) -> VMobject:
    """y = f(x, p1, p2, …) with each p read from its ValueTracker every frame. Animate a
    tracker and the curve follows; a DecimalNumber reading the same tracker agrees with it
    by construction. ``x_range`` is (start, end[, step]); the axes' own by default."""
    xr = list(x_range) if x_range is not None else list(axes.x_range[:2])
    return always_redraw(lambda: axes.plot(lambda x: f(x, *(p.get_value() for p in params)), x_range=xr,
                                           color=color, stroke_width=stroke_width))


# ── phase space ───────────────────────────────────────────────────────────────

def rk4(F: Callable[[np.ndarray, float], Sequence[float]], x0: Sequence[float], t_end: float, dt: float = 0.01,
        t0: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """Classical 4th-order Runge–Kutta for x' = F(x, t). Returns (ts, xs), xs one row per
    time. Fixed step; the last step is shortened to land exactly on ``t_end``."""
    n = max(1, int(np.ceil((t_end - t0) / dt - 1e-9)))
    h = (t_end - t0) / n
    xs = np.empty((n + 1, len(x0)))
    xs[0] = np.asarray(x0, dtype=float)
    ts = t0 + h * np.arange(n + 1)
    f = lambda x, t: np.asarray(F(x, t), dtype=float)  # noqa: E731
    for i in range(n):
        x, t = xs[i], ts[i]
        k1 = f(x, t)
        k2 = f(x + h / 2 * k1, t + h / 2)
        k3 = f(x + h / 2 * k2, t + h / 2)
        k4 = f(x + h * k3, t + h)
        xs[i + 1] = x + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
    return ts, xs


def phase_portrait(axes: Axes, F: Callable[[np.ndarray, float], Sequence[float]], seeds: Sequence[Sequence[float]],
                   t_end: float, dt: float = 0.01, color=WHITE, stroke_width: float = 3.0,
                   clip: bool = True) -> VGroup:
    """Trajectories of the planar system (x, y)' = F((x, y), t) from each seed, drawn
    through ``axes``. ``clip`` stops a trajectory when it leaves the axes' ranges, so an
    unstable one doesn't run off the frame. ``.paths`` holds each one's (ts, xs)."""
    (x0, x1), (y0, y1) = axes.x_range[:2], axes.y_range[:2]
    group = VGroup()
    group.paths = []
    for s in seeds:
        ts, xs = rk4(F, s, t_end, dt)
        if clip:
            inside = (xs[:, 0] >= x0) & (xs[:, 0] <= x1) & (xs[:, 1] >= y0) & (xs[:, 1] <= y1)
            stop = int(np.argmin(inside)) if not inside.all() else len(xs)
            ts, xs = ts[:max(stop, 2)], xs[:max(stop, 2)]
        group.paths.append((ts, xs))
        curve = VMobject(stroke_color=color, stroke_width=stroke_width)
        curve.set_points_smoothly([axes.c2p(x, y) for x, y in xs[:: max(1, len(xs) // 300)]])
        group.add(curve)
    return group


# ── the Mathieu equation: the Paul trap's stability diagram ───────────────────

def mathieu_trace(a, q, steps: int = 400):
    """Trace of the monodromy matrix of u'' + (a − 2q cos 2ξ) u = 0 over one period ξ ∈ [0, π].

    Its columns are the two fundamental solutions (u, u') at ξ = π, started from (1, 0)
    and (0, 1). By Floquet's theorem the solutions grow without bound when |trace| > 2
    and stay bounded when |trace| < 2. ``a`` and ``q`` may be arrays (a whole grid at
    once): every point is integrated together, so a 120 × 120 diagram takes a second,
    not minutes. Scalars in, a float out."""
    A, Q = np.broadcast_arrays(np.asarray(a, dtype=float), np.asarray(q, dtype=float))
    h = np.pi / steps
    # Two solutions side by side, each (u, u'): y1 from (1, 0), y2 from (0, 1).
    u1, v1, u2, v2 = np.ones_like(A), np.zeros_like(A), np.zeros_like(A), np.ones_like(A)

    def acc(u, t):
        return -(A - 2 * Q * np.cos(2 * t)) * u

    t = 0.0
    for _ in range(steps):                          # classical RK4 on (u, v), both solutions at once
        k1u1, k1v1, k1u2, k1v2 = v1, acc(u1, t), v2, acc(u2, t)
        th = t + h / 2
        k2u1, k2v1 = v1 + h / 2 * k1v1, acc(u1 + h / 2 * k1u1, th)
        k2u2, k2v2 = v2 + h / 2 * k1v2, acc(u2 + h / 2 * k1u2, th)
        k3u1, k3v1 = v1 + h / 2 * k2v1, acc(u1 + h / 2 * k2u1, th)
        k3u2, k3v2 = v2 + h / 2 * k2v2, acc(u2 + h / 2 * k2u2, th)
        k4u1, k4v1 = v1 + h * k3v1, acc(u1 + h * k3u1, t + h)
        k4u2, k4v2 = v2 + h * k3v2, acc(u2 + h * k3u2, t + h)
        u1 = u1 + h / 6 * (k1u1 + 2 * k2u1 + 2 * k3u1 + k4u1)
        v1 = v1 + h / 6 * (k1v1 + 2 * k2v1 + 2 * k3v1 + k4v1)
        u2 = u2 + h / 6 * (k1u2 + 2 * k2u2 + 2 * k3u2 + k4u2)
        v2 = v2 + h / 6 * (k1v2 + 2 * k2v2 + 2 * k3v2 + k4v2)
        t += h
    trace = u1 + v2
    return float(trace) if trace.ndim == 0 else trace


def mathieu_stable(a: float, q: float) -> bool:
    """Whether motion obeying u'' + (a − 2q cos 2ξ) u = 0 stays bounded (|trace| < 2).
    For a Paul trap, a radial and an axial coordinate each have their own (a, q); an ion
    is trapped only where both are stable."""
    return abs(mathieu_trace(a, q)) < 2.0


def mathieu_diagram(axes: Axes, *, q_range: Sequence[float] | None = None, a_range: Sequence[float] | None = None,
                    n: int = 120, color=WHITE, opacity: float = 0.35, edge_width: float = 2.0) -> VGroup:
    """The stable regions of the Mathieu equation in the (q, a) plane, drawn through ``axes``
    with q along x and a along y, as filled polygons from a contour of 2 − |trace| at 0.
    The ``n`` × ``n`` traces are integrated together (about a second at n = 120)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    qr = list(q_range) if q_range is not None else list(axes.x_range[:2])
    ar = list(a_range) if a_range is not None else list(axes.y_range[:2])
    qs, as_ = np.linspace(qr[0], qr[1], n), np.linspace(ar[0], ar[1], n)
    Q, A = np.meshgrid(qs, as_)
    S = 2.0 - np.abs(mathieu_trace(A, Q, steps=200))
    fig, mpl_ax = plt.subplots()
    cs = mpl_ax.contourf(Q, A, S, levels=[0.0, np.inf])
    segs = [np.asarray(p) for level in cs.allsegs for p in level if len(p) > 2]
    plt.close(fig)
    group = VGroup()
    for seg in segs:
        group.add(Polygon(*(axes.c2p(q, a) for q, a in seg), stroke_color=color, stroke_width=edge_width,
                          fill_color=color, fill_opacity=opacity))
    return group
