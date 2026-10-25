"""
spectral.py — Fourier analysis as projection onto an orthonormal basis.

A Fourier coefficient is an inner product: how much of a function lies along one basis function. Everything here
computes it that way (numerical quadrature), so a scene can show the projection happening, and the tests check it
against closed forms the code never uses (the square wave's 4/(πk), Parseval, the Gibbs constant). Also: windowed
peak-finding for a sampled signal (a Penning trap's three frequencies from one trajectory).
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np


def inner(f: np.ndarray, g: np.ndarray, x: np.ndarray) -> float:
    """⟨f, g⟩ = ∫ f g dx over the samples `x`, by the trapezoid rule."""
    y = np.asarray(f, dtype=float) * np.asarray(g, dtype=float)
    return float(np.sum(0.5 * (y[1:] + y[:-1]) * np.diff(x)))


def basis(k: int, x: np.ndarray, period: float = 2 * np.pi) -> tuple[np.ndarray, np.ndarray]:
    """cos and sin of k cycles per period, at x."""
    w = 2 * np.pi * k / period
    return np.cos(w * x), np.sin(w * x)


def fourier_coefficients(f: Callable[[np.ndarray], np.ndarray], n: int, *, period: float = 2 * np.pi,
                         samples: int = 8001) -> tuple[float, np.ndarray, np.ndarray]:
    """(a0, a[1..n], b[1..n]) of f over one period starting at 0, each an inner product with its basis function
    divided by that function's own squared length (period/2): f ≈ a0/2 + Σ a_k cos + b_k sin."""
    x = np.linspace(0, period, samples)
    fx = np.asarray(f(x), dtype=float)
    a0 = 2 / period * inner(fx, np.ones_like(x), x)
    a, b = np.zeros(n), np.zeros(n)
    for k in range(1, n + 1):
        c, s = basis(k, x, period)
        a[k - 1] = 2 / period * inner(fx, c, x)
        b[k - 1] = 2 / period * inner(fx, s, x)
    return a0, a, b


def partial_sum(a0: float, a: np.ndarray, b: np.ndarray, x, *, period: float = 2 * np.pi, terms: int | None = None
                ) -> np.ndarray:
    """a0/2 + the first `terms` harmonics, at x."""
    x = np.asarray(x, dtype=float)
    m = len(a) if terms is None else terms
    out = np.full_like(x, a0 / 2)
    for k in range(1, m + 1):
        c, s = basis(k, x, period)
        out = out + a[k - 1] * c + b[k - 1] * s
    return out


def square_wave(x) -> np.ndarray:
    """+1 on (0, π), −1 on (π, 2π), repeating: the standard first example, with a jump to show Gibbs."""
    return np.where(np.mod(np.asarray(x, dtype=float), 2 * np.pi) < np.pi, 1.0, -1.0)


def hann(n: int) -> np.ndarray:
    """The Hann window: 0 at both ends, 1 in the middle. It tapers a record so its ends don't make false spectrum
    (leakage): the same move as pinning a wave's end to a node."""
    return 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(n) / (n - 1))


def spectrum(signal: np.ndarray, dt: float, *, window: bool = True, pad: int = 4) -> tuple[np.ndarray, np.ndarray]:
    """(angular frequencies, |amplitude|) of a real record, Hann-windowed and zero-padded `pad`× (finer bins to read
    peaks from, not more resolution)."""
    s = np.asarray(signal, dtype=float)
    s = s - s.mean()
    if window:
        s = s * hann(len(s))
    n = pad * len(s)
    amp = np.abs(np.fft.rfft(s, n))
    w = 2 * np.pi * np.fft.rfftfreq(n, dt)
    return w, amp


def peak_frequencies(signal: np.ndarray, dt: float, count: int, *, min_separation: float | None = None
                     ) -> np.ndarray:
    """The `count` strongest peaks of `spectrum`, in angular frequency, each refined by a parabola through its three
    highest bins. Sorted ascending."""
    w, amp = spectrum(signal, dt)
    sep = (w[1] - w[0]) * 8 if min_separation is None else min_separation
    order = np.argsort(amp)[::-1]
    chosen: list[float] = []
    for i in order:
        if i == 0 or i == len(amp) - 1:
            continue
        if amp[i] < amp[i - 1] or amp[i] < amp[i + 1]:
            continue
        y0, y1, y2 = np.log(amp[i - 1] + 1e-300), np.log(amp[i] + 1e-300), np.log(amp[i + 1] + 1e-300)
        shift = 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2)
        wi = w[i] + shift * (w[1] - w[0])
        if all(abs(wi - c) > sep for c in chosen):
            chosen.append(float(wi))
        if len(chosen) == count:
            break
    return np.sort(np.array(chosen))
