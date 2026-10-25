"""
glow.py — stylised light (the honestly-faked set dressing).

Manim ships no real bloom, so these stack translucent discs to read as a glow.
This is the 'fake the set dressing' side of the line: nobody is learning physics
from the halo, so a cheap convincing look beats a photometric one. For real
volumetrics (godrays with depth) hand the shot to Blender.
"""

from __future__ import annotations

import numpy as np
from manim import WHITE, Circle, ValueTracker, VGroup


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


def halo(mob, color=None, *, layers: int = 4, width: float = 7.0, max_op: float = 0.22) -> VGroup:
    """A glow around any stroked mobject (a line, a curve, text), made of `layers` wider, fainter copies of its
    strokes, widest and faintest outermost. Put it behind the mobject (`VGroup(halo(m), m)`); on a dark background it
    reads as light spilling off the stroke. Cairo can't add light, so this is the in-scene fake; amanim.post's bloom
    is the real thing and stacks with it.

    Fills (an arrowhead, a dot) get the same treatment through a matching stroke."""
    g = VGroup()
    for i in range(layers, 0, -1):
        f = i / layers
        c = mob.copy().clear_updaters()
        for sub in c.family_members_with_points():
            col = color if color is not None else (sub.get_stroke_color() if sub.get_stroke_width() > 0
                                                   else sub.get_fill_color())
            sub.set_stroke(col, width=sub.get_stroke_width() + width * f + (2.0 if sub.get_fill_opacity() > 0
                                                                              else 0.0),
                           opacity=max_op * (1 - f) ** 1.3 + max_op * 0.08)
            sub.set_fill(opacity=0)
        g.add(c)
    return g


def depth_plate(mob, *, blur: float = 0.06, layers: int = 8, opacity: float = 0.3) -> VGroup:
    """A background layer out of focus, in vectors: `layers` faint copies of `mob` spread around a disc of radius
    `blur` (scene units), the way an out-of-focus lens spreads each point into a disc, plus a fainter one at the
    centre. Large faint math behind the action, drifting slower than the foreground, is how Arithmetes' ManimGL work
    reads as deep space; ManimGL blurs with a shader. Vectors, not a rendered image, because ImageMobject is broken
    with Pillow 12 in Manim 0.21, and these stay soft at any resolution. Drift it slower than the foreground for
    parallax. Cost: `layers` + 1 copies, so keep the plate's text short. The group is marked `backdrop = True`, so a
    layout check can tell set dressing from text meant to be read (mnemosyne's mn_style skips it)."""
    g = VGroup()
    g.backdrop = True
    each = opacity / layers * 2.2              # overlapping copies add up to about `opacity` where they agree
    for k in range(layers):
        a = 2 * np.pi * k / layers
        c = mob.copy().clear_updaters().shift(blur * np.array([np.cos(a), np.sin(a), 0.0]))
        g.add(c.set_opacity(each))
    g.add(mob.copy().clear_updaters().set_opacity(each * 0.6))
    return g


def pulse_factor(t: float, *, rate: float = 1.0, depth: float = 0.4, phase: float = 0.0) -> float:
    """The brightness factor a pulse applies at time `t`: it swings between 1 − depth and 1, `rate` times a second.
    Use it inside an always_redraw function, where `pulse` can't work (the redraw resets the opacities it scales)."""
    return float(1 - depth * 0.5 * (1 - np.sin(2 * np.pi * rate * t + phase)))


def fader(mob, gain):
    """An updater that fades a live mobject: every part's opacity is its share (read now, like `pulse`) times
    `gain()`. Use it instead of FadeIn/FadeOut on anything with updaters, which Manim freezes for the animation. Add it
    last, after the updaters that move or redraw the mobject, so it scales what they produce.

        show = ValueTracker(0)
        wave = always_redraw(build)
        wave.add_updater(fader(wave, show.get_value))
        self.add(wave)
        self.play(show.animate.set_value(1))      # the wave keeps travelling while it fades in
    """
    base = [(f.get_fill_opacity(), f.get_stroke_opacity()) for f in mob.family_members_with_points()]

    def upd(m) -> None:
        g = float(gain())
        for i, f in enumerate(m.family_members_with_points()):
            fill, stroke = base[i] if i < len(base) else (f.get_fill_opacity(), f.get_stroke_opacity())
            f.set_fill(opacity=fill * g)
            f.set_stroke(opacity=stroke * g)
    return upd


def pulse(mob, clock: ValueTracker, *, rate: float = 1.0, depth: float = 0.4, phase: float = 0.0, gain=None):
    """An updater that pulses `mob`'s brightness: every part's own opacity is scaled by a factor that swings
    between 1 − depth and 1, `rate` times a second of `clock`. Each layer keeps its share, so a glow's falloff
    (bright middle, faint rim) survives the pulse. Give neighbours different `phase`s and they shimmer instead of
    blinking together.

    The opacities are read from `mob` *now*, when the updater is made. Reading them on the first update instead
    breaks under FadeIn: the first update sees opacity 0, and the pulse holds the mobject invisible forever (the
    electrons in the first Faraday draft). Parts are matched by position, so a redrawn mobject (always_redraw)
    keeps its shares too.

        spark.add_updater(pulse(spark, clock, rate=0.8, depth=0.5, phase=k))

    `gain` (a function returning 0 to 1, usually a ValueTracker's get_value) scales the whole thing: it's how a
    pulsing mobject fades in or out while it keeps moving. Don't FadeIn a mobject with updaters: Manim suspends its
    updaters for the animation, so it freezes, then snaps to where the clock says it should be when the fade ends.

        appear = ValueTracker(0)
        spark.add_updater(pulse(spark, clock, gain=appear.get_value))
        self.play(appear.animate.set_value(1))
    """
    base = [(f.get_fill_opacity(), f.get_stroke_opacity()) for f in mob.family_members_with_points()]

    def upd(m) -> None:
        k = pulse_factor(clock.get_value(), rate=rate, depth=depth, phase=phase)
        if gain is not None:
            k *= float(gain())
        for i, f in enumerate(m.family_members_with_points()):
            fill, stroke = base[i] if i < len(base) else (f.get_fill_opacity(), f.get_stroke_opacity())
            f.set_fill(opacity=fill * k)
            f.set_stroke(opacity=stroke * k)
    return upd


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
