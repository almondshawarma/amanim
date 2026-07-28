"""
feynman.py — a small Feynman-diagram toolkit.

Manim has no built-in for these (TikZ-Feynman is the TeX-world equivalent), so
this is a genuinely useful community gap to fill. Primitives now; a laid-out
`FeynmanDiagram` builder (vertices + legs + auto-labels) is the next step.

Propagator styles are deliberately distinct:
  * fermion — straight arrow (quarks, leptons)
  * boson   — sine wiggle (W, Z, photon)
  * gluon   — tighter coil (todo)
"""

from __future__ import annotations

import numpy as np
from manim import VMobject, Arrow, Dot, TAU, WHITE


def fermion(start, end, color=WHITE, stroke_width: float = 5.0) -> Arrow:
    """A straight fermion line with a mid/─end arrowhead."""
    return Arrow(start=start, end=end, buff=0, color=color, stroke_width=stroke_width,
                 max_tip_length_to_length_ratio=0.16, max_stroke_width_to_length_ratio=8)


def boson(start, end, color=WHITE, cycles: int = 6, amp: float = 0.16,
          stroke_width: float = 5.0) -> VMobject:
    """A boson propagator: a smooth sine wiggle from start to end (W, Z, photon)."""
    start, end = np.asarray(start, float), np.asarray(end, float)
    d = end - start
    L = float(np.linalg.norm(d))
    u = d / L
    perp = np.array([-u[1], u[0], 0.0])
    ts = np.linspace(0.0, 1.0, 120)
    pts = [start + d * t + perp * amp * np.sin(TAU * cycles * t) for t in ts]
    v = VMobject(stroke_color=color, stroke_width=stroke_width)
    v.set_points_smoothly(pts)
    return v


def vertex(point, color=WHITE, radius: float = 0.06) -> Dot:
    """An interaction vertex."""
    return Dot(point, radius=radius, color=color)
