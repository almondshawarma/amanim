"""
particles.py — charged particles in fields, by the Boris pusher, and the ideal Penning trap.

The Boris pusher (Boris 1970; Birdsall & Langdon §4-4) splits each step into half an electric kick, a pure rotation
by the magnetic field, and another half kick. The rotation can't change |v|, so in a magnetic field alone the
energy is conserved to roundoff for any step size: the property RK4 lacks (its gyration slowly spirals out). That's
why plasma codes use it, and it's what the tests check.

The Penning trap: a uniform B along z plus the quadrupole potential V = (V0 / 2d²)(z² − ρ²/2). A particle's motion is
the sum of three eigenmotions with frequencies from the trap's parameters alone (Brown & Gabrielse 1986):
    ω_z² = qV0/(m d²),   ω_± = (ω_c ± √(ω_c² − 2ω_z²)) / 2,   with ω_c = qB/m.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np

Field = Callable[[np.ndarray], np.ndarray]


def boris(q_over_m: float, E: Field | Sequence[float] | None, B: Field | Sequence[float] | None,
          r0: Sequence[float], v0: Sequence[float], dt: float, steps: int) -> tuple[np.ndarray, np.ndarray]:
    """Positions and velocities, (steps + 1, 3) each, of a particle pushed by the Boris scheme. `E` and `B` are
    None, a constant 3-vector, or f(r) for arrays of points (n, 3) → (n, 3) or a single point (3,) → (3,).
    Velocities are stored at the same times as positions (averaged across the leapfrog half steps)."""
    ef, bf = _field(E), _field(B)
    r = np.array(r0, dtype=float)
    v = np.array(v0, dtype=float)
    k = 0.5 * q_over_m * dt
    v_half = v - k * (ef(r) + np.cross(v, bf(r)))        # start the leapfrog: v at −dt/2 (first order is enough)
    rs, vs = np.empty((steps + 1, 3)), np.empty((steps + 1, 3))
    rs[0], vs[0] = r, v
    for i in range(steps):
        e, b = ef(r), bf(r)
        v_minus = v_half + k * e
        t = k * b
        s = 2 * t / (1 + t @ t)
        v_prime = v_minus + np.cross(v_minus, t)
        v_plus = v_minus + np.cross(v_prime, s)
        v_new = v_plus + k * e
        r = r + dt * v_new
        rs[i + 1], vs[i + 1] = r, 0.5 * (v_half + v_new)
        v_half = v_new
    vs[0] = vs[1] if steps else v
    return rs, vs


def _field(F: Field | Sequence[float] | None) -> Field:
    if F is None:
        return lambda r: np.zeros(3)
    if callable(F):
        return F
    c = np.asarray(F, dtype=float)
    return lambda r: c


def penning_E(V0: float, d: float) -> Field:
    """E = −∇V for V = (V0 / 2d²)(z² − ρ²/2): pushes a positive charge back to z = 0 and out in ρ (for V0 > 0)."""
    def E(r: np.ndarray) -> np.ndarray:
        r = np.asarray(r, dtype=float)
        return (V0 / d**2) * np.array([0.5 * r[..., 0], 0.5 * r[..., 1], -r[..., 2]]).T if r.ndim > 1 else \
            (V0 / d**2) * np.array([0.5 * r[0], 0.5 * r[1], -r[2]])
    return E


def penning_frequencies(q_over_m: float, B: float, V0: float, d: float) -> dict[str, float]:
    """The three eigenfrequencies (rad/s) of the ideal Penning trap: modified cyclotron ω₊, axial ω_z, magnetron ω₋,
    plus the free cyclotron ω_c. Raises if the trap doesn't confine (ω_c² < 2ω_z²)."""
    wc = q_over_m * B
    wz2 = q_over_m * V0 / d**2
    disc = wc**2 - 2 * wz2
    if wz2 <= 0 or disc <= 0:
        raise ValueError("not a trap: needs qV0 > 0 and ω_c² > 2ω_z²")
    root = np.sqrt(disc)
    return {"plus": (wc + root) / 2, "z": float(np.sqrt(wz2)), "minus": (wc - root) / 2, "c": wc}


def penning_modes(q_over_m: float, B: float, V0: float, d: float, *, rho_plus: float, rho_minus: float, z0: float,
                  t: np.ndarray, phase_plus: float = 0.0, phase_minus: float = 0.0) -> dict[str, np.ndarray]:
    """The motion written as its three eigenmotions, (len(t), 3) each: two circles in the xy-plane (both turning
    the same way, at ω₊ and ω₋) and the axial bounce. Their sum solves the equations of motion exactly; the tests
    check it against `boris`."""
    f = penning_frequencies(q_over_m, B, V0, d)
    sgn = -np.sign(q_over_m * B)              # a positive charge in B along +z turns clockwise seen from +z
    a_p = sgn * f["plus"] * t + phase_plus
    a_m = sgn * f["minus"] * t + phase_minus
    zeros = np.zeros_like(t)
    return {"plus": np.stack([rho_plus * np.cos(a_p), rho_plus * np.sin(a_p), zeros], axis=-1),
            "minus": np.stack([rho_minus * np.cos(a_m), rho_minus * np.sin(a_m), zeros], axis=-1),
            "z": np.stack([zeros, zeros, z0 * np.cos(f["z"] * t)], axis=-1)}
