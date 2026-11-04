"""
What the generated code calls: Desmos's semantics in numpy.

Lists are numpy arrays and points are :class:`Point` arrays with the coordinate on the
first axis, so Desmos's list broadcasting (a family of grid lines from one expression)
works the same. Lists index from 1, as in Desmos. Two points multiplied with ``·`` (or
side by side) give their dot product, and ``\\times`` their cross product, as in Desmos.

Call the functions with numpy numbers or arrays: Python's own ``complex`` raises on
1/0, where numpy (like Desmos) gives ∞.
"""

from __future__ import annotations

import itertools

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np


class Params:
    """The graph's sliders. Each is a number, or anything with ``get_value()`` (a
    ValueTracker), read fresh on every access: bind a tracker and the math follows it."""

    def __init__(self, **values: Any):
        object.__setattr__(self, "_values", dict(values))

    def __getattr__(self, name: str) -> Any:
        try:
            v = object.__getattribute__(self, "_values")[name]
        except KeyError:
            raise AttributeError(name) from None
        return v.get_value() if hasattr(v, "get_value") else v

    def __setattr__(self, name: str, value: Any) -> None:
        self._values[name] = value

    def raw(self, name: str) -> Any:
        """The bound object itself (the tracker), not its value."""
        return self._values[name]


class Point(np.ndarray):
    """A Desmos point: coordinates on the first axis, so a list of points is shape (2 or 3, n)."""

    @property
    def x(self):
        return self[0]

    @property
    def y(self):
        return self[1]

    @property
    def z(self):
        return self[2]

    def __mul__(self, other):
        if isinstance(other, Point):          # (1,2,3)·(4,5,6) is a dot product in Desmos
            return np.sum(np.asarray(self) * np.asarray(other), axis=0)
        return super().__mul__(other)

    def __rmul__(self, other):
        if isinstance(other, Point):
            return np.sum(np.asarray(self) * np.asarray(other), axis=0)
        return super().__rmul__(other)


def pt(*coords) -> Point:
    """(x, y) or (x, y, z); list coordinates broadcast into a list of points."""
    arrs = np.broadcast_arrays(*(np.asarray(c) for c in coords))
    return np.array(arrs).view(Point)


def lst(*items):
    """A Desmos list: a 1-D array of numbers, or a Point list when the items are points.
    Desmos has no nested lists, so an item that's an array is sampled (a grid of s, say):
    the list runs along the first axis and the samples ride behind it."""
    if items and isinstance(items[0], Point):
        return np.stack([np.asarray(i) for i in items], axis=-1).view(Point)
    return np.stack(np.broadcast_arrays(*(np.asarray(i) for i in items))) if items else np.array([])


def drange(start: float, end: float, step: float = 1.0) -> np.ndarray:
    """[start, start+step ... end], ends included, as Desmos counts."""
    n = int(np.floor((end - start) / step + 1e-9)) + 1
    return start + step * np.arange(max(n, 0))


def idx(values, i):
    """Desmos's 1-based list index (a list of indices picks a list)."""
    k = np.asarray(np.round(i), dtype=int) - 1
    return values[..., k] if isinstance(values, Point) else np.asarray(values)[k]


def join(*lists):
    if lists and isinstance(lists[0], Point):
        return np.concatenate([np.asarray(x).reshape(x.shape[0], -1) for x in lists], axis=1).view(Point)
    return np.concatenate([np.atleast_1d(x) for x in lists])


def comp(fn: Callable[..., Any], *iterables):
    """``[f(i, j) for i=L, j=M]``: the first variable varies fastest (checked against Desmos)."""
    grids = np.meshgrid(*(np.atleast_1d(np.asarray(it)) for it in reversed(iterables)), indexing="ij")
    flat = [g.reshape(-1) for g in reversed(grids)]
    out = fn(*flat)
    if isinstance(out, Point):
        return out
    return np.broadcast_to(np.asarray(out), flat[0].shape).copy() if flat else np.asarray(out)


@dataclass
class Vector:
    tail: Point
    head: Point


@dataclass
class Polygon:
    vertices: list[Point]


@dataclass
class Tone:
    """``tone(frequency, gain)``: what Desmos plays. Arrays when it's a chord or a spectrum."""
    frequency: np.ndarray
    gain: np.ndarray


def vector(tail, head) -> Vector:
    t, h = np.broadcast_arrays(np.asarray(tail), np.asarray(head))
    return Vector(t.view(Point), h.view(Point))


def polygon(*vertices) -> Polygon:
    return Polygon([np.asarray(v).view(Point) for v in vertices])


def midpoint(a, b) -> Point:
    return ((np.asarray(a) + np.asarray(b)) / 2).view(Point)


def distance(a, b):
    return np.sqrt(np.sum((np.asarray(a) - np.asarray(b)) ** 2, axis=0))


def tone(frequency, gain=1.0) -> Tone:
    f, g = np.broadcast_arrays(np.asarray(frequency, dtype=float), np.asarray(gain, dtype=float))
    return Tone(f, g)


def _coord(p, k: int):
    return np.asarray(p)[k]


def _cross(a, b):
    if isinstance(a, Point) and isinstance(b, Point) and np.shape(a)[0] == 3 and np.shape(b)[0] == 3:
        return np.cross(np.asarray(a), np.asarray(b), axis=0).view(Point)
    return a * b


def _sum(fn: Callable[[int], Any], lo, hi):
    total: Any = 0
    for n in range(int(np.round(lo)), int(np.round(hi)) + 1):
        total = total + fn(n)
    return total


def _prod(fn: Callable[[int], Any], lo, hi):
    total: Any = 1
    for n in range(int(np.round(lo)), int(np.round(hi)) + 1):
        total = total * fn(n)
    return total


_GL_X, _GL_W = np.polynomial.legendre.leggauss(16)


def _integral(fn: Callable[[float], Any], lo, hi):
    """∫ fn from lo to hi: adaptive (scipy's quad) for a scalar integrand, else composite
    16-point Gauss–Legendre over 64 panels, which also integrates an array-valued one."""
    lo, hi = float(np.real(lo)), float(np.real(hi))
    try:
        probe = fn(np.float64((lo + hi) / 2))
    except Exception:  # noqa: BLE001 — let the panels below raise the real error
        probe = None
    if probe is not None and np.ndim(probe) == 0 and not np.iscomplexobj(probe):
        try:
            from scipy.integrate import quad
            return quad(lambda x: float(fn(np.float64(x))), lo, hi, limit=200)[0]
        except ImportError:
            pass
    edges = np.linspace(lo, hi, 65)
    total: Any = 0
    for a, b in itertools.pairwise(edges):
        mid, half = (a + b) / 2, (b - a) / 2
        for x, w in zip(_GL_X, _GL_W):
            total = total + w * half * fn(np.float64(mid + half * x))
    return total


def _deriv(fn: Callable[[Any], Any], x, order: int = 1):
    """f′ or f″ by a centred five-point stencil, step scaled to x."""
    x = np.asarray(x, dtype=float)
    h = 1e-3 * np.maximum(1.0, np.abs(x))
    if order == 1:
        return (-fn(x + 2 * h) + 8 * fn(x + h) - 8 * fn(x - h) + fn(x - 2 * h)) / (12 * h)
    if order == 2:
        return (-fn(x + 2 * h) + 16 * fn(x + h) - 30 * fn(x) + 16 * fn(x - h) - fn(x - 2 * h)) / (12 * h * h)
    return _deriv(lambda y: _deriv(fn, y, order - 1), x, 1)


def _sec(x):
    return 1 / np.cos(x)


def _csc(x):
    return 1 / np.sin(x)


def _cot(x):
    return 1 / np.tan(x)


def _arctan(y, x=None):
    return np.arctan(y) if x is None else np.arctan2(y, x)


def _sqrt(x):
    return np.sqrt(x)


def _max(*xs):
    return np.max(np.concatenate([np.atleast_1d(x) for x in xs]))


def _min(*xs):
    return np.min(np.concatenate([np.atleast_1d(x) for x in xs]))


def _length(x):
    return np.shape(x)[-1] if np.ndim(x) else 1


def _stdev(x):
    return np.std(np.asarray(x), ddof=1)


def _ncr(n, k):
    from math import comb
    return comb(int(n), int(k))


def _factorial(n):
    from math import gamma
    return gamma(n + 1)


RUNTIME = ["np", "Params", "Point", "Drawn", "pt", "lst", "drange", "idx", "join", "comp", "vector", "polygon",
           "midpoint", "distance", "tone", "Vector", "Polygon", "Tone", "_coord", "_cross", "_sum", "_prod",
           "_integral", "_deriv", "_sec", "_csc", "_cot", "_arctan", "_sqrt", "_max", "_min", "_length", "_stdev",
           "_ncr", "_factorial"]
