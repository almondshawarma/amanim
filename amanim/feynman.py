"""
feynman.py — a small Feynman-diagram toolkit.

Manim has no built-in for these (TikZ-Feynman is the TeX-world equivalent), so
this is a genuinely useful community gap to fill. Primitives now; a laid-out
`FeynmanDiagram` builder (vertices + legs + auto-labels) is the next step.

Line styles follow the textbook convention:
  * fermion — straight line, arrow at the MIDDLE pointing along the particle's
    flow (an antiparticle's arrow points backward: `antiparticle=True`)
  * photon  — sine wiggle with a whole number of half-waves, so it meets both
    vertices on the axis
  * boson   — sine wiggle by cycle count (W, Z; the old general form)
  * gluon   — tighter coil (todo)

Colours are arguments; nothing here imports a brand.
"""

from __future__ import annotations

import numpy as np
from manim import VGroup, VMobject, Arrow, Dot, Line, Polygon, WHITE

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
           stroke_width: float = 4.0) -> VMobject:
    """A photon propagator: a wiggle snapped to whole half-waves, so it leaves and
    reaches its vertices on the line between them."""
    return sine_path(start, end, wavelength=wavelength, amp=amp, snap=True, color=color,
                     stroke_width=stroke_width)


def boson(start, end, color=WHITE, cycles: int = 6, amp: float = 0.16,
          stroke_width: float = 5.0) -> VMobject:
    """A boson propagator: a smooth sine wiggle from start to end (W, Z, photon)."""
    return sine_path(start, end, cycles=cycles, amp=amp, snap=False, color=color,
                     stroke_width=stroke_width)


def vertex(point, color=WHITE, radius: float = 0.06) -> Dot:
    """An interaction vertex."""
    return Dot(_p3(point), radius=radius, color=color)
