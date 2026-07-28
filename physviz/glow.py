"""
glow.py — stylised light (the honestly-faked set dressing).

Manim ships no real bloom, so these stack translucent discs to read as a glow.
This is the 'fake the set dressing' side of the line: nobody is learning physics
from the halo, so a cheap convincing look beats a photometric one. For real
volumetrics (godrays with depth) hand the shot to Blender.
"""

from __future__ import annotations

import numpy as np
from manim import VGroup, Circle, ValueTracker, WHITE


def glow(center, color=WHITE, radius: float = 0.3, layers: int = 7,
         max_op: float = 0.18, spread: float = 2.4) -> VGroup:
    """A radial glow: discs brightest at the surface, fading to radius·(1+spread).

    `spread` is the bloom extent as a multiple of the radius. Big spread (~2.4)
    flatters a tiny object (an electron); small spread (~0.5) is a thin
    atmospheric rim for a large one (a planet). Use more layers at large spread to
    avoid banding.
    """
    g = VGroup()
    for i in range(layers, 0, -1):
        f = i / layers
        g.add(Circle(radius=radius * (1 + spread * f), color=color,
                     fill_opacity=max_op * (1 - f) ** 1.6, stroke_width=0).move_to(center))
    return g


def breathe(clock: ValueTracker, base_height: float, amp: float = 0.06,
            rate: float = 4.8):
    """Return a dt-driven updater that gently pulses a mobject's size. Because it's
    an updater (not a play), it keeps running THROUGH later plays and waits — the
    idiomatic fix for motion that would otherwise freeze whenever text appears.

        clock = ValueTracker(0)
        halo.add_updater(breathe(clock, halo.height))
    """
    def upd(m, dt):
        clock.increment_value(dt)
        m.set_height(base_height * (1 + amp * np.sin(rate * clock.get_value())))
    return upd
