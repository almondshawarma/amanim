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
from manim import WHITE, TracedPath, rate_functions

house_ease = rate_functions.ease_in_out_sine


def settle(t: float, sharpness: float = 6.0) -> float:
    """Fast out, long settle: an exponential ease-out normalised to end exactly at 1. Motion-design work (Arithmetes,
    Knowable) moves this way: most of the travel happens at once and the rest drifts in, where 3b1b's `smooth` is
    symmetric. Higher `sharpness` gets there sooner (6: 95% of the way by t = 0.5)."""
    return float((1 - np.exp(-sharpness * t)) / (1 - np.exp(-sharpness)))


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


def _as_field(f):
    """A field given as None (zero), a constant vector, f(r), or f(r, t) → f(r, t)."""
    if f is None:
        return lambda r, t: np.zeros(3)
    if not callable(f):
        c = np.asarray(f, dtype=float).reshape(-1)
        c = np.array([c[0], c[1], 0.0]) if c.shape == (2,) else c
        return lambda r, t: c
    try:
        f(np.zeros(3), 0.0)
        return f
    except TypeError:
        return lambda r, t: np.asarray(f(r), dtype=float)


def lorentz_path(q_over_m: float, E=None, B=None, r0=(0.0, 0.0, 0.0), v0=(1.0, 0.0, 0.0), *,
                 dt: float = 0.002, steps: int = 5000, stop=None):
    """A charged particle's real trajectory through fields: dv/dt = (q/m)(E + v×B),
    dr/dt = v, integrated with RK4. Calculate what you teach: a velocity selector,
    a cyclotron orbit, a beam bending in a magnet all come from this one function.

    `E` and `B` are each None (zero), a constant 3-vector, f(r), or f(r, t), in
    whatever units the scene uses; only `q_over_m` and the fields' product matter.
    B along z is out of the screen (manim's right-handed axes: x right, y up).
    `stop(r, v, t)` ends the path early (it reached a screen, it left the plates).

    Returns (positions, velocities, times): arrays of shape (n, 3), (n, 3), (n,).
    """
    Ef, Bf = _as_field(E), _as_field(B)

    def deriv(r, v, t):
        return v, q_over_m * (Ef(r, t) + np.cross(v, Bf(r, t)))

    r = np.array(r0, dtype=float).reshape(-1)
    r = np.array([r[0], r[1], 0.0]) if r.shape == (2,) else r
    v = np.array(v0, dtype=float).reshape(-1)
    v = np.array([v[0], v[1], 0.0]) if v.shape == (2,) else v
    t = 0.0
    rs, vs, ts = [r.copy()], [v.copy()], [t]
    for _ in range(steps):
        k1r, k1v = deriv(r, v, t)
        k2r, k2v = deriv(r + dt / 2 * k1r, v + dt / 2 * k1v, t + dt / 2)
        k3r, k3v = deriv(r + dt / 2 * k2r, v + dt / 2 * k2v, t + dt / 2)
        k4r, k4v = deriv(r + dt * k3r, v + dt * k3v, t + dt)
        r = r + dt / 6 * (k1r + 2 * k2r + 2 * k3r + k4r)
        v = v + dt / 6 * (k1v + 2 * k2v + 2 * k3v + k4v)
        t += dt
        rs.append(r.copy())
        vs.append(v.copy())
        ts.append(t)
        if stop is not None and stop(r, v, t):
            break
    return np.array(rs), np.array(vs), np.array(ts)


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
