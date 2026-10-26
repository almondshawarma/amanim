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

`unfold(clock, start=)` is the reveal for a diagram that should move from its first frame: a "now" sweeps along the
time axis on the scene clock, every line draws up to it, and vertices flash as it reaches them. Lines into a vertex
arrive together, and waves travel while they draw. It's the reading to use when the order of events is the point (Compton's
u-channel emits before it absorbs), and it never snaps when flow() starts, because it never pauses an updater.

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

from .glow import fader, glow, halo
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
           stroke_width: float = 4.0, phase: float = 0.0, pin: tuple[bool, bool] = (True, True)) -> VMobject:
    """A photon propagator: a wiggle snapped to whole half-waves, so it leaves and
    reaches its vertices on the line between them. `phase` slides the wave along; `pin`
    ties each end to its vertex by a node (on by default), so a travelling photon's ends
    stay put like a rope tied to a wall. A diagram pins only the ends at vertices."""
    return sine_path(start, end, wavelength=wavelength, amp=amp, snap=True, color=color,
                     stroke_width=stroke_width, phase=phase, pin=pin)


def boson(start, end, color=WHITE, cycles: int = 6, amp: float = 0.16,
          stroke_width: float = 5.0, phase: float = 0.0, pin: tuple[bool, bool] = (True, True)) -> VMobject:
    """A boson propagator: a smooth sine wiggle from start to end (W, Z), its ends pinned like a photon's."""
    return sine_path(start, end, cycles=cycles, amp=amp, snap=False, color=color,
                     stroke_width=stroke_width, phase=phase, pin=pin)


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


def line_for(kind: str, a, b, color=WHITE, *, phase: float = 0.0, pin: tuple[bool, bool] = (True, True),
             **style: Any) -> VMobject:
    """The line for one edge of `kind` (one of KINDS) from a to b. `pin` ties a wave's ends to vertices."""
    if kind in ("fermion", "antifermion"):
        return fermion(a, b, color, antiparticle=kind == "antifermion", **style)
    if kind == "photon":
        return photon(a, b, color, phase=phase, pin=pin, **style)
    if kind == "gluon":
        return gluon(a, b, color, phase=phase, **style)
    if kind == "boson":
        return boson(a, b, color, phase=phase, pin=pin, **style)
    if kind == "scalar":
        return scalar(a, b, color, **style)
    raise ValueError(f"unknown line kind {kind!r}: use one of {', '.join(KINDS)}")


class Edge(VGroup):
    """One line of a diagram: its `line`, its `halo` (or None: drawn behind the line, growing with it), its `label`
    (or None), where it runs (`start`, `end`, `kind`), and which ends are tied to vertices (`pins`)."""

    def __init__(self, kind: str, start: np.ndarray, end: np.ndarray, line: VMobject, label: Mobject | None,
                 pins: tuple[bool, bool] = (True, True), glow_behind: VGroup | None = None):
        super().__init__(*([glow_behind] if glow_behind is not None else []), line,
                         *([label] if label is not None else []))
        self.kind, self.start, self.end, self.line, self.label = kind, start, end, line, label
        self.pins, self.halo = pins, glow_behind
        self.live = False           # set by Diagram.unfold: its updaters draw and move the line


class Diagram(VGroup):
    """A laid-out diagram: `edges` (list of Edge), `dots` (name -> vertex Dot), `vertices` (name -> position), and
    the direction time runs (`time`). Build one with `diagram()`. (Not `points`: that's every Mobject's own geometry,
    and a dict there broke drawing the diagram as a whole, which `unfold` does.)"""

    def __init__(self, edges: list[Edge], dots: dict[str, Dot], points: dict[str, np.ndarray], time: np.ndarray,
                 color, style: dict[str, Any], halos: dict[str, dict[str, Any]] | None = None):
        super().__init__(*edges, *dots.values())
        self.edges, self.dots, self.vertices, self.time = edges, dots, points, time
        self._color, self._style, self._halos = color, style, halos or {}

    def when(self, p: np.ndarray) -> float:
        """How far along time a point is."""
        return float(np.dot(p, self.time))

    def in_time_order(self) -> list[Edge]:
        """Edges by when they start (the earlier of their two ends), then when they end."""
        return sorted(self.edges, key=lambda e: (min(self.when(e.start), self.when(e.end)),
                                                 max(self.when(e.start), self.when(e.end))))

    def reveal(self, *, lag: float = 0.55, line_time: float = 0.9, flash_color=None, labels: bool = True,
               run_time: float | None = None) -> Animation:
        """Draw the process in time order. Each line (with its halo) grows from its earlier end over `line_time`;
        the earliest vertex flashes as the first line leaves it, and every other vertex flashes the moment a line
        *arrives* at it, never before. Labels fade in with their lines. `lag` is how much of one line's time passes
        before the next starts; `run_time`, if given, rescales the whole reveal."""
        anims: list[Animation] = []
        flashed: set[str] = set()
        names = {tuple(np.round(p, 6)): k for k, p in self.vertices.items()}
        col = flash_color or self._color
        for e in self.in_time_order():
            forward = self.when(e.start) <= self.when(e.end)
            first, second = (e.start, e.end) if forward else (e.end, e.start)
            body = VGroup(*([e.halo] if e.halo is not None else []), e.line)
            # lag_ratio=0: the halo and its line draw together (Create's default draws a group's parts in turn)
            parts: list[Animation] = [Create(body, run_time=line_time, lag_ratio=0) if forward
                                      else _CreateBack(body, run_time=line_time, lag_ratio=0)]
            if labels and e.label is not None:
                parts.append(FadeIn(e.label, shift=0.1 * (e.label.get_center() - (e.start + e.end) / 2),
                                    run_time=line_time))
            n1, n2 = names.get(tuple(np.round(first, 6))), names.get(tuple(np.round(second, 6)))
            if n1 is not None and n1 not in flashed:          # where the process starts: flash as the line leaves
                flashed.add(n1)
                parts.append(AnimationGroup(flash(self.dots[n1], col), FadeIn(self.dots[n1], run_time=0.3)))
            if n2 is not None and n2 not in flashed:          # anywhere else: flash when the line gets there
                flashed.add(n2)
                parts.append(Succession(Wait(line_time * 0.9),
                                        AnimationGroup(flash(self.dots[n2], col), FadeIn(self.dots[n2], run_time=0.3))))
            anims.append(AnimationGroup(*parts))
        group = LaggedStart(*anims, lag_ratio=lag)
        if run_time is not None:
            group.run_time = run_time
        return group

    def unfold(self, clock: ValueTracker, *, start: float, speed: float = 1.5, flash_color=None,
               wave_speed: float = 4.0, label_fade: float = 0.4) -> VGroup:
        """The process drawn along its time axis, on `clock` (the scene's clock), with no play at all.

        A "now" sweeps along `time` from the earliest end, starting at scene time `start` and moving `speed` units
        a second. Every line is drawn from its earlier end up to now, so lines that meet at a vertex arrive
        together, and lines that leave it go together. Each vertex appears and flashes the moment now reaches it.
        Labels fade in as their line starts, and photon, boson, and gluon lines travel from their first frame.

        Read with time running left to right:
        - in Compton's s-channel, the electron and the photon arrive together, and the pair leaves together;
        - in its u-channel, the outgoing photon leaves the first vertex while the incoming one is still on its way
          to the second.

        That's one time-ordered reading of each diagram: a diagram's amplitude also includes the other order of its
        vertices (a pair made and annihilated). Say so wherever the reading matters.

        It's updaters all the way, so nothing freezes the way a Create freezes a travelling wave, and `flow(clock)`
        added later only puts sparks on the fermion lines. Returns what to add to the scene: the diagram and its
        flashes."""
        from .reaction import flare_envelope

        ends = [self.when(p) for e in self.edges for p in (e.start, e.end)]
        t0 = min(ends)
        col = flash_color or self._color

        def now() -> float:
            return t0 + speed * (clock.get_value() - start)

        flashes = VGroup()
        for e in self.edges:
            forward = self.when(e.start) <= self.when(e.end)
            w1, w2 = sorted((self.when(e.start), self.when(e.end)))
            e.live = True
            wave = e.kind in ("photon", "gluon", "boson")

            def frac(w1: float = w1, w2: float = w2) -> float:
                n = now()
                return 1.0 if w2 <= w1 and n >= w1 else float(np.clip((n - w1) / max(w2 - w1, 1e-9), 0.0, 1.0))

            if wave:
                opts = {**self._style.get(e.kind, {}), "stroke_width": e.line.get_stroke_width()}
                if e.kind in ("photon", "boson"):
                    opts["pin"] = e.pins
                rate = wave_speed * (1 if forward else -1)

                def full(e: Edge = e, opts: dict[str, Any] = opts, rate: float = rate,
                         c=e.line.get_stroke_color()) -> VMobject:
                    return line_for(e.kind, e.start, e.end, c, phase=-rate * clock.get_value(), **opts)
            else:
                still = e.line.copy()

                def full(still: VMobject = still) -> VMobject:
                    return still

            def draw(m: VMobject, full=full, frac=frac, forward: bool = forward) -> None:
                _draw_partial(m, full(), frac(), forward)
            e.line.add_updater(draw)
            if e.halo is not None:
                opts_h = self._halos.get(e.kind, {})
                still_h = e.halo.copy()

                def draw_halo(m: VGroup, full=full, frac=frac, forward: bool = forward, wave: bool = wave,
                              still_h: VGroup = still_h, opts_h: dict[str, Any] = opts_h) -> None:
                    _draw_partial(m, halo(full(), **opts_h) if wave else still_h, frac(), forward)
                e.halo.add_updater(draw_halo)
            if e.label is not None:
                # it appears when now reaches the label itself: an outgoing leg's label (past its free end) when the
                # line gets there, not when the line sets off; an internal line's at its middle
                wl = min(max(self.when(e.label.get_center()), w1), w2)
                e.label.add_updater(fader(e.label, lambda wl=wl: float(np.clip((now() - wl) / (label_fade * speed),
                                                                              0.0, 1.0))))
        for name, p in self.vertices.items():
            w = self.when(p)
            dot = self.dots[name]
            dot.add_updater(fader(dot, lambda w=w: float(np.clip((now() - w) / (0.15 * speed), 0.0, 1.0))))
            burst = glow(p, col, radius=0.07, layers=8, max_op=0.22, spread=2.2)
            h0 = burst.height
            at = start + (w - t0) / speed                  # the scene time now reaches this vertex

            def bloom(m: VGroup, at: float = at, h0: float = h0, p=p) -> None:
                age = clock.get_value() - at
                m.scale_to_fit_height(h0 * (1 + 2.0 * float(np.clip(age / 0.8, 0.0, 1.0)))).move_to(p)
            burst.add_updater(bloom)
            burst.add_updater(fader(burst, lambda at=at: flare_envelope(clock.get_value(), at, decay=0.3)))
            flashes.add(burst)
        return VGroup(self, flashes)

    def flow(self, clock: ValueTracker, *, color=None, speed: float = 0.9, spacing: float = 0.9,
             radius: float = 0.06, wave_speed: float = 4.0) -> VGroup:
        """The process in motion, driven by `clock` (seconds): sparks riding each fermion line forward in time at
        `speed` units a second, `spacing` apart; photon, boson, and gluon lines travelling (their phase advances,
        away from the earlier end). Returns the sparks; the wave lines update in place. Waves already travelling
        (an `unfold`ed diagram) are left as they are."""
        sparks = VGroup()
        for e in self.edges:
            forward = self.when(e.end) >= self.when(e.start)
            if e.kind in ("fermion", "antifermion"):
                a, b = (e.start, e.end) if forward else (e.end, e.start)
                sparks.add(ride(Line(a, b), clock, speed=speed, spacing=spacing, color=color or self._color,
                                radius=radius))
            elif e.kind in ("photon", "gluon", "boson") and not e.live:
                e.line.add_updater(_travel(e, clock, wave_speed * (1 if forward else -1), self._color, self._style))
        return sparks


def _draw_partial(target: VMobject, full: VMobject, f: float, forward: bool) -> None:
    """`target` becomes the part of `full` from its earlier end up to fraction `f` of the way (from the start if
    `forward`, else from the end). Paths are cut; a fermion's arrowhead (a Polygon) shows only once the drawn part
    has passed it, at the middle. Nothing drawn means nothing visible, not a zero-length stroke."""
    target.become(full)
    for t in target.family_members_with_points():
        if isinstance(t, Polygon):
            if f < 0.5:
                t.set_fill(opacity=0).set_stroke(opacity=0)
        elif f <= 1e-4:
            t.set_stroke(opacity=0).set_fill(opacity=0)
        elif f < 1.0:
            src = t.copy()
            t.pointwise_become_partial(src, 0.0, f) if forward else t.pointwise_become_partial(src, 1.0 - f, 1.0)


class _CreateBack(Create):
    """Create, drawn from the path's end back to its start (a line whose earlier end in time is its `end`)."""

    def _get_bounds(self, alpha: float) -> tuple[float, float]:
        return 1 - alpha, 1


def _travel(e: Edge, clock: ValueTracker, rate: float, color, style: dict[str, Any]):
    opts = {**style.get(e.kind, {}), "stroke_width": e.line.get_stroke_width()}
    if e.kind in ("photon", "boson"):
        opts["pin"] = e.pins
    col = e.line.get_stroke_color()

    def upd(m: VMobject) -> None:
        # the wave runs away from the vertex it leaves: phase decreasing along the line moves crests forward
        m.become(line_for(e.kind, e.start, e.end, col, phase=-rate * clock.get_value(), **opts))
    return upd


def diagram(vertices: dict[str, Sequence[float]], edges: Sequence[Sequence[Any]], *, color=WHITE,
            label_color=None, label_buff: float = 0.28, label_size: float = 0.8, time=RIGHT, vertex_radius=0.07,
            style: dict[str, dict[str, Any]] | None = None, tex=None,
            halos: dict[str, dict[str, Any]] | None = None) -> Diagram:
    """A Feynman diagram from named `vertices` ({"a": (x, y)}) and `edges`, each (from, to, kind[, label]): from and
    to are vertex names or points (an external leg's free end), kind is one of KINDS, and label is TeX (or a ready
    Mobject, or None). An external leg's label sits past its free end; an internal line's beside its middle, on the
    side away from the centre of the vertices.
    `style` passes options per kind ({"gluon": {"loop": 0.25}}); `tex` makes a label from a string (default MathTex).
    `halos` gives the kinds that glow, with `halo` options ({"fermion": {"max_op": 0.2}}): each such edge gets a halo
    that grows with its line in `reveal`. A wave's ends are pinned (tied by a node) only where they meet a vertex."""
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
        pins = (isinstance(a_, str), isinstance(b_, str))
        line = line_for(kind, a, b, color, **({"pin": pins} if kind in ("photon", "boson") else {}),
                        **style.get(kind, {}))
        label = None
        if text is not None:
            label = text if isinstance(text, Mobject) else make(text, label_color or color, label_size)
            wavy = 0.14 if kind in ("photon", "gluon", "boson") else 0.0
            if isinstance(a_, str) != isinstance(b_, str):        # an external leg: label it past its free end
                free, fixed = (b, a) if isinstance(a_, str) else (a, b)
                label.move_to(end_spot(free, fixed, label, label_buff))
            else:
                label.move_to(label_spot(a, b, centre, label, label_buff + wavy))
        glow_behind = halo(line, **(halos or {})[kind]) if halos and kind in halos else None
        built.append(Edge(kind, a, b, line, label, pins, glow_behind))
    dots = {k: vertex(p, color, vertex_radius) for k, p in pts.items()}
    return Diagram(built, dots, pts, _p3(time) / float(np.linalg.norm(_p3(time))), color, style, halos)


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
