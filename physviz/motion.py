"""
motion.py — natural motion: caricature physics (squash/bounce) and real dynamics.

Two honest categories living together:
  * bounce/squash — deliberately exaggerated *animation* physics (Disney's
    squash-and-stretch). Faked on purpose: it sells weight, it isn't a simulation.
  * roll_in_potential — a *real* damped integration on a landscape, the same
    calculation the potential-surface scene uses to roll a ball into a basin.
"""

from __future__ import annotations

import math

import numpy as np
from manim import TracedPath, WHITE, rate_functions

house_ease = rate_functions.ease_in_out_sine


def bounce_out(t: float) -> float:
    """Classic CSS ease-out-bounce, for *arrivals* (a title dropping into place)."""
    n, d = 7.5625, 2.75
    if t < 1 / d:
        return n * t * t
    if t < 2 / d:
        t -= 1.5 / d
        return n * t * t + 0.75
    if t < 2.5 / d:
        t -= 2.25 / d
        return n * t * t + 0.9375
    t -= 2.625 / d
    return n * t * t + 0.984375


def bounce_y(t: float, H: float, g: float = 12.0, e: float = 0.55) -> float:
    """Analytic bouncing height above a floor: free-fall from H, then decaying
    parabolic hops (restitution e). Reads as real gravity because it is — constant g."""
    if t <= 0:
        return H
    t0 = math.sqrt(2 * H / g)
    if t <= t0:
        return H - 0.5 * g * t * t
    t -= t0
    h = H * e * e
    while h > 1e-3:
        T = 2 * math.sqrt(2 * h / g)
        if t <= T:
            tau = t - T / 2
            return h - 0.5 * g * tau * tau
        t -= T
        h *= e * e
    return 0.0


def motion_trail(mob, color=WHITE, width: float = 3.0, opacity: float = 0.4,
                 dissipating_time: float = 0.45) -> TracedPath:
    """A dissipating path behind a moving mobject."""
    return TracedPath(mob.get_center, stroke_color=color, stroke_width=width,
                      stroke_opacity=opacity, dissipating_time=dissipating_time)


def roll_in_potential(potential, x0, y0, *, dt: float = 0.012, gamma: float = 2.0,
                      steps: int = 900, eps: float = 1e-4):
    """Damped descent m·a = −∇V − γ·v on a landscape V(x, y). Returns the (x, y)
    path a ball rolls and settles along. Gradient is taken numerically, so it works
    for any potential — a Coulomb V, a Gaussian-hills landscape, anything callable.
    """
    def grad(x, y):
        gx = (potential((x + eps, y)) - potential((x - eps, y))) / (2 * eps)
        gy = (potential((x, y + eps)) - potential((x, y - eps))) / (2 * eps)
        return gx, gy

    x, y, vx, vy = x0, y0, 0.0, 0.0
    traj = [(x, y)]
    for _ in range(steps):
        gx, gy = grad(x, y)
        vx += (-gx - gamma * vx) * dt
        vy += (-gy - gamma * vy) * dt
        x += vx * dt
        y += vy * dt
        traj.append((x, y))
    return traj
