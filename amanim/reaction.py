"""
reaction.py — a particle that shows the energy it holds.

When something absorbs a quantum it should look like it: brighter, whiter, a little bigger, jolted the way the
momentum came in. When it emits, it gives that back. The glow is *computed*: it follows the energy held (as a fraction
of a reference energy) on a timeline you build from the physics, so the picture can't claim more than happened.

    steps = compton_steps(theta, lam0, t_in=1.2, t_out=2.5, duration=1.3)   # +E0 in, then −E' out
    held = energy_held(steps)                                               # t -> E held / E0
    electron.add_updater(react(electron, clock, held, at=recoil_at,
                               flares=[Flare(1.2, 1.0, RIGHT)], gain=show.get_value))

What it means depends on the physics, so build the timeline honestly:
- **Compton:** the electron takes the photon's E₀ in as the packet flows in, gives E′ back as the scattered packet
  flows out, and leaves holding T_e = E₀ − E′. Its glow settles at T_e / E₀, the energy it carries away.
- **An atom:** it absorbs E and holds it for a lifetime (draw the delay from an exponential), then emits E and goes
  back to dark. The hold is real there; in Compton there's no waiting beyond the packet's own length.

The updater *owns* the mobject's position (`at`), size, colour, and opacity, the way `pulse` owns opacity: pass the
position function and the fade (`gain`) to it instead of adding `move_to` or `fader` updaters beside it. Physics never
waits: nothing here pauses motion, it only rides on it.
"""

from __future__ import annotations

from typing import Callable, NamedTuple, Sequence

import numpy as np
from manim import WHITE, ManimColor, ValueTracker, interpolate_color


class Flare(NamedTuple):
    """An impact: at time `at`, a jolt of `strength` (an energy fraction, like the level) along `direction`."""
    at: float
    strength: float = 1.0
    direction: Sequence[float] = (1.0, 0.0, 0.0)


def energy_held(steps: Sequence[tuple[float, float, float]], base: float = 0.0) -> Callable[[float], float]:
    """A timeline of energy held: each step `(start, end, delta)` adds `delta` linearly from `start` to `end` (a
    packet flowing in takes as long as its length over its speed). Returns t -> base + what has arrived by t. Deltas
    are in whatever unit the reference energy is (divide by it before, or pass fractions)."""
    rows = [(float(a), float(b), float(d)) for a, b, d in steps]
    for a, b, _ in rows:
        if b < a:
            raise ValueError(f"a step ends before it starts: {a} > {b}")

    def held(t: float) -> float:
        total = base
        for a, b, d in rows:
            total += d * (1.0 if t >= b else 0.0 if t <= a else (t - a) / (b - a))
        return float(total)
    return held


def flare_envelope(t: float, at: float, *, attack: float = 0.06, decay: float = 0.35) -> float:
    """A flash's brightness at time `t`: zero before `at`, up to 1 over `attack` seconds, then an exponential fall
    with time constant `decay`. Fast up, slow down: how a hit looks."""
    dt = t - at
    if dt <= 0:
        return 0.0
    if dt < attack:
        return float(np.sin(0.5 * np.pi * dt / attack))
    return float(np.exp(-(dt - attack) / decay))


def shake_offset(t: float, at: float, *, rate: float = 9.0, decay: float = 0.22) -> float:
    """A damped jolt along the impact's direction, as a signed fraction of the shake size: zero before `at`, starting
    forward (sin), `rate` swings a second, dying with time constant `decay`."""
    dt = t - at
    if dt <= 0:
        return 0.0
    return float(np.exp(-dt / decay) * np.sin(2 * np.pi * rate * dt))


def hum_wave(t: float, rate: float = 6.0) -> float:
    """A restless flicker in [-1, 1]: two sines at `rate` and the golden ratio times it, so it never repeats visibly.
    Energy held buzzes; scale it by the level so a particle at rest is calm."""
    return float(0.6 * np.sin(2 * np.pi * rate * t) + 0.4 * np.sin(2 * np.pi * 1.618 * rate * t + 1.0))


def _time(clock: ValueTracker | Callable[[], float]) -> float:
    return float(clock.get_value() if isinstance(clock, ValueTracker) else clock())


def react(mob, clock: ValueTracker | Callable[[], float], level: Callable[[float], float], *,
          at: Callable[[], Sequence[float]] | None = None, flares: Sequence[Flare] = (), size: float = 0.35,
          whiten: float = 0.5, brighten: float = 0.8, shake: float = 0.06, breathe: float = 0.0,
          breathe_rate: float = 3.0, hum: float = 0.0, hum_rate: float = 6.0,
          gain: Callable[[], float] | None = None):
    """An updater that makes `mob` show the energy it holds.

    `level(t)` is the energy held over a reference (1 = all of it; build it with `energy_held` or pass any function,
    like the recoil energy at a swept angle), read at `clock` (the scene clock, or any function giving the time on the
    same axis as the steps and flares). On top of the level, each `Flare` adds a flash (`flare_envelope`) and a jolt
    along its direction (`shake_offset`), both scaled by its strength. The boost is level + flashes, and with it:
    - size grows by `size` × boost (around the mobject's centre),
    - colours move toward white by `whiten` × boost (a white-hot core),
    - opacities rise by `brighten` × boost (capped at 1), so a faint glow fills in,
    - the jolt moves it up to `shake` scene units.

    `at` gives the position each frame (it owns position, so pass the function instead of a `move_to` updater; the
    jolt is added on top). `gain` fades the whole thing (0 to 1), as in `pulse`, instead of a `fader` beside it.
    `breathe` adds an idle swell of that fraction at `breathe_rate` radians a second, so it's never quite still.
    `hum` makes held energy buzz: a flicker (`hum_wave`, about `hum_rate` a second) of `hum` × level on the boost, so
    an excited particle is restless while it holds the energy and calm again once it's given it back. Its faster
    sine runs at 1.6 × `hum_rate`; keep that under half the frame rate (`hum_rate` 6 is fine at 30 fps; a 15 fps draft
    aliases it), or it strobes.

    Like `pulse`, the opacities and colours are read from `mob` now, when the updater is made."""
    parts = mob.family_members_with_points()
    base = [(p.get_fill_opacity(), p.get_stroke_opacity(), ManimColor(p.get_fill_color()),
             ManimColor(p.get_stroke_color())) for p in parts]
    h0 = mob.height
    home = np.array(mob.get_center(), dtype=float)
    white = ManimColor(WHITE)

    def boost_at(t: float) -> float:
        lv = max(0.0, float(level(t)))
        return max(0.0, lv * (1 + hum * hum_wave(t, hum_rate))
                   + sum(f.strength * flare_envelope(t, f.at) for f in flares))

    def upd(m) -> None:
        t = _time(clock)
        b = boost_at(t)
        g = 1.0 if gain is None else float(gain())
        jolt = sum((f.strength * shake * shake_offset(t, f.at) * np.asarray(f.direction, dtype=float)
                    for f in flares), np.zeros(3))
        swell = 1 + breathe * np.sin(breathe_rate * t)
        m.scale_to_fit_height(h0 * (1 + size * b) * swell)
        m.move_to((np.asarray(at(), dtype=float) if at is not None else home) + jolt)
        w = min(1.0, whiten * b)
        k = 1 + brighten * b
        for i, p in enumerate(m.family_members_with_points()):
            fill, stroke, fc, sc = base[i] if i < len(base) else base[-1]
            p.set_fill(interpolate_color(fc, white, w), opacity=min(1.0, fill * k) * g)
            p.set_stroke(interpolate_color(sc, white, w), opacity=min(1.0, stroke * k) * g)
    return upd
