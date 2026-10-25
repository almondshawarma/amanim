"""
scattering.py — kinematics of two-body scattering, computed so the picture can't lie.

Compton scattering first (harvested from mnemosyne's nuen201 Compton clip): a photon of
wavelength λ₀ hits a free electron at rest and leaves at θ with λ′; the electron recoils
at φ. Wavelengths are in units of the Compton wavelength λ_C = h/(m_e c) (2.426 pm), so
energies are E/(m_e c²) = λ_C/λ and nothing needs constants. Angles follow the usual
slide convention: the photon arrives along +x and leaves *below* the axis at θ; the
electron recoils *above* it at φ.

    from amanim import compton_lambda, compton_recoil
    lam1 = compton_lambda(np.radians(60), lam0=1.0)       # 1.5 λ_C
    phi, pe = compton_recoil(np.radians(60), lam0=1.0)     # φ, |p_e| / |p₀|
"""

from __future__ import annotations

import numpy as np


def compton_lambda(theta: float, lam0: float = 1.0) -> float:
    """λ′ in units of λ_C: λ′ = λ₀ + (1 − cos θ). The shift never depends on λ₀."""
    return float(lam0 + (1 - np.cos(theta)))


def compton_recoil(theta: float, lam0: float = 1.0) -> tuple[float, float]:
    """The electron's recoil angle φ (radians, above the axis) and |p_e| / |p₀|, from p₀ = p′ + p_e with the photon
    leaving below the axis at θ. |p′| / |p₀| = λ₀ / λ′."""
    r = lam0 / compton_lambda(theta, lam0)
    px, py = 1 - r * np.cos(theta), r * np.sin(theta)
    return float(np.arctan2(py, px)), float(np.hypot(px, py))


def compton_energies(theta: float, lam0: float = 1.0) -> tuple[float, float, float]:
    """(E₀, E′, T_e) in units of m_e c²: the photon before and after, and the electron's kinetic energy."""
    e0, e1 = 1 / lam0, 1 / compton_lambda(theta, lam0)
    return float(e0), float(e1), float(e0 - e1)


def compton_steps(theta: float, lam0: float = 1.0, *, t_in: float, t_out: float,
                  duration: float) -> list[tuple[float, float, float]]:
    """The electron's energy timeline for `amanim.reaction.energy_held`, as fractions of E₀: E₀ flows in from `t_in`
    and E′ flows out from `t_out`, each over `duration` (a packet's length over its speed). It ends holding
    T_e / E₀, the recoil energy, so a glow drawn from it settles at what the electron carries away."""
    e0, e1, _ = compton_energies(theta, lam0)
    return [(t_in, t_in + duration, 1.0), (t_out, t_out + duration, -e1 / e0)]
