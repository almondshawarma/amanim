"""
plasma.py — cold-plasma waves along B, and Faraday rotation, computed so the picture can't lie.

An electromagnetic wave travelling along a magnetic field B in a cold plasma (electrons
only; ions too heavy to follow at these frequencies) has two natural modes, both
circularly polarized (Chen, *Introduction to Plasma Physics*, §4.18):

  * R wave: its E rotates the way the electrons gyrate,
        n_R² = 1 − (ω_p²/ω²) / (1 − ω_c/ω)
  * L wave: it rotates the other way,
        n_L² = 1 − (ω_p²/ω²) / (1 + ω_c/ω)

with ω_p = √(n_e e²/ε₀m_e) the plasma frequency and ω_c = eB/m_e the electron cyclotron
frequency. The R wave resonates with the electrons (n_R → ∞ as ω → ω_c), so the two
travel at different phase velocities. A linearly polarized wave is half R plus half L;
as they slip in phase, the plane of polarization turns: **Faraday rotation**,

    ψ = (ω / 2c) (n_L − n_R) L                              (exact, uniform plasma)
    ψ ≈ ω_p² ω_c L / (2 c ω²)   when ω ≫ ω_p, ω_c          (the usual limit)
      = C_RM λ² ∫ n_e B∥ dl,   C_RM = e³ / (8π² ε₀ m_e² c³) ≈ 2.63×10⁻¹³
        (SI: ψ in rad with λ in m, n_e in m⁻³, B∥ in T, l in m)

which is how polarimetry measures ∫ n_e B∥ dl in a tokamak, and total electron content
in the ionosphere. The sense: with B along +z, electrons gyrate counter-clockwise seen
from +z (q < 0 in v×B), the R wave turns with them, n_L > n_R above ω_c, and the plane
of polarization turns counter-clockwise as the wave advances along B. That's checked
against `lorentz_path`, not assumed.

Everything is SI unless a function says it's dimensionless (frequencies over a scale).
"""

from __future__ import annotations

import numpy as np
from scipy import constants as k

C_RM = k.e ** 3 / (8 * np.pi ** 2 * k.epsilon_0 * k.m_e ** 2 * k.c ** 3)   # rad per (m⁻³ · T · m) per m²


def plasma_frequency(n_e: float) -> float:
    """Electron plasma frequency ω_p in rad/s for density n_e in m⁻³."""
    return float(np.sqrt(n_e * k.e ** 2 / (k.epsilon_0 * k.m_e)))


def cyclotron_frequency(B: float) -> float:
    """Electron cyclotron frequency ω_c = eB/m_e in rad/s for B in tesla (a magnitude)."""
    return float(k.e * abs(B) / k.m_e)


def n_squared_rl(omega, omega_p, omega_c) -> tuple[np.ndarray, np.ndarray]:
    """(n_R², n_L²) for propagation along B in a cold electron plasma. Any consistent units (only ratios enter).
    Negative means cut off: the wave is evanescent there."""
    w = np.asarray(omega, dtype=float)
    x = (np.asarray(omega_p, dtype=float) / w) ** 2
    y = np.asarray(omega_c, dtype=float) / w
    return 1 - x / (1 - y), 1 - x / (1 + y)


def n_rl(omega, omega_p, omega_c) -> tuple[np.ndarray, np.ndarray]:
    """(n_R, n_L), the refractive indices; NaN where a mode is cut off (n² < 0)."""
    r2, l2 = n_squared_rl(omega, omega_p, omega_c)
    with np.errstate(invalid="ignore"):
        return np.sqrt(np.where(r2 >= 0, r2, np.nan)), np.sqrt(np.where(l2 >= 0, l2, np.nan))


def cutoffs(omega_p: float, omega_c: float) -> tuple[float, float]:
    """(ω_R, ω_L): where n_R² and n_L² go through zero. Below ω_R the R wave is cut off (until the ω_c resonance
    region); below ω_L the L wave is."""
    root = np.sqrt(omega_c ** 2 + 4 * omega_p ** 2)
    return float((omega_c + root) / 2), float((-omega_c + root) / 2)


def faraday_angle(omega: float, omega_p: float, omega_c: float, length: float, c: float = k.c) -> float:
    """The exact rotation of the plane of polarization (rad) after `length` of uniform plasma along B:
    ψ = (ω/2c)(n_L − n_R) L. Units: any, as long as ω/c and L agree (SI by default)."""
    n_r, n_l = n_rl(omega, omega_p, omega_c)
    return float(omega / (2 * c) * (n_l - n_r) * length)


def faraday_angle_hf(omega: float, omega_p: float, omega_c: float, length: float, c: float = k.c) -> float:
    """The high-frequency limit (ω ≫ ω_p, ω_c): ψ ≈ ω_p² ω_c L / (2 c ω²). Rotation grows as λ²."""
    return float(omega_p ** 2 * omega_c * length / (2 * c * omega ** 2))


def rotation(wavelength: float, n_e: float, B: float, length: float) -> float:
    """ψ = C_RM λ² n_e B L (rad) for a uniform path, SI: the formula polarimetry inverts for ∫ n_e B∥ dl."""
    return float(C_RM * wavelength ** 2 * n_e * B * length)


def accumulated_phase(x, k_of_x) -> np.ndarray:
    """∫ k dx from x[0] along a sorted grid (trapezoid rule): the phase a wave has picked up by each point, through
    media whose wavenumber changes along the way (vacuum → plasma → vacuum). Exact for piecewise-constant k at
    the grid's own resolution; refine the grid near a boundary for more."""
    x = np.asarray(x, dtype=float)
    kk = np.asarray(k_of_x(x), dtype=float)
    return np.concatenate([[0.0], np.cumsum(0.5 * (kk[1:] + kk[:-1]) * np.diff(x))])


def linear_from_phases(omega_t: float, phi_r, phi_l, amplitude: float = 1.0) -> np.ndarray:
    """E (x, y) at points whose R and L halves have picked up phases phi_r and phi_l (rad): half an R wave
    (counter-clockwise, with the electrons for B along +z) plus half an L wave. The result lies on a line at
    ψ = (φ_L − φ_R)/2 from the starting polarization."""
    a = omega_t - np.asarray(phi_r, dtype=float)
    b = omega_t - np.asarray(phi_l, dtype=float)
    return np.stack([amplitude * 0.5 * (np.cos(a) + np.cos(b)), amplitude * 0.5 * (np.sin(a) - np.sin(b))], axis=-1)


def linear_from_circular(t, z, k_r: float, k_l: float, omega: float, amplitude: float = 1.0) -> np.ndarray:
    """E (x, y) of a wave that is linear (along x) at z = 0, built as half an R wave plus half an L wave:
    R turns counter-clockwise (with the electrons, B along +z), L clockwise. Their sum is
    cos(ωt − k̄z) · (cos ψ, sin ψ) with ψ = (k_L − k_R) z / 2: a line that turns as the wave goes."""
    zz = np.asarray(z, dtype=float)
    return linear_from_phases(omega * np.asarray(t, dtype=float), k_r * zz, k_l * zz, amplitude)


def circular_parts(t, z, k_r: float, k_l: float, omega: float, amplitude: float = 1.0
                   ) -> tuple[np.ndarray, np.ndarray]:
    """The R and L halves of `linear_from_circular`, each a vector (x, y) of length amplitude/2."""
    a = omega * np.asarray(t, dtype=float) - k_r * np.asarray(z, dtype=float)
    b = omega * np.asarray(t, dtype=float) - k_l * np.asarray(z, dtype=float)
    half = amplitude / 2
    return (np.stack([half * np.cos(a), half * np.sin(a)], axis=-1),
            np.stack([half * np.cos(b), -half * np.sin(b)], axis=-1))
