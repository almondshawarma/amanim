"""
magnetostatics.py — B from currents, by the Biot–Savart law, integrated numerically.

A coil is a closed polyline. Each straight piece contributes dB = (μ0 I / 4π) dl × (r − r')/|r − r'|³, evaluated at
the piece's midpoint (the midpoint rule: second order in the piece length). Nothing here knows the analytic answers;
the tests check against them (a loop's on-axis field, the Helmholtz centre field and its flatness, ∇·B = 0).

SI throughout: metres, amperes, tesla. A scene scales positions to screen units afterwards.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

MU0 = 1.25663706212e-6          # vacuum permeability, N/A² (CODATA 2018)


def loop(radius: float, *, center: Sequence[float] = (0.0, 0.0, 0.0), axis: Sequence[float] = (0.0, 0.0, 1.0),
         n: int = 256) -> np.ndarray:
    """A circular loop as a closed polyline, (n + 1, 3): the first point repeated at the end. Current runs
    counter-clockwise seen from the tip of `axis` (right-handed about it)."""
    a = np.asarray(axis, dtype=float)
    a = a / np.linalg.norm(a)
    helper = np.array([1.0, 0, 0]) if abs(a[0]) < 0.9 else np.array([0, 1.0, 0])
    u = np.cross(a, helper)
    u /= np.linalg.norm(u)
    w = np.cross(a, u)
    s = np.linspace(0, 2 * np.pi, n + 1)
    return np.asarray(center, dtype=float) + radius * (np.cos(s)[:, None] * u + np.sin(s)[:, None] * w)


def helmholtz(radius: float, *, spacing: float | None = None, axis_center: Sequence[float] = (0.0, 0.0, 0.0),
              n: int = 256) -> list[np.ndarray]:
    """Two coaxial loops along z, `spacing` apart (the Helmholtz spacing, equal to the radius, by default), with the
    current the same way round in both."""
    d = radius if spacing is None else spacing
    c = np.asarray(axis_center, dtype=float)
    return [loop(radius, center=c + (0, 0, -d / 2), n=n), loop(radius, center=c + (0, 0, d / 2), n=n)]


def biot_savart(points, coils: Sequence[np.ndarray], current: float = 1.0, turns: int = 1) -> np.ndarray:
    """B at `points` ((3,) or (m, 3)) from closed polylines `coils`, each carrying `current` × `turns`. Points on a
    wire give infinities, as they should."""
    p = np.atleast_2d(np.asarray(points, dtype=float))
    total = np.zeros_like(p)
    for path in coils:
        dl = np.diff(path, axis=0)                                  # (s, 3)
        mid = 0.5 * (path[1:] + path[:-1])
        r = p[:, None, :] - mid[None, :, :]                         # (m, s, 3)
        dist3 = np.linalg.norm(r, axis=-1) ** 3
        total += np.sum(np.cross(dl[None, :, :], r) / dist3[..., None], axis=1)
    b = MU0 * current * turns / (4 * np.pi) * total
    return b[0] if np.asarray(points).ndim == 1 else b


def loop_axis_field(radius: float, z, current: float = 1.0, turns: int = 1):
    """The textbook on-axis field of one loop, μ0 N I R² / (2 (R² + z²)^{3/2}): for checking, and for labels."""
    z = np.asarray(z, dtype=float)
    return MU0 * turns * current * radius**2 / (2 * (radius**2 + z**2) ** 1.5)


def uniform_region(field_on_grid: np.ndarray, centre_value: float, tolerance: float = 0.01) -> np.ndarray:
    """A mask of where |B| is within `tolerance` (fractional) of the centre's: the 'flat' region a Helmholtz pair is
    built for."""
    mag = np.linalg.norm(field_on_grid, axis=-1)
    return np.abs(mag / centre_value - 1) <= tolerance
