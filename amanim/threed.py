"""
threed.py — 3D views you compute instead of guess, and cheap 3D shapes.

The rule is the library's rule, applied to the camera: *calculate what you teach.*
A guessed "nice" angle can lie inside the plane you're showing and draw it as a
line. So a view is computed from the geometry:

- ``oblique_view(normal)`` looks at a plane from a fixed angle off its normal
  (54° by default): the plane reads as a plane, and its normal line still shows
  most of its length.
- ``edge_on_view(normal, line_dir)`` looks along the plane, perpendicular to both
  the normal and ``line_dir``. The plane collapses to a line, the normal shows at
  full length, and a right angle between the normal and ``line_dir`` is drawn as
  90°: the only view where it looks like one.

Views come back as ``View(phi, theta)``, ManimCE's camera angles, so
``self.move_camera(*view)`` and ``self.set_camera_orientation(*view)`` take them.

The shapes are VMobjects, not Surfaces: a ThreeDScene redraws every mobject on
every frame while the camera moves, and a Surface is hundreds of shaded faces. A
tilted plane reads as tilted from its grid, not from shading (``plane_patch``), a
surface reads from its wireframe (``wireframe``), and an arrow is a line with a
crossed tip (``vec3``) unless you ask for a solid one.

Brand-agnostic: every colour is an argument.

    from amanim import oblique_view, edge_on_view, plane_patch, vec3
    n = (1, 1, 1)
    self.set_camera_orientation(*oblique_view(n))
    plane = plane_patch(n, color=ACCENT)
"""

from __future__ import annotations

from typing import Callable, NamedTuple, Sequence

import numpy as np
from manim import (DEGREES, ORIGIN, PI, WHITE, Arrow, Arrow3D, DashedLine, Line, Polygon, VGroup,
                   VMobject)

Vec = Sequence[float] | np.ndarray

# Where views come from unless you say otherwise: in front of the x-z plane, a
# little to the right and above, the way 3D axes are usually drawn (z up,
# x toward the viewer's right, y going back into the screen).
TOWARD = (0.55, -0.75, 0.45)


class View(NamedTuple):
    """ManimCE camera angles in radians: phi from +z, theta around z from +x."""
    phi: float
    theta: float


def _unit(v: Vec) -> np.ndarray:
    v = np.asarray(v, dtype=float).reshape(3)
    n = float(np.linalg.norm(v))
    if n < 1e-12:
        raise ValueError("zero vector")
    return v / n


def _any_perpendicular(n: np.ndarray) -> np.ndarray:
    seed = np.array([0.0, 0.0, 1.0]) if abs(n[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    return _unit(np.cross(n, seed))


# ── the camera ────────────────────────────────────────────────────────────────

def view_direction(view: View | Sequence[float]) -> np.ndarray:
    """The unit vector from the origin toward the camera for ``(phi, theta)``.
    It matches ManimCE's ThreeDCamera: phi from +z, theta around z from +x."""
    phi, theta = view[0], view[1]
    return np.array([np.sin(phi) * np.cos(theta), np.sin(phi) * np.sin(theta), np.cos(phi)])


def view_from(direction: Vec) -> View:
    """The camera angles that look at the origin from ``direction``."""
    d = _unit(direction)
    phi = float(np.arccos(np.clip(d[2], -1.0, 1.0)))
    theta = float(np.arctan2(d[1], d[0])) if np.hypot(d[0], d[1]) > 1e-9 else -PI / 2
    return View(phi, theta)


def screen_axes(view: View | Sequence[float]) -> tuple[np.ndarray, np.ndarray]:
    """The world directions that point right and up on screen in this view
    (orthographic; ManimCE's perspective only scales them a little)."""
    phi, theta = view[0], view[1]
    right = np.array([-np.sin(theta), np.cos(theta), 0.0])
    up = np.cross(view_direction(view), right)
    return right, up


def project(v: Vec, view: View | Sequence[float]) -> np.ndarray:
    """Where the vector ``v`` points on screen, as (x, y): how long and which way it's drawn."""
    right, up = screen_axes(view)
    v = np.asarray(v, dtype=float).reshape(3)
    return np.array([v @ right, v @ up])


def nudge(view: View | Sequence[float], right: float = 0.0, up: float = 0.0) -> np.ndarray:
    """The world offset that moves a camera-facing label ``right`` and ``up`` on screen
    in this view (times the camera's zoom). For a label on its own line: x_n lies
    along N(A), so ``x_n``'s label goes at ``xn + nudge(view, up=-0.4)``, beside the line."""
    r, u = screen_axes(view)
    return right * r + up * u


def apparent_angle(u: Vec, v: Vec, view: View | Sequence[float]) -> float:
    """The angle between ``u`` and ``v`` as drawn in this view, in radians.
    Equal to their true angle only when both lie in the screen plane."""
    a, b = project(u, view), project(v, view)
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na < 1e-12 or nb < 1e-12:
        return 0.0
    return float(np.arccos(np.clip(a @ b / (na * nb), -1.0, 1.0)))


def facing(normal: Vec, view: View | Sequence[float]) -> float:
    """How squarely a plane faces the camera: 1 face-on, 0 edge-on (it draws as a line)."""
    return float(abs(_unit(normal) @ view_direction(view)))


def oblique_view(normal: Vec, angle: float = 54 * DEGREES, toward: Vec = TOWARD, show: Sequence[Vec] = (),
                 phi_range: tuple[float, float] = (10 * DEGREES, 85 * DEGREES)) -> View:
    """A view ``angle`` off the plane's normal: the plane shows as a plane.

    At 54° the plane is drawn at cos 54° ≈ 0.6 of its size and the normal line at
    sin 54° ≈ 0.8 of its length, so both read. Of all the views at that angle it
    returns the one closest to ``toward`` (the usual 3D-axes view), on the side of
    the plane ``toward`` is on.

    ``show``: vectors that must also read (the x being split, the Ax it lands on).
    Then it returns the view on that cone that draws them clearest, as
    ``clear_view`` scores it, with the camera above (phi in ``phi_range``) and on
    ``toward``'s side of the axes (within about 70° of it). A view
    picked for the plane alone can look nearly along such a vector and draw it as
    a stub."""
    n = _unit(normal)
    t = _unit(toward)
    if n @ t < 0:
        n = -n
    if show:
        vs = [np.asarray(v, dtype=float).reshape(3) for v in show]
        u = _any_perpendicular(n)
        w2 = np.cross(n, u)
        best, best_score = None, -np.inf
        for side in (n, -n):
            for psi in np.linspace(0, 2 * PI, 144, endpoint=False):
                view = view_from(np.cos(angle) * side + np.sin(angle) * (np.cos(psi) * u + np.sin(psi) * w2))
                # Camera above, and on the usual side of the axes: a clear view from behind them reads backwards.
                if not phi_range[0] <= view.phi <= phi_range[1] or view_direction(view) @ t < 0.3:
                    continue
                score = _clarity(vs, view) + 1e-3 * float(view_direction(view) @ t)
                if score > best_score:
                    best, best_score = view, score
        if best is not None:
            return best
    w = t - (t @ n) * n
    w = _unit(w) if np.linalg.norm(w) > 1e-9 else _any_perpendicular(n)
    return view_from(np.cos(angle) * n + np.sin(angle) * w)


def edge_on_view(normal: Vec, line_dir: Vec | None = None, toward: Vec = TOWARD) -> View:
    """A view along the plane: it collapses to a line, and its normal shows at full length.

    With ``line_dir`` (a direction in the plane, or any direction: its part in the
    plane is used), the view is also perpendicular to it, so the right angle between
    the normal and ``line_dir`` is drawn as 90°. Without it, the in-plane view
    closest to ``toward``."""
    n = _unit(normal)
    t = _unit(toward)
    if line_dir is None:
        d = t - (t @ n) * n
        d = _unit(d) if np.linalg.norm(d) > 1e-9 else _any_perpendicular(n)
    else:
        u = np.asarray(line_dir, dtype=float).reshape(3)
        u = u - (u @ n) * n
        d = _unit(np.cross(n, _unit(u)))
        if d @ t < 0:
            d = -d
    return view_from(d)


def clear_view(*vectors: Vec, toward: Vec = TOWARD, phi_range: tuple[float, float] = (20 * DEGREES, 80 * DEGREES),
               steps: int = 72) -> View:
    """The view where the vectors' drawn directions are most spread out: no two
    collapse onto one screen line, and none is seen end-on.

    For a matrix acting on space, pass the basis and the columns, so both the cube
    and what it becomes read in one view (a nice-looking angle can stack two
    columns on one line and flatten the parallelepiped). It maximizes the smallest
    angle between any two drawn directions, weighted by how much of each vector's
    length survives; ties go to the view nearest ``toward``. A grid search, so it is
    exact to a few degrees; keep phi in ``phi_range`` (from above, not overhead)."""
    vs = [np.asarray(v, dtype=float).reshape(3) for v in vectors]
    if len(vs) < 2:
        raise ValueError("clear_view needs at least two vectors")
    t = _unit(toward)
    best, best_score = View(0.0, 0.0), -np.inf
    for phi in np.linspace(phi_range[0], phi_range[1], steps // 4 + 1):
        for theta in np.linspace(-PI, PI, steps, endpoint=False):
            view = View(float(phi), float(theta))
            score = _clarity(vs, view) + 1e-3 * float(view_direction(view) @ t)
            if score > best_score:
                best, best_score = view, score
    return best


def _clarity(vs: list[np.ndarray], view: View) -> float:
    """How well a view draws these vectors: the smallest angle between two of them on screen (as lines), scaled down
    when any keeps under 60% of its length. One vector: just how much of its length it keeps."""
    flat = [project(v, view) for v in vs]
    keep = min(float(np.linalg.norm(f) / np.linalg.norm(v)) for f, v in zip(flat, vs))
    if len(vs) == 1:
        return keep
    spread = min(_screen_angle(a, b) for i, a in enumerate(flat) for b in flat[i + 1:])
    return spread * min(1.0, keep / 0.6)


def _screen_angle(a: np.ndarray, b: np.ndarray) -> float:
    """The angle between two drawn directions as lines (0 to 90°): a and −a are the same line."""
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na < 1e-9 or nb < 1e-9:
        return 0.0
    c = abs(float(a @ b)) / (na * nb)
    return float(np.arccos(min(1.0, c)))


def orbit_to(theta_now: float, theta_goal: float, turns: int = 0, direction: int = 1) -> float:
    """The theta to animate to so the camera orbits ``direction`` (+1 counter-
    clockwise from above, −1 clockwise) and stops exactly on ``theta_goal`` after
    ``turns`` extra full turns. ``move_camera`` goes straight to whatever number it
    gets, so the unwrapping is what makes it orbit."""
    step = (theta_goal - theta_now) % (2 * PI) if direction > 0 else -((theta_now - theta_goal) % (2 * PI))
    return theta_now + step + direction * 2 * PI * turns


# ── shapes ────────────────────────────────────────────────────────────────────

def plane_basis(normal: Vec) -> tuple[np.ndarray, np.ndarray]:
    """Two orthonormal vectors spanning the plane ⟂ ``normal``, b1 × b2 = n̂.
    b1 is horizontal (⟂ z) whenever the plane isn't, so a grid on it has level lines."""
    n = _unit(normal)
    b1 = _unit(np.cross([0.0, 0.0, 1.0], n)) if np.hypot(n[0], n[1]) > 1e-9 else np.array([1.0, 0.0, 0.0])
    return b1, np.cross(n, b1)


def plane_patch(normal: Vec, size: float = 4.0, *, grid: bool = True, lines: int = 6, color=WHITE,
                opacity: float = 0.22, grid_opacity: float = 0.4, stroke_width: float = 1.5,
                center: Vec = ORIGIN) -> VGroup:
    """A square piece of the plane ⟂ ``normal``, ``size`` on a side, with a grid.

    The grid is what makes a tilted plane read as tilted: a flat fill looks like a
    flat shape. The patch keeps its basis as ``.b1``/``.b2`` (in-plane, b1 level),
    ``.normal``, and its parts as ``.sheet`` and ``.grid``, so labels and right
    angles can be placed on it. A subspace has no corners: keep the patch big
    enough that its edges sit outside the action."""
    b1, b2 = plane_basis(normal)
    c = np.asarray(center, dtype=float).reshape(3)
    h = size / 2
    corners = [c + h * (sx * b1 + sy * b2) for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
    sheet = Polygon(*corners, color=color, fill_color=color, fill_opacity=opacity, stroke_width=stroke_width,
                    stroke_opacity=0.6)
    patch = VGroup(sheet)
    rules = VGroup()
    if grid:
        for s in np.linspace(-h, h, lines + 2)[1:-1]:
            rules.add(Line(c + s * b1 - h * b2, c + s * b1 + h * b2, color=color, stroke_width=1,
                           stroke_opacity=grid_opacity))
            rules.add(Line(c - h * b1 + s * b2, c + h * b1 + s * b2, color=color, stroke_width=1,
                           stroke_opacity=grid_opacity))
        patch.add(rules)
    patch.sheet, patch.grid = sheet, rules
    patch.b1, patch.b2, patch.normal = b1, b2, _unit(normal)
    return patch


def line_through(direction: Vec, length: float = 6.0, *, color=WHITE, stroke_width: float = 5.0,
                 center: Vec = ORIGIN) -> Line:
    """The line through ``center`` along ``direction``, ``length`` long: a 1D subspace.
    A plain Line, not Line3D: it looks the same from every angle and costs a fraction."""
    d = _unit(direction)
    c = np.asarray(center, dtype=float).reshape(3)
    return Line(c - length / 2 * d, c + length / 2 * d, color=color, stroke_width=stroke_width)


def right_angle_3d(line_dir: Vec, plane_dir: Vec, size: float = 0.3, *, at: Vec = ORIGIN, color=WHITE,
                   stroke_width: float = 3.0) -> VMobject:
    """The little square corner between ``line_dir`` and ``plane_dir`` at ``at``.
    It is drawn in their own plane, so it looks square only in a view
    perpendicular to both: ``edge_on_view(line_dir, plane_dir)``."""
    a, b = _unit(line_dir), _unit(plane_dir)
    p = np.asarray(at, dtype=float).reshape(3)
    return VMobject(color=color, stroke_width=stroke_width).set_points_as_corners(
        [p + size * a, p + size * (a + b), p + size * b])


def _tip(end: np.ndarray, d: np.ndarray, length: float, width: float, color, opacity: float = 1.0) -> VGroup:
    """Two flat triangles crossed at 90° along the shaft: from any side at least one shows
    most of its width, and it has no updater and no surfaces."""
    side = _any_perpendicular(d)
    other = np.cross(d, side)
    base = end - length * d
    return VGroup(*(Polygon(end, base + width / 2 * s, base - width / 2 * s, stroke_width=0, fill_color=color,
                            fill_opacity=opacity) for s in (side, other)))


def vec3(v: Vec, start: Vec = ORIGIN, *, color=WHITE, style: str = "line", stroke_width: float = 5.0,
         tip_length: float = 0.24, tip_width: float = 0.16, **kw) -> VMobject:
    """An arrow from ``start`` to ``start + v`` for a 3D scene.

    ``style``:
    - ``"line"`` (default): a Line shaft and a crossed two-triangle tip. It reads
      from every angle and costs what a Line costs.
    - ``"flat"``: ManimCE's Arrow. Same cost, but its flat tip vanishes when the
      camera looks along the tip's plane.
    - ``"solid"``: Arrow3D, a shaded cylinder and cone of about a thousand faces
      (its cone ignores ``resolution``). Measured on the Obelisk at 720p30 with the
      camera moving: about 12 s of rendering per second of video *per arrow*,
      against 0.03 for ``"line"``. Avoid it. Extra keywords go to Arrow3D."""
    s = np.asarray(start, dtype=float).reshape(3)
    e = s + np.asarray(v, dtype=float).reshape(3)
    d = _unit(e - s)
    length = float(np.linalg.norm(e - s))
    if style == "solid":
        return Arrow3D(s, e, color=color, **kw)
    if style == "flat":
        return Arrow(s, e, buff=0, color=color, stroke_width=stroke_width,
                     max_tip_length_to_length_ratio=min(0.35, tip_length / max(length, 1e-9)), **kw)
    if style != "line":
        raise ValueError(f"style must be 'line', 'flat', or 'solid', not {style!r}")
    tl = min(tip_length, 0.4 * length)
    arrow = VGroup(Line(s, e - 0.8 * tl * d, color=color, stroke_width=stroke_width),
                   _tip(e, d, tl, tip_width * tl / tip_length, color))
    arrow.start, arrow.end = s, e
    return arrow


def axes_3d(extent: float = 3.0, *, color=WHITE, stroke_width: float = 2.0, opacity: float = 0.7) -> VGroup:
    """x, y, z axes from −extent to +extent as three ``vec3`` arrows: one unit is one
    frame unit. About a ninth of ManimCE's ThreeDAxes' render cost while the camera
    moves (no ticks, no 3D tips). Use ThreeDAxes when you need its ``c2p``."""
    group = VGroup(*(vec3(2 * extent * d, -extent * d, color=color, stroke_width=stroke_width, tip_length=0.2,
                          tip_width=0.14) for d in np.eye(3)))
    group.set_opacity(opacity)
    return group


def split_parallelogram(v: Vec, part_a: Vec, part_b: Vec, *, color_v=WHITE, color_a=WHITE, color_b=WHITE,
                        dash_length: float = 0.1, style: str = "line", tol: float = 1e-6) -> VGroup:
    """The picture of v = a + b: the three vectors and the two dashed sides that
    close the parallelogram (a to v is drawn in b's color, since it is b moved, and b to
    v in a's). For an orthogonal split the parallelogram is a rectangle, but it only
    looks like one in a view perpendicular to a and b.

    Returns a VGroup with ``.whole``, ``.a``, ``.b`` (vec3 arrows) and ``.sides``
    (the dashed pair), so they can be animated in their own order. Raises if
    a + b isn't v: the numbers come from the scene's inputs, never typed in."""
    vv, a, b = (np.asarray(x, dtype=float).reshape(3) for x in (v, part_a, part_b))
    if np.linalg.norm(a + b - vv) > tol * max(1.0, float(np.linalg.norm(vv))):
        raise ValueError(f"the parts don't add up: {a} + {b} != {vv}")
    whole, va, vb = (vec3(x, color=c, style=style) for x, c in ((vv, color_v), (a, color_a), (b, color_b)))
    sides = VGroup(DashedLine(a, vv, color=color_b, dash_length=dash_length),
                   DashedLine(b, vv, color=color_a, dash_length=dash_length))
    group = VGroup(whole, va, vb, sides)
    group.whole, group.a, group.b, group.sides = whole, va, vb, sides
    return group


def wireframe(f: Callable[[float, float], Vec], u_range: Sequence[float], v_range: Sequence[float], *,
              nu: int = 12, nv: int = 12, samples: int = 32, color=WHITE, stroke_width: float = 1.5,
              opacity: float = 0.8) -> VGroup:
    """A parametric surface (u, v) -> (x, y, z) drawn as its u- and v-lines.

    A few dozen curves instead of a Surface's hundreds of shaded faces: it reads as a
    surface from any angle (the lines bunch where it turns away) and costs little
    while the camera moves. ``.u_lines``/``.v_lines`` let you color or reveal them
    separately."""
    u0, u1 = u_range[0], u_range[1]
    v0, v1 = v_range[0], v_range[1]

    def curve(pts: list[np.ndarray]) -> VMobject:
        return VMobject(stroke_color=color, stroke_width=stroke_width, stroke_opacity=opacity).set_points_smoothly(pts)

    us, vs = np.linspace(u0, u1, nu), np.linspace(v0, v1, nv)
    fine_u, fine_v = np.linspace(u0, u1, samples), np.linspace(v0, v1, samples)
    u_lines = VGroup(*(curve([np.asarray(f(u, v), dtype=float) for v in fine_v]) for u in us))
    v_lines = VGroup(*(curve([np.asarray(f(u, v), dtype=float) for u in fine_u]) for v in vs))
    group = VGroup(u_lines, v_lines)
    group.u_lines, group.v_lines = u_lines, v_lines
    return group


def height_wireframe(z: Callable[[float, float], float], x_range: Sequence[float], y_range: Sequence[float],
                     **kw) -> VGroup:
    """The graph z = f(x, y) as a wireframe: a potential surface, a cost function."""
    return wireframe(lambda x, y: (x, y, z(x, y)), x_range, y_range, **kw)


def vector_field_3d(field: Callable[[np.ndarray], Vec], points: Sequence[Vec], *, scale: float = 0.5,
                    max_length: float = 0.9, min_length: float = 0.12, color=WHITE,
                    opacity_by_strength: bool = True) -> VGroup:
    """Arrows of ``field`` at ``points``, each length ∝ |F| (times ``scale``, capped
    at ``max_length`` so a singularity doesn't swamp the frame), centered on its point.
    Weaker arrows fade so the eye goes where the field is. Points where the field is
    too weak to draw are skipped."""
    pts = [np.asarray(p, dtype=float).reshape(3) for p in points]
    vals = [np.asarray(field(p), dtype=float).reshape(3) for p in pts]
    mags = [float(np.linalg.norm(F)) for F in vals]
    top = max(mags) if mags else 0.0
    group = VGroup()
    for p, F, m in zip(pts, vals, mags):
        length = min(scale * m, max_length)
        if length < min_length:
            continue
        d = F / m
        arrow = vec3(length * d, p - length / 2 * d, color=color, stroke_width=3, tip_length=0.14, tip_width=0.1)
        if opacity_by_strength and top > 0:
            arrow.set_opacity(0.35 + 0.65 * min(1.0, length / max_length))
        group.add(arrow)
    return group


def grid_points(extent: float = 2.0, n: int = 4) -> list[np.ndarray]:
    """An n×n×n cube of points from −extent to extent: seeds for ``vector_field_3d``."""
    s = np.linspace(-extent, extent, n)
    return [np.array([x, y, z]) for x in s for y in s for z in s]
