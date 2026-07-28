"""
physviz — brand-agnostic Manim technique.

Genuinely-calculated fields, equipotentials, Feynman-diagram primitives, natural
motion, and (soon) Blender compositing tracks. Never imports brand tokens; every
colour and font is an argument, so the look stays yours while the technique is
shareable.
"""

from .fields import (
    coulomb_field, gravity_field, coulomb_potential, quadrupole_field,
    vector_field_arrows, field_lines, ring_seeds, charge_seeds, equipotentials,
)
from .glow import glow, breathe
from .feynman import fermion, boson, vertex
from .motion import bounce_out, bounce_y, motion_trail, roll_in_potential, house_ease

__version__ = "0.1.0"

# Manim plugin hook: nothing to auto-inject (import what you need explicitly).
__all__ = [
    "coulomb_field", "gravity_field", "coulomb_potential", "quadrupole_field",
    "vector_field_arrows", "field_lines", "ring_seeds", "charge_seeds", "equipotentials",
    "glow", "breathe", "fermion", "boson", "vertex",
    "bounce_out", "bounce_y", "motion_trail", "roll_in_potential", "house_ease",
]
