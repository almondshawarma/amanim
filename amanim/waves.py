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


def node_taper(x: np.ndarray, node: float, reach: float) -> np.ndarray:
    """An amplitude factor that is 0 at `node` and rises smoothly (smoothstep) to 1 at `reach` from it: a string tied
    to a wall, so the wave meets what it touches at a node instead of flapping past it."""
    u = np.clip(np.abs(x - node) / max(reach, 1e-9), 0.0, 1.0)
    return u * u * (3 - 2 * u)


def wave_packet(at, direction=(1, 0, 0), *, wavelength: float = 0.4, length: float = 2.4, amp: float = 0.18,
                phase: float = 0.0, color=WHITE, stroke_width: float = 4.0, samples_per_cycle: int = 28,
                absorb_at=None, emit_from=None) -> VMobject:
    """A photon as a packet: a sine of `wavelength` under a Gaussian envelope (σ = length/6), `length` long, centred
    on `at` and running along `direction`. The crests are fixed to the envelope, so moving `at` moves the whole
    packet the way light travels (phase and group velocity are both c). The ends are flat, so it reads as a thing,
    not an endless wave. `phase` slides the crests under the envelope.

    `absorb_at` (a point): only the part not yet past it is drawn, tied to it by a node, so a packet flows *into*
    an electron instead of overlapping and vanishing. `emit_from`: only the part already past it, tied the same way,
    so a packet flows *out*. Nothing left to draw gives an empty mobject."""
    c = _p3(at)
    u = _p3(direction)
    u = u / float(np.linalg.norm(u))
    perp = np.array([-u[1], u[0], 0.0])
    sigma = length / 6
    n = max(32, int(samples_per_cycle * length / wavelength))
    xs = np.linspace(-length / 2, length / 2, n + 1)
    env = np.exp(-xs ** 2 / (2 * sigma ** 2))
    for point, keep_before in ((absorb_at, True), (emit_from, False)):
        if point is None:
            continue
        cut = float(np.dot(_p3(point) - c, u))          # where the point sits along the packet
        if (keep_before and cut >= xs[-1]) or (not keep_before and cut <= xs[0]):
            continue                                     # the packet hasn't reached the point yet: nothing to cut
        inside = xs <= cut if keep_before else xs >= cut
        xs, env = xs[inside], env[inside]
        if xs.size < 2:
            return VMobject(stroke_color=color, stroke_width=stroke_width)
        xs = np.append(xs, cut) if keep_before else np.insert(xs, 0, cut)
        env = np.append(env, 0.0) if keep_before else np.insert(env, 0, 0.0)
        env = env * node_taper(xs, cut, wavelength / 2)
    pts = [c + u * x + perp * amp * e * np.sin(TAU * x / wavelength + phase) for x, e in zip(xs, env, strict=True)]
    v = VMobject(stroke_color=color, stroke_width=stroke_width)
    v.set_points_smoothly(pts)
    return v


def sine_path(start, end, *, wavelength: float | None = None, cycles: float | None = None,
              amp: float = 0.15, phase: float = 0.0, snap: bool = True, color=WHITE,
              stroke_width: float = 4.0, samples_per_cycle: int = 28,
              pin: tuple[bool, bool] = (False, False)) -> VMobject:
    """A sine wave from `start` to `end`, displaced perpendicular to the segment.

    Give exactly one of `wavelength` (scene units per cycle) or `cycles` (count along
    the whole segment). With `snap`, the count is rounded to the nearest half-cycle
    (minimum one half) so the wave meets the axis at both ends.

    `pin` ties the start and/or end to where they touch: the amplitude tapers to 0 over
    half a wavelength there (`node_taper`), so a travelling wave (an animated `phase`)
    passes through a node at a vertex like a rope tied to a wall, instead of its end
    flapping up and down.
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
    env = np.ones_like(ts)
    reach = 0.5 / n                                       # half a wavelength, as a fraction of the path
    if pin[0]:
        env = env * node_taper(ts, 0.0, reach)
    if pin[1]:
        env = env * node_taper(ts, 1.0, reach)
    pts = [a + d * t + perp * amp * e * np.sin(TAU * n * t + phase) for t, e in zip(ts, env, strict=True)]
    v = VMobject(stroke_color=color, stroke_width=stroke_width)
    v.set_points_smoothly(pts)
    return v
