"""
fields.py — genuinely-calculated vector/scalar fields and their visualizers.

The philosophy: *calculate the thing you're teaching.* A field is just a callable
``f(point) -> vector`` (or ``-> scalar`` for a potential). Build one from a set of
sources and every visualizer here — arrow grids, integrated field lines,
equipotential contours, potential surfaces — derives from that single function.

The direct payoff for accelerator/trap work: the SAME engine draws a lone charge,
a dipole, and the four-rod **quadrupole** (four alternating charges), and the
quadrupole's equipotential is the saddle. Nothing is special-cased to 1/r².

Everything here is brand-agnostic: colours are arguments, never imported.

    from amanim import coulomb_field, vector_field_arrows, field_lines
    E = coulomb_field([([-1, 0], +1), ([1, 0], -1)])      # a dipole
    arrows = vector_field_arrows(E, color="#4A7FA5")
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
from manim import WHITE, Arrow, VGroup, VMobject

Point = Sequence[float]
Field = Callable[[np.ndarray], np.ndarray]
Potential = Callable[[np.ndarray], float]


def _pt(p: Point) -> np.ndarray:
    p = np.asarray(p, dtype=float)
    return np.array([p[0], p[1], 0.0]) if p.shape == (2,) else p.reshape(3)


# ── field constructors (the genuinely-calculated part) ────────────────────────

def coulomb_field(sources: Sequence[tuple[Point, float]], k: float = 1.0,
                  soft: float = 1e-9) -> Field:
    """E(p) = Σ k·q_i (p − r_i)/|p − r_i|³ for sources [(position, charge), …].
    Points away from + charges, toward − charges — superposition, exact."""
    src = [(_pt(r), float(q)) for r, q in sources]

    def E(p: Point) -> np.ndarray:
        p = _pt(p)
        out = np.zeros(3)
        for r, q in src:
            d = p - r
            n = float(np.linalg.norm(d))
            if n < soft:
                continue
            out += k * q * d / n ** 3
        return out

    return E


def gravity_field(masses: Sequence[tuple[Point, float]], G: float = 1.0) -> Field:
    """g(p) for point masses — always attractive (inward). Same math as a Coulomb
    field of negative 'charges', so a mass reuses the charge engine."""
    return coulomb_field([(r, -G * m) for r, m in masses], k=1.0)


def coulomb_potential(sources: Sequence[tuple[Point, float]], k: float = 1.0,
                      soft: float = 1e-9) -> Potential:
    """V(p) = Σ k·q_i/|p − r_i|. Its gradient is −coulomb_field; its level sets are
    the equipotentials that vector_field lines cross at right angles."""
    src = [(_pt(r), float(q)) for r, q in sources]

    def V(p: Point) -> float:
        p = _pt(p)
        s = 0.0
        for r, q in src:
            n = float(np.linalg.norm(p - r))
            if n < soft:
                continue
            s += k * q / n
        return s

    return V


def quadrupole_field(r0: float = 1.5, strength: float = 1.0) -> Field:
    """Convenience: the four-rod Paul-trap arrangement — +, −, +, − charges at
    (±r0, 0) and (0, ±r0). Near the axis this reproduces the x² − y² quadrupole."""
    return coulomb_field([
        ((+r0, 0.0), +strength), ((-r0, 0.0), +strength),
        ((0.0, +r0), -strength), ((0.0, -r0), -strength),
    ])


# ── visualizers ───────────────────────────────────────────────────────────────

def _identity_c2p(x, y, z=0.0):
    return np.array([x, y, z])


def vector_field_arrows(field: Field | None = None, *, charges=None, color=WHITE,
                        center=(0.0, 0.0), x_span: float = 7.4, y_span: float = 4.3,
                        spacing: float = 0.7, ref: float | None = None,
                        len_min: float = 0.13, len_max: float = 0.46,
                        op_min: float = 0.05, op_max: float = 0.9,
                        stroke_width: float = 2.0, skip=None, skip_radius: float = 0.5,
                        c2p=_identity_c2p) -> VGroup:
    """A grid of arrows sampling a field. Pass either an explicit `field`, or a list
    of `charges` [(position, charge), …] to build a Coulomb field from — the charge
    is honoured directly: its SIGN sets whether arrows point outward (+) or inward
    (−), its MAGNITUDE its strength. Arrow length AND opacity scale with the local
    field magnitude (normalised to `ref`, default the 85th percentile on the grid).

    When `charges` are given and `skip` is None, a `skip_radius` hole is punched
    around each one (the field diverges there). `c2p` maps data coords → scene
    points (pass axes.c2p to embed in an Axes; omit for raw coordinates).

    A lone −1 charge recovers the old radial_field; a dipole or quadrupole just works.
    """
    if field is None:
        if not charges:
            raise ValueError("vector_field_arrows needs either `field` or `charges`")
        field = coulomb_field(charges)
    if skip is None:
        skip = [((_pt(p)[0], _pt(p)[1]), skip_radius) for p, _ in (charges or [])]

    cx, cy = center
    xs = np.arange(cx - x_span, cx + x_span + 1e-9, spacing)
    ys = np.arange(cy - y_span, cy + y_span + 1e-9, spacing)
    skips = [(_pt(p)[:2], r) for p, r in skip]

    pts, vecs, mags = [], [], []
    for x in xs:
        for y in ys:
            if any(np.hypot(x - sp[0], y - sp[1]) < sr for sp, sr in skips):
                continue
            v = field((x, y))
            m = float(np.linalg.norm(v))
            if m < 1e-12:
                continue
            pts.append((x, y))
            vecs.append(v)
            mags.append(m)

    if not pts:
        return VGroup()
    ref = ref if ref is not None else float(np.percentile(mags, 85)) or 1.0

    arrows = VGroup()
    for (x, y), v, m in zip(pts, vecs, mags):
        s = min(m / ref, 1.0)
        length = len_min + (len_max - len_min) * s
        d = (v / m)[:2]
        a = Arrow(c2p(x - d[0] * length / 2, y - d[1] * length / 2),
                  c2p(x + d[0] * length / 2, y + d[1] * length / 2),
                  buff=0, color=color, stroke_width=stroke_width,
                  max_tip_length_to_length_ratio=0.28,
                  max_stroke_width_to_length_ratio=999)
        a.set_opacity(op_min + (op_max - op_min) * s)
        arrows.add(a)
    arrows.submobjects.sort(key=lambda a: float(np.linalg.norm(
        a.get_center() - c2p(cx, cy))))
    return arrows


def ring_seeds(center: Point, radius: float, n: int) -> list[tuple[float, float]]:
    """n points evenly around a circle — the natural seeds for field lines leaving
    (or entering) a charge; equal angular spacing makes line density encode 1/r."""
    c = _pt(center)
    return [(c[0] + radius * np.cos(t), c[1] + radius * np.sin(t))
            for t in np.linspace(0, 2 * np.pi, n, endpoint=False)]


def charge_seeds(charges, per_unit: float = 8.0, radius: float = 0.35,
                 min_lines: int = 4) -> list[tuple[float, float]]:
    """Field-line seeds around each charge, count ∝ |q| (Gauss's law: a 2q charge
    gets twice the lines). Ring each charge at `radius`."""
    seeds = []
    for p, q in charges:
        n = max(min_lines, int(round(per_unit * abs(q))))
        seeds += ring_seeds(p, radius, n)
    return seeds


def field_lines(field: Field | None = None, seeds: Sequence[tuple[float, float]] | None = None,
                *, charges=None, color=WHITE, ds: float = 0.06, max_steps: int = 600,
                bounds=(-8, 8, -4.5, 4.5), both_ways: bool = True, mag_cap: float = 1e3,
                stroke_width: float = 2.0, opacity: float = 0.7, per_unit: float = 8.0,
                seed_radius: float = 0.35, terminate_radius: float = 0.12,
                c2p=_identity_c2p) -> VGroup:
    """Integrate streamlines dr/ds = Ê(r) (RK4) — the *actual* field lines, not a
    stylised radial spray. A dipole gives the classic looping lines, a quadrupole
    the four-lobe pattern.

    Charge-aware: pass `charges` and the field is built from them, seeds are placed
    with count ∝ |q| (Gauss), and each line TERMINATES when it reaches a charge —
    so lines visibly leave + charges and land on − charges. Or pass an explicit
    `field` and `seeds` for full control. `both_ways` traces each seed forward and
    backward. Integration also stops at `bounds` or where |field| diverges.
    """
    if field is None:
        if not charges:
            raise ValueError("field_lines needs either `field` or `charges`")
        field = coulomb_field(charges)
    if seeds is None:
        if not charges:
            raise ValueError("field_lines needs either `seeds` or `charges`")
        seeds = charge_seeds(charges, per_unit=per_unit, radius=seed_radius)
    charge_pts = [_pt(p) for p, _ in (charges or [])]

    x0, x1, y0, y1 = bounds

    def trace(seed, sign):
        p = np.array([seed[0], seed[1], 0.0])
        pts = [p.copy()]
        for _ in range(max_steps):
            def dir_at(q):
                v = field(q)
                n = float(np.linalg.norm(v))
                return None if n < 1e-9 or n > mag_cap else sign * v / n
            k1 = dir_at(p)
            if k1 is None:
                break
            k2 = dir_at(p + 0.5 * ds * k1)
            k3 = dir_at(p + 0.5 * ds * k2) if k2 is not None else None
            k4 = dir_at(p + ds * k3) if k3 is not None else None
            step = k1 if (k2 is None or k3 is None or k4 is None) else \
                (k1 + 2 * k2 + 2 * k3 + k4) / 6
            p = p + ds * step
            if not (x0 <= p[0] <= x1 and y0 <= p[1] <= y1):
                break
            pts.append(p.copy())
            if any(float(np.linalg.norm(p - cp)) < terminate_radius for cp in charge_pts):
                break   # the line has landed on a charge
        return pts

    lines = VGroup()
    for seed in seeds:
        pts = trace(seed, +1)
        if both_ways:
            back = trace(seed, -1)
            pts = list(reversed(back)) + pts[1:]
        if len(pts) < 2:
            continue
        v = VMobject(stroke_color=color, stroke_width=stroke_width, stroke_opacity=opacity)
        v.set_points_as_corners([c2p(px, py) for px, py, _ in pts])
        lines.add(v)
    return lines


def equipotentials(potential: Potential, levels, *, color=WHITE, x_span: float = 3.3,
                   y_span: float | None = None, n: int = 220, stroke_width: float = 2.0,
                   opacity: float = 0.6, height: Callable[[float, float], float] | None = None,
                   c2p=_identity_c2p) -> VGroup:
    """Real iso-lines of `potential` via matplotlib's contour engine (no plot is
    shown). Pass `height=potential` (or any z(x,y)) to lift each contour to its own
    elevation — the 'map is the surface's skeleton' reveal. Flat (z=0) otherwise.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    y_span = x_span if y_span is None else y_span
    xs = np.linspace(-x_span, x_span, n)
    ys = np.linspace(-y_span, y_span, n)
    X, Y = np.meshgrid(xs, ys)
    Z = np.vectorize(lambda a, b: potential((a, b)))(X, Y)

    fig, ax = plt.subplots()
    cs = ax.contour(X, Y, Z, levels=list(levels))
    segs = [np.asarray(s) for lev in cs.allsegs for s in lev if len(s) > 1]
    plt.close(fig)

    # Flat map → 2-arg c2p (a 2D Axes or the default); lifted skeleton → 3-arg
    # c2p (a ThreeDAxes.c2p) with each line at its own contour height.
    if height is None:
        to_point = lambda x, y: c2p(x, y)
    else:
        to_point = lambda x, y: c2p(x, y, height(x, y))

    group = VGroup()
    for seg in segs:
        v = VMobject(stroke_color=color, stroke_width=stroke_width, stroke_opacity=opacity)
        v.set_points_as_corners([to_point(px, py) for px, py in seg])
        group.add(v)
    return group


# ---------- Gauss counting and contours (harvested from mnemosyne's gauss_flux and helmholtz clips, 2026-12-12) ----------

def surface_crossings(points: np.ndarray, outside: Callable[[np.ndarray], np.ndarray]) -> list[tuple[np.ndarray, bool]]:
    """Where a sampled path crosses a closed surface, signed: ``(point, leaving)`` for each crossing, in order.

    ``points`` is the path sampled finely, shape (N, 3); ``outside(points)`` is > 0 outside the surface and < 0 inside,
    one value per point. A crossing is a sign change between neighbouring samples, placed by linear interpolation. A
    field line may cross three times (out, in, out): the net count, +1, is what Gauss's law counts."""
    pts = np.asarray(points, dtype=float)
    f = np.asarray(outside(pts), dtype=float)
    found: list[tuple[np.ndarray, bool]] = []
    for i in np.nonzero(np.sign(f[:-1]) != np.sign(f[1:]))[0]:
        w = f[i] / (f[i] - f[i + 1])
        found.append((pts[i] + w * (pts[i + 1] - pts[i]), bool(f[i] < 0)))
    return found


def net_crossings(points: np.ndarray, outside: Callable[[np.ndarray], np.ndarray]) -> int:
    """Leaving minus entering crossings of one path: +1, 0 or -1 for a field line through a closed surface."""
    return sum(1 if leaving else -1 for _, leaving in surface_crossings(points, outside))


def contour_paths(X: np.ndarray, Y: np.ndarray, Z: np.ndarray, level: float) -> list[np.ndarray]:
    """The level-``level`` contours of a gridded scalar ``Z`` (on ``X``, ``Y`` from meshgrid) as point arrays, shape
    (n, 2) each, by matplotlib's contour engine with no figure shown. Paths of two points or fewer are dropped."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots()
    cs = ax.contour(X, Y, Z, levels=[level])
    segs = [np.asarray(s) for s in cs.allsegs[0] if len(s) > 2]
    plt.close(fig)
    return segs
