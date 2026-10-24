"""
feynman.py — a Feynman-diagram toolkit: line styles, a diagram builder, and the motion
that makes a diagram read as a process (particles flowing, photons travelling, vertices
flashing in time order).

Manim has no built-in for these (TikZ-Feynman is the TeX-world equivalent), so this
fills a real gap.

Line styles follow the textbook convention:
  * fermion — straight line, arrow at the MIDDLE pointing along the particle's
    flow (an antiparticle's arrow points backward: `antiparticle=True`)
  * photon  — sine wiggle with a whole number of half-waves, so it meets both
    vertices on the axis
  * boson   — sine wiggle by cycle count (W, Z)
  * gluon   — a coil (a prolate trochoid: loops on one side, both ends on the axis)
  * scalar  — dashed (the Higgs)

`diagram()` lays a whole process out from named vertices and edges, and puts each label
on the side of its line away from the diagram's centre. Its `reveal()` draws the
process in time order (time runs along `time`, left to right by default) with a flash
at each vertex as it's reached; `flow(clock)` keeps particles moving along the fermion
lines (forward in time, whatever way the arrow points: an antiparticle's arrow points
back, but it still travels forward) and the photon and gluon lines travelling, all from
one ValueTracker so the motion runs through every later play.

Colours are arguments; nothing here imports a brand.

    d = diagram({"a": (-1, 0), "b": (1, 0)}, [
        ((-3, 1.6), "a", "fermion", r"e^-"), ((-3, -1.6), "a", "antifermion", r"e^+"),
        ("a", "b", "photon", r"\\gamma"),
        ("b", (3, 1.6), "fermion", r"\\mu^-"), ("b", (3, -1.6), "antifermion", r"\\mu^+"),
    ], color=INK)
    self.play(d.reveal())
    clock = ValueTracker(0)
    self.add(d.flow(clock, color=FLOW)); self.play(clock.animate.set_value(6), run_time=6, rate_func=linear)
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
from manim import (
    RIGHT, TAU, WHITE, AnimationGroup, Animation, Create, DashedLine, Dot, FadeIn, LaggedStart, Line, Mobject,
    Polygon, Arrow, Succession, ValueTracker, VGroup, VMobject, Wait, linear,
)

from .glow import glow
from .waves import sine_path


def _p3(p) -> np.ndarray:
    p = np.asarray(p, dtype=float)
    return np.array([p[0], p[1], 0.0]) if p.shape == (2,) else p.reshape(3)


def fermion(start, end, color=WHITE, stroke_width: float = 5.0, *, arrow: str = "mid",
            tip: float = 0.24, antiparticle: bool = False) -> VMobject:
    """A fermion propagator from `start` to `end` (the way the diagram reads in
    time). The arrow sits at the midpoint, as in textbook diagrams;
    `antiparticle=True` reverses it (a positron is an electron line running
    backward). `arrow="end"` gives the old end-tipped Arrow."""
    a, b = _p3(start), _p3(end)
    if arrow == "end":
        return Arrow(start=a, end=b, buff=0, color=color, stroke_width=stroke_width,
                     max_tip_length_to_length_ratio=0.16, max_stroke_width_to_length_ratio=8)
    d = b - a
    u = d / float(np.linalg.norm(d))
    if antiparticle:
        u = -u
    n = np.array([-u[1], u[0], 0.0])
    m = (a + b) / 2
    head = Polygon(m + u * tip / 2, m - u * tip / 2 + n * tip * 0.42, m - u * tip / 2 - n * tip * 0.42,
                   color=color, fill_color=color, fill_opacity=1.0, stroke_width=0)
    return VGroup(Line(a, b, color=color, stroke_width=stroke_width), head)


def photon(start, end, color=WHITE, *, wavelength: float = 0.32, amp: float = 0.12,
           stroke_width: float = 4.0, phase: float = 0.0) -> VMobject:
    """A photon propagator: a wiggle snapped to whole half-waves, so it leaves and
    reaches its vertices on the line between them. `phase` slides the wave along."""
    return sine_path(start, end, wavelength=wavelength, amp=amp, snap=True, color=color,
                     stroke_width=stroke_width, phase=phase)


def boson(start, end, color=WHITE, cycles: int = 6, amp: float = 0.16,
          stroke_width: float = 5.0, phase: float = 0.0) -> VMobject:
    """A boson propagator: a smooth sine wiggle from start to end (W, Z)."""
    return sine_path(start, end, cycles=cycles, amp=amp, snap=False, color=color,
                     stroke_width=stroke_width, phase=phase)


def gluon(start, end, color=WHITE, *, loop: float = 0.22, radius: float = 0.13, stroke_width: float = 4.0,
          phase: float = 0.0, samples_per_loop: int = 28) -> VMobject:
    """A gluon: a coil of loops about `loop` apart (rounded to a whole number), each `radius` high, on the left of
    the direction start -> end. It's a prolate trochoid, along = L·s - r·(sin(φ+p) - sin p), across = r·(cos p -
    cos(φ+p)) with φ = 2πn·s, so it loops whenever r > L/(2πn), and both ends sit on the axis for any `phase` p, which
    rolls the coil along the line (animate it for a travelling gluon)."""
    a, b = _p3(start), _p3(end)
    d = b - a
    length = float(np.linalg.norm(d))
    if length == 0:
        raise ValueError("gluon needs two distinct points")
    n = max(2, round(length / loop))
    u = d / length
    perp = np.array([-u[1], u[0], 0.0])
    s = np.linspace(0.0, 1.0, samples_per_loop * n + 1)
    phi = TAU * n * s
    along = length * s - radius * (np.sin(phi + phase) - np.sin(phase))
    across = radius * (np.cos(phase) - np.cos(phi + phase))
    v = VMobject(stroke_color=color, stroke_width=stroke_width)
    v.set_points_smoothly([a + u * x + perp * y for x, y in zip(along, across, strict=True)])
    return v


def scalar(start, end, color=WHITE, *, dash: float = 0.14, stroke_width: float = 4.0) -> VMobject:
    """A scalar propagator (the Higgs): a dashed line."""
    return DashedLine(_p3(start), _p3(end), color=color, stroke_width=stroke_width, dash_length=dash,
                      dashed_ratio=0.55)


def vertex(point, color=WHITE, radius: float = 0.06) -> Dot:
    """An interaction vertex."""
    return Dot(_p3(point), radius=radius, color=color)


# ---------- a whole diagram ----------

KINDS = ("fermion", "antifermion", "photon", "gluon", "boson", "scalar")


def line_for(kind: str, a, b, color=WHITE, *, phase: float = 0.0, **style: Any) -> VMobject:
    """The line for one edge of `kind` (one of KINDS) from a to b."""
    if kind in ("fermion", "antifermion"):
        return fermion(a, b, color, antiparticle=kind == "antifermion", **style)
    if kind == "photon":
        return photon(a, b, color, phase=phase, **style)
    if kind == "gluon":
        return gluon(a, b, color, phase=phase, **style)
    if kind == "boson":
        return boson(a, b, color, phase=phase, **style)
    if kind == "scalar":
        return scalar(a, b, color, **style)
    raise ValueError(f"unknown line kind {kind!r}: use one of {', '.join(KINDS)}")


class Edge(VGroup):
    """One line of a diagram: its `line`, its `label` (or None), and where it runs (`start`, `end`, `kind`)."""

    def __init__(self, kind: str, start: np.ndarray, end: np.ndarray, line: VMobject, label: Mobject | None):
        super().__init__(line, *([label] if label is not None else []))
        self.kind, self.start, self.end, self.line, self.label = kind, start, end, line, label


class Diagram(VGroup):
    """A laid-out diagram: `edges` (list of Edge), `dots` (name -> vertex Dot), `points` (name -> position), and the
    direction time runs (`time`). Build one with `diagram()`."""

    def __init__(self, edges: list[Edge], dots: dict[str, Dot], points: dict[str, np.ndarray], time: np.ndarray,
                 color, style: dict[str, Any]):
        super().__init__(*edges, *dots.values())
        self.edges, self.dots, self.points, self.time = edges, dots, points, time
        self._color, self._style = color, style

    def when(self, p: np.ndarray) -> float:
        """How far along time a point is."""
        return float(np.dot(p, self.time))

    def in_time_order(self) -> list[Edge]:
        """Edges by when they start (the earlier of their two ends), then when they end."""
        return sorted(self.edges, key=lambda e: (min(self.when(e.start), self.when(e.end)),
                                                 max(self.when(e.start), self.when(e.end))))

    def reveal(self, *, lag: float = 0.35, run_time: float = 3.0, flash_color=None, labels: bool = True) -> Animation:
        """Draw the process in time order: each line grows from its earlier end, and each vertex flashes when the
        first line reaching it is drawn. Labels fade in as their lines arrive."""
        anims: list[Animation] = []
        flashed: set[str] = set()
        names = {tuple(np.round(p, 6)): k for k, p in self.points.items()}
        for e in self.in_time_order():
            first, second = (e.start, e.end) if self.when(e.start) <= self.when(e.end) else (e.end, e.start)
            group: list[Animation] = [Create(e.line) if np.allclose(first, e.start) else _CreateBack(e.line)]
            if labels and e.label is not None:
                group.append(FadeIn(e.label, shift=0.1 * (e.label.get_center() - (e.start + e.end) / 2)))
            for p in (first, second):
                name = names.get(tuple(np.round(p, 6)))
                if name is not None and name not in flashed:
                    flashed.add(name)
                    group.append(Succession(Wait(0.4 if p is second else 0.0), flash(self.dots[name], flash_color
                                                                                       or self._color)))
                    group.append(FadeIn(self.dots[name]))
            anims.append(AnimationGroup(*group))
        return LaggedStart(*anims, lag_ratio=lag, run_time=run_time)

    def flow(self, clock: ValueTracker, *, color=None, speed: float = 0.9, spacing: float = 0.9,
             radius: float = 0.06, wave_speed: float = 4.0) -> VGroup:
        """The process in motion, driven by `clock` (seconds): sparks riding each fermion line forward in time at
        `speed` units a second, `spacing` apart; photon, boson, and gluon lines travelling (their phase advances,
        away from the earlier end). Returns the sparks; the wave lines update in place."""
        sparks = VGroup()
        for e in self.edges:
            forward = self.when(e.end) >= self.when(e.start)
            if e.kind in ("fermion", "antifermion"):
                a, b = (e.start, e.end) if forward else (e.end, e.start)
                sparks.add(ride(Line(a, b), clock, speed=speed, spacing=spacing, color=color or self._color,
                                radius=radius))
            elif e.kind in ("photon", "gluon", "boson"):
                e.line.add_updater(_travel(e, clock, wave_speed * (1 if forward else -1), self._color, self._style))
        return sparks


class _CreateBack(Create):
    """Create, drawn from the path's end back to its start (a line whose earlier end in time is its `end`)."""

    def _get_bounds(self, alpha: float) -> tuple[float, float]:
        return 1 - alpha, 1


def _travel(e: Edge, clock: ValueTracker, rate: float, color, style: dict[str, Any]):
    opts = {**style.get(e.kind, {}), "stroke_width": e.line.get_stroke_width()}
    col = e.line.get_stroke_color()

    def upd(m: VMobject) -> None:
        # the wave runs away from the vertex it leaves: phase decreasing along the line moves crests forward
        m.become(line_for(e.kind, e.start, e.end, col, phase=-rate * clock.get_value(), **opts))
    return upd


def diagram(vertices: dict[str, Sequence[float]], edges: Sequence[Sequence[Any]], *, color=WHITE,
            label_color=None, label_buff: float = 0.28, label_size: float = 0.8, time=RIGHT, vertex_radius=0.07,
            style: dict[str, dict[str, Any]] | None = None, tex=None) -> Diagram:
    """A Feynman diagram from named `vertices` ({"a": (x, y)}) and `edges`, each (from, to, kind[, label]): from and
    to are vertex names or points (an external leg's free end), kind is one of KINDS, and label is TeX (or a ready
    Mobject, or None). An external leg's label sits past its free end; an internal line's beside its middle, on the
    side away from the centre of the vertices.
    `style` passes options per kind ({"gluon": {"loop": 0.25}}); `tex` makes a label from a string (default MathTex)."""
    style = style or {}
    pts = {k: _p3(v) for k, v in vertices.items()}
    centre = np.mean(list(pts.values()), axis=0) if pts else np.zeros(3)
    make = tex or _mathtex
    built: list[Edge] = []
    for spec in edges:
        a_, b_, kind = spec[0], spec[1], spec[2]
        text = spec[3] if len(spec) > 3 else None
        a = pts[a_] if isinstance(a_, str) else _p3(a_)
        b = pts[b_] if isinstance(b_, str) else _p3(b_)
        line = line_for(kind, a, b, color, **style.get(kind, {}))
        label = None
        if text is not None:
            label = text if isinstance(text, Mobject) else make(text, label_color or color, label_size)
            wavy = 0.14 if kind in ("photon", "gluon", "boson") else 0.0
            if isinstance(a_, str) != isinstance(b_, str):        # an external leg: label it past its free end
                free, fixed = (b, a) if isinstance(a_, str) else (a, b)
                label.move_to(end_spot(free, fixed, label, label_buff))
            else:
                label.move_to(label_spot(a, b, centre, label, label_buff + wavy))
        built.append(Edge(kind, a, b, line, label))
    dots = {k: vertex(p, color, vertex_radius) for k, p in pts.items()}
    return Diagram(built, dots, pts, _p3(time) / float(np.linalg.norm(_p3(time))), color, style)


def label_spot(a: np.ndarray, b: np.ndarray, centre: np.ndarray, label: Mobject, buff: float) -> np.ndarray:
    """Where a label goes: beside the line's middle, on the side away from `centre`, far enough that the label's
    box clears the line by `buff`."""
    mid = (a + b) / 2
    d = b - a
    n = np.array([-d[1], d[0], 0.0]) / max(float(np.linalg.norm(d)), 1e-9)
    if np.dot(n, mid - centre) < 0 or (abs(np.dot(n, mid - centre)) < 1e-9 and n[1] < 0):
        n = -n
    half = abs(n[0]) * label.width / 2 + abs(n[1]) * label.height / 2   # the box's reach along n
    return mid + n * (buff + half)


def end_spot(free: np.ndarray, fixed: np.ndarray, label: Mobject, buff: float) -> np.ndarray:
    """Where an external leg's label goes: past its free end, along the leg, its box clearing the end by `buff`."""
    u = (free - fixed) / max(float(np.linalg.norm(free - fixed)), 1e-9)
    half = abs(u[0]) * label.width / 2 + abs(u[1]) * label.height / 2
    return free + u * (buff + half)


def _mathtex(text: str, color, size: float) -> Mobject:
    from manim import MathTex
    return MathTex(text, color=color).scale(size)


# ---------- motion ----------

def ride(path: VMobject, clock: ValueTracker, *, speed: float = 0.9, spacing: float = 0.9, color=WHITE,
         radius: float = 0.045, n: int | None = None) -> VGroup:
    """Glowing sparks moving along `path` from its start to its end at `speed` units per unit of `clock`, `spacing`
    apart, wrapping around. Each is a small hot dot in a soft halo (`glow`), which a bloom pass (amanim.post) turns
    into a real light."""
    length = _length(path)
    count = n if n is not None else max(1, int(length / spacing))
    sparks = VGroup(*(spark(color, radius) for _ in range(count)))

    def upd(group: VGroup) -> None:
        shift = clock.get_value() * speed / length
        for k, s in enumerate(group):
            s.move_to(path.point_from_proportion((k / count + shift) % 1.0))

    sparks.add_updater(upd)
    upd(sparks)
    return sparks


def spark(color=WHITE, radius: float = 0.045) -> VGroup:
    """A point of light: a white-hot core in a halo of `color`."""
    return VGroup(glow((0, 0, 0), color, radius=radius * 1.2, layers=6, max_op=0.3, spread=2.6),
                  Dot(radius=radius, color=color).set_fill(WHITE, opacity=0.9).set_stroke(color, 2, opacity=0.8))


def flash(at: Mobject | Sequence[float], color=WHITE, *, radius: float = 0.07, grow: float = 3.0,
          run_time: float = 0.8) -> Animation:
    """A burst of light at a vertex: a soft halo that swells to `grow`× and fades, for the moment an interaction
    happens."""
    centre = at.get_center() if isinstance(at, Mobject) else _p3(at)
    burst = glow(centre, color, radius=radius, layers=8, max_op=0.22, spread=2.2)
    return _Burst(burst, grow, run_time=run_time)


class _Burst(Animation):
    """Swell fast, fade slowly. Each layer keeps its own opacity, scaled down together, so the glow's falloff (bright
    middle, faint rim) survives the fade."""

    def __init__(self, mob: VGroup, grow: float, **kw: Any):
        super().__init__(mob, rate_func=linear, remover=True, introducer=True, **kw)
        self.grow, self.base = grow, mob.copy()
        self.opacities = [m.get_fill_opacity() for m in self.base]

    def interpolate_mobject(self, alpha: float) -> None:
        m = self.base.copy().scale(1 + (self.grow - 1) * (1 - (1 - alpha) ** 3))
        for layer, op in zip(m, self.opacities, strict=True):
            layer.set_fill(opacity=op * (1 - alpha) ** 1.5)
        self.mobject.become(m)


def _length(path: VMobject) -> float:
    pts = np.array([path.point_from_proportion(t) for t in np.linspace(0, 1, 64)])
    return float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())
