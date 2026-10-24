"""
waves.py — a sine drawn along any segment, with a *physical* wavelength.

The one primitive behind photon lines, light rays, and "the wavelength got longer"
moments. Give it a `wavelength` in scene units and it means it: a Compton photon at
λ' = 1.6 λ₀ is drawn 1.6× longer per cycle, not restyled. `snap=True` rounds to a
whole number of half-cycles so both ends sit on the axis (tidy for diagram legs);
`snap=False` keeps the wavelength exact (honest for a before/after comparison).
`phase` (radians) slides the wave along the segment — animate it with a
ValueTracker for a travelling wave.

    from amanim import sine_path
    ray = sine_path((-4, 0), (0, 0), wavelength=0.5, amp=0.15, color="#E88C2A")
"""

from __future__ import annotations

import numpy as np
from manim import TAU, WHITE, VMobject


def _p3(p) -> np.ndarray:
    p = np.asarray(p, dtype=float)
    return np.array([p[0], p[1], 0.0]) if p.shape == (2,) else p.reshape(3)


def wave_packet(at, direction=(1, 0, 0), *, wavelength: float = 0.4, length: float = 2.4, amp: float = 0.18,
                phase: float = 0.0, color=WHITE, stroke_width: float = 4.0, samples_per_cycle: int = 28) -> VMobject:
    """A photon as a packet: a sine of `wavelength` under a Gaussian envelope (σ = length/6), `length` long, centred
    on `at` and running along `direction`. The crests are fixed to the envelope, so moving `at` moves the whole
    packet the way light travels (phase and group velocity are both c). The ends are flat, so it reads as a thing,
    not an endless wave. `phase` slides the crests under the envelope."""
    c = _p3(at)
    u = _p3(direction)
    u = u / float(np.linalg.norm(u))
    perp = np.array([-u[1], u[0], 0.0])
    sigma = length / 6
    n = max(32, int(samples_per_cycle * length / wavelength))
    xs = np.linspace(-length / 2, length / 2, n + 1)
    env = np.exp(-xs ** 2 / (2 * sigma ** 2))
    pts = [c + u * x + perp * amp * e * np.sin(TAU * x / wavelength + phase) for x, e in zip(xs, env, strict=True)]
    v = VMobject(stroke_color=color, stroke_width=stroke_width)
    v.set_points_smoothly(pts)
    return v


def sine_path(start, end, *, wavelength: float | None = None, cycles: float | None = None,
              amp: float = 0.15, phase: float = 0.0, snap: bool = True, color=WHITE,
              stroke_width: float = 4.0, samples_per_cycle: int = 28) -> VMobject:
    """A sine wave from `start` to `end`, displaced perpendicular to the segment.

    Give exactly one of `wavelength` (scene units per cycle) or `cycles` (count along
    the whole segment). With `snap`, the count is rounded to the nearest half-cycle
    (minimum one half) so the wave meets the axis at both ends.
    """
    a, b = _p3(start), _p3(end)
    d = b - a
    length = float(np.linalg.norm(d))
    if length == 0:
        raise ValueError("sine_path needs two distinct points")
    if (wavelength is None) == (cycles is None):
        raise ValueError("give exactly one of wavelength or cycles")
    n = length / wavelength if wavelength is not None else float(cycles)
    if snap:
        n = max(0.5, round(2 * n) / 2)
    u = d / length
    perp = np.array([-u[1], u[0], 0.0])
    ts = np.linspace(0.0, 1.0, max(16, int(samples_per_cycle * max(n, 1)) + 1))
    pts = [a + d * t + perp * amp * np.sin(TAU * n * t + phase) for t in ts]
    v = VMobject(stroke_color=color, stroke_width=stroke_width)
    v.set_points_smoothly(pts)
    return v
