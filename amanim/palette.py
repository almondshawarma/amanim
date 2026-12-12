"""
palette.py — is this colour readable, and can the eye tell these apart?

Colour roles are tokens (private, per project); whether two of them can carry two
different things on screen is arithmetic. So it's computed:

- ``contrast_ratio(a, b)``: WCAG 2 contrast, 1 to 21. A line or a label needs about
  3 against the background to read; body text 4.5.
- ``delta_e(a, b)``: CIEDE2000 colour difference. Under ~10 two thin lines read as one
  colour; 20+ reads as different hues at a glance.
- ``confusable(colors)``: the pairs under a threshold, closest first.

Colours are hex strings or anything with ``to_hex()`` (a ManimColor).
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Iterable, Mapping


def _hex(c) -> str:
    h = c.to_hex() if hasattr(c, "to_hex") else str(c)
    return h[:7]


def _rgb(c) -> tuple[float, float, float]:
    h = _hex(c).lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def _linear(u: float) -> float:
    return u / 12.92 if u <= 0.04045 else ((u + 0.055) / 1.055) ** 2.4


def luminance(c) -> float:
    """Relative luminance (WCAG): 0 for black, 1 for white."""
    r, g, b = (_linear(u) for u in _rgb(c))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a, b) -> float:
    """WCAG 2 contrast between two colours, from 1 (same) to 21 (black on white)."""
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def lab(c) -> tuple[float, float, float]:
    """CIELAB (D65) coordinates of an sRGB colour."""
    r, g, b = (_linear(u) for u in _rgb(c))
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883

    def f(t: float) -> float:
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116

    return 116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))


def delta_e(c1, c2) -> float:
    """CIEDE2000 difference between two colours (Sharma, Wu & Dalal 2005)."""
    return delta_e_lab(lab(c1), lab(c2))


def delta_e_lab(lab1: tuple[float, float, float], lab2: tuple[float, float, float]) -> float:
    """CIEDE2000 between two CIELAB colours."""
    L1, a1, b1 = lab1
    L2, a2, b2 = lab2
    cbar = (math.hypot(a1, b1) + math.hypot(a2, b2)) / 2
    g = 0.5 * (1 - math.sqrt(cbar ** 7 / (cbar ** 7 + 25 ** 7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360 if c1p else 0.0
    h2p = math.degrees(math.atan2(b2, a2p)) % 360 if c2p else 0.0
    dl, dc = L2 - L1, c2p - c1p
    dh = 0.0
    if c1p * c2p:
        dh = h2p - h1p
        dh -= 360 * (dh > 180)
        dh += 360 * (dh < -180)
    dH = 2 * math.sqrt(c1p * c2p) * math.sin(math.radians(dh / 2))
    lbar, cbarp = (L1 + L2) / 2, (c1p + c2p) / 2
    if not c1p * c2p:
        hbar = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hbar = (h1p + h2p) / 2
    else:
        hbar = (h1p + h2p + 360) / 2 if h1p + h2p < 360 else (h1p + h2p - 360) / 2
    t = (1 - 0.17 * math.cos(math.radians(hbar - 30)) + 0.24 * math.cos(math.radians(2 * hbar))
         + 0.32 * math.cos(math.radians(3 * hbar + 6)) - 0.20 * math.cos(math.radians(4 * hbar - 63)))
    sl = 1 + 0.015 * (lbar - 50) ** 2 / math.sqrt(20 + (lbar - 50) ** 2)
    sc, sh = 1 + 0.045 * cbarp, 1 + 0.015 * cbarp * t
    rt = (-2 * math.sqrt(cbarp ** 7 / (cbarp ** 7 + 25 ** 7))
          * math.sin(math.radians(60 * math.exp(-(((hbar - 275) / 25) ** 2)))))
    return math.sqrt((dl / sl) ** 2 + (dc / sc) ** 2 + (dH / sh) ** 2 + rt * (dc / sc) * (dH / sh))


def confusable(colors: Mapping[str, object] | Iterable[tuple[str, object]], threshold: float = 20.0
               ) -> list[tuple[str, str, float]]:
    """Pairs of named colours closer than ``threshold`` (CIEDE2000), closest first.
    Identical colours under two names come back at 0."""
    items = list(colors.items()) if isinstance(colors, Mapping) else list(colors)
    pairs = [(a, b, delta_e(ca, cb)) for (a, ca), (b, cb) in itertools.combinations(items, 2)]
    return sorted((p for p in pairs if p[2] < threshold), key=lambda p: p[2])


# ---------- colour-vision deficiency: can a colour-blind viewer still tell them apart? ----------
# Machado, Oliveira & Fernandes (2009), "A Physiologically-based Model for Simulation of Color Vision Deficiency",
# IEEE TVCG 15(6), severity 1.0 matrices, applied to linear sRGB. Each row sums to 1, so greys stay grey.
_CVD = {
    "protan": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
    "deutan": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
    "tritan": ((1.255528, -0.076749, -0.178779), (-0.078411, 0.930809, 0.147602), (0.004733, 0.691367, 0.303900)),
}


def _encode(u: float) -> float:
    u = min(1.0, max(0.0, u))
    return 12.92 * u if u <= 0.0031308 else 1.055 * u ** (1 / 2.4) - 0.055


def simulate_cvd(c, kind: str = "deutan") -> str:
    """How ``c`` looks to a dichromat: ``"protan"`` (no red cones), ``"deutan"`` (no green; the commonest, ~5% of
    men between the two red-green kinds), or ``"tritan"`` (no blue). Returns a hex string."""
    m = _CVD[kind]
    lin = [_linear(u) for u in _rgb(c)]
    out = [sum(m[i][j] * lin[j] for j in range(3)) for i in range(3)]
    return "#" + "".join(f"{round(_encode(u) * 255):02X}" for u in out)


def cvd_delta_e(c1, c2, kind: str = "deutan") -> float:
    """CIEDE2000 between two colours as a dichromat of ``kind`` sees them."""
    return delta_e(simulate_cvd(c1, kind), simulate_cvd(c2, kind))
