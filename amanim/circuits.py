"""
circuits.py — circuit symbols, and current you can watch.

Harvested from mnemosyne's mesh-matrix clip (its ``# harvest:`` mark): a resistor
zigzag and a battery cell between two points, so a circuit is drawn from its node
coordinates. ``flow_dots`` moves dots along a wire at a speed proportional to the
current through it, backwards when the current is negative, all driven by one
ValueTracker so the flow keeps going through every later animation.

Brand-agnostic: every colour is an argument.

    from amanim import resistor, cell, flow_dots
    clock = ValueTracker(0)
    r = resistor(a, b, color=INK)
    dots = flow_dots(Line(a, b), clock, current=2.0, color=FLOW)
    self.add(r, dots)
    self.play(clock.animate.set_value(4), run_time=4, rate_func=linear)
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from manim import WHITE, Dot, Line, MathTex, ValueTracker, VGroup, VMobject


def _p3(p) -> np.ndarray:
    p = np.asarray(p, dtype=float)
    return np.array([p[0], p[1], 0.0]) if p.shape == (2,) else p.reshape(3)


def _frame(a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The unit vector from a to b, and its left-hand normal."""
    u = (b - a) / np.linalg.norm(b - a)
    return u, np.array([-u[1], u[0], 0.0])


def resistor(a, b, *, teeth: int = 6, amp: float = 0.17, span: float = 0.9, color=WHITE,
             stroke_width: float = 4.0) -> VMobject:
    """Wire, zigzag, wire, from a to b: the zigzag is ``span`` long, centered."""
    a, b = _p3(a), _p3(b)
    u, n = _frame(a, b)
    mid = (a + b) / 2
    start, step = mid - span / 2 * u, span / teeth
    pts = [a, start] + [start + (k + 0.5) * step * u + (amp if k % 2 == 0 else -amp) * n for k in range(teeth)] \
        + [mid + span / 2 * u, b]
    return VMobject(color=color, stroke_width=stroke_width).set_points_as_corners(pts)


def cell(a, b, plus_toward_b: bool = True, *, color=WHITE, stroke_width: float = 4.0, plus_color=None,
         plus_size: float = 32) -> VGroup:
    """A battery on the segment a–b: the long thin plate is +, the short thick one −.
    The + sign goes on the side away from the left normal of a→b (draw the loop so
    that's inside it, and the value label outside). ``plus_size=0`` leaves it off."""
    a, b = _p3(a), _p3(b)
    u, n = _frame(a, b)
    mid, gap = (a + b) / 2, 0.11
    pos, neg = (mid + gap * u, mid - gap * u) if plus_toward_b else (mid - gap * u, mid + gap * u)
    long_ = Line(pos - 0.34 * n, pos + 0.34 * n, color=color, stroke_width=stroke_width)
    short = Line(neg - 0.17 * n, neg + 0.17 * n, color=color, stroke_width=2.25 * stroke_width)
    wires = VGroup(Line(a, mid - gap * u, color=color, stroke_width=stroke_width),
                   Line(mid + gap * u, b, color=color, stroke_width=stroke_width))
    group = VGroup(wires, long_, short)
    if plus_size:
        group.add(MathTex("+", font_size=plus_size, color=plus_color or color)
                  .move_to(pos + 0.12 * (pos - mid) / gap - 0.5 * n))
    return group


def wire(*points, color=WHITE, stroke_width: float = 4.0) -> VMobject:
    """A wire through the points, with square corners: also a path for ``flow_dots``."""
    return VMobject(color=color, stroke_width=stroke_width).set_points_as_corners([_p3(p) for p in points])


def flow_dots(path: VMobject, clock: ValueTracker, current: float, *, n: int | None = None, spacing: float = 0.55,
              speed: float = 0.35, color=WHITE, radius: float = 0.06) -> VGroup:
    """Dots moving along ``path`` at ``speed × current`` frame units per unit of ``clock``.

    Positive current runs from the path's start to its end, negative runs back.
    Dots are ``spacing`` apart (or ``n`` of them), so a short and a long branch with the
    same current look the same: speed carries the current, density doesn't. Zero
    current shows still dots. The group has an updater; the first frame is placed
    already (house rule: place before fading in)."""
    length = _length(path)
    count = n if n is not None else max(2, int(length / spacing))
    dots = VGroup(*(Dot(radius=radius, color=color) for _ in range(count)))

    def ride(group: VGroup) -> None:
        shift = clock.get_value() * speed * current / length
        for k, d in enumerate(group):
            d.move_to(path.point_from_proportion((k / count + shift) % 1.0))

    dots.add_updater(ride)
    ride(dots)
    return dots


def _length(path: VMobject) -> float:
    pts = np.array([path.point_from_proportion(t) for t in np.linspace(0, 1, 64)])
    return float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())


def branch_currents(incidence: Sequence[Sequence[float]], conductance: Sequence[float],
                    sources: Sequence[float], ground: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Solve a resistor network from its graph: A (edges × nodes, −1 where an edge
    leaves a node, +1 where it enters), the edge conductances C, and a source emf b in
    each edge (pushing current along the edge's direction).

    Ohm with sources, y = C(b − Ax), and KCL, Aᵀy = 0, give AᵀCA x = AᵀCb (Strang's
    framework). Node ``ground`` is held at 0 V. Returns (node potentials x, edge
    currents y), so the animation's speeds come from the circuit, never typed in."""
    A = np.asarray(incidence, dtype=float)
    C = np.diag(np.asarray(conductance, dtype=float))
    b = np.asarray(sources, dtype=float)
    K, f = A.T @ C @ A, A.T @ C @ b
    keep = [i for i in range(A.shape[1]) if i != ground]
    x = np.zeros(A.shape[1])
    x[keep] = np.linalg.solve(K[np.ix_(keep, keep)], f[keep])
    return x, C @ (b - A @ x)
