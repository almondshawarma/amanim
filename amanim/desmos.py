"""
desmos.py — a Desmos graph's math, as numpy a Manim scene can drive.

Desmos is where an idea gets prototyped: sliders, a parametric surface, a grid that
deforms. This reads the graph's state (``Calc.getState()``, raw JSON or the quoted
string the console prints) and writes the same math as Python:

- every ``name = number`` becomes a parameter on ``p`` (a :class:`Params`). Bind one to
  a ValueTracker (``p.beta = ValueTracker(0.6)``) and everything that reads it follows;
- every other definition becomes a function. A definition that uses a variable it never
  defines (``s`` in ``[1/(s^2+1), ...]``) is a function of that variable, the way Desmos
  treats it;
- every drawn thing (point, curve, surface, vector, polygon, implicit curve) is a
  :class:`Drawn` with its function, domain, colour and folder, so a scene can find it;
- a 3D graph's camera becomes a :class:`~amanim.threed.View`.

Translation is the cheap half. Desmos's look is not the goal; the scene that tells the
idea is. So the output is a block of math to paste at the top of a scene (the sandbox
renders one file) plus a brief: what each slider sweeps, what's drawn, and what the
graph's own notes say. Anything it can't translate is listed, never dropped.

    python -m amanim.desmos graph.txt              # the brief
    python -m amanim.desmos graph.txt --code       # the block to paste into a scene

Lists are numpy arrays and points are :class:`Point` arrays with the coordinate on the
first axis, so Desmos's list broadcasting (a family of grid lines from one expression)
works the same. Lists are 1-indexed as in Desmos. Call the functions with numpy numbers or
arrays: Python's own ``complex`` raises on 1/0, where numpy (like Desmos) gives ∞.

Verified against Desmos itself (tests/test_desmos.py): numbers Desmos computed for these
graphs, and the camera's axes as Desmos drew them.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from .threed import View, view_from

# ── reading a state ───────────────────────────────────────────────────────────


def load(src: str | Path) -> dict:
    """A Desmos state from a file, raw JSON, or the quoted string ``JSON.stringify``
    prints in the console (single, double or backtick quotes, JS escapes)."""
    text = Path(src).read_text(encoding="utf-8") if _is_path(src) else str(src)
    text = text.strip()
    if text[:1] in "'\"`" and text[-1:] == text[:1]:
        text = _js_unquote(text[1:-1])
    return json.loads(text)


def _is_path(src: str | Path) -> bool:
    if isinstance(src, Path):
        return True
    return len(src) < 400 and not src.lstrip().startswith(("{", "'", '"', "`")) and Path(src).exists()


def _js_unquote(body: str) -> str:
    escapes = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "0": "\0"}
    return re.sub(r"\\(.)", lambda m: escapes.get(m.group(1), m.group(1)), body, flags=re.DOTALL)


# ── LaTeX → tokens ────────────────────────────────────────────────────────────

GREEK = {"alpha", "beta", "gamma", "delta", "epsilon", "varepsilon", "zeta", "eta", "theta", "vartheta", "iota",
         "kappa", "lambda", "mu", "nu", "xi", "rho", "sigma", "tau", "upsilon", "phi", "varphi", "chi", "psi",
         "omega", "Gamma", "Delta", "Theta", "Lambda", "Xi", "Pi", "Sigma", "Upsilon", "Phi", "Psi", "Omega"}
# Desmos's functions, as the numpy (or helper) call each becomes.
FUNCS = {"sin": "np.sin", "cos": "np.cos", "tan": "np.tan", "sec": "_sec", "csc": "_csc", "cot": "_cot",
         "arcsin": "np.arcsin", "arccos": "np.arccos", "arctan": "_arctan", "sinh": "np.sinh", "cosh": "np.cosh",
         "tanh": "np.tanh", "exp": "np.exp", "ln": "np.log", "log": "np.log10", "abs": "np.abs",
         "sign": "np.sign", "floor": "np.floor", "ceil": "np.ceil", "round": "np.round", "mod": "np.mod",
         "real": "np.real", "imag": "np.imag", "arg": "np.angle", "conj": "np.conj", "max": "_max", "min": "_min",
         "total": "np.sum", "mean": "np.mean", "length": "len", "join": "join", "vector": "vector",
         "polygon": "polygon", "sqrt": "_sqrt", "nCr": "_ncr"}
UNSUPPORTED = {"sum", "prod", "int", "for", "with", "random", "sort", "shuffle", "unique", "prime", "frac{d}"}
RESERVED = {"lambda": "lam", "in": "in_", "is": "is_", "if": "if_", "or": "or_", "and": "and_", "not": "not_",
            "p": "p_", "np": "np_"}
CONSTANTS = {"pi", "tau", "inf", "e"}


class NotTranslated(ValueError):
    """Desmos syntax this translator doesn't handle (sums, list comprehensions, …)."""


@dataclass(frozen=True)
class Tok:
    kind: str     # num, name, func, frac, sqrt, op, ellipsis, labs, rabs, lbrace, rbrace
    text: str


def ident(letter: str, sub: str = "") -> str:
    """``x_{pos}`` → ``x_pos``, ``\\omega_{c}`` → ``omega_c``; Python keywords get renamed."""
    base = RESERVED.get(letter, letter)
    return f"{base}_{sub}" if sub else base


def tokenize(latex: str) -> list[Tok]:
    s, i, out = latex, 0, []

    def group(j: int) -> tuple[str, int]:
        """The text of a {...} group starting at s[j] == '{', and the index after it."""
        depth, k = 0, j
        while k < len(s):
            depth += {"{": 1, "}": -1}.get(s[k], 0)
            if depth == 0:
                return s[j + 1:k], k + 1
            k += 1
        raise NotTranslated(f"unbalanced braces in {latex!r}")

    def subscript(j: int) -> tuple[str, int]:
        if j < len(s) and s[j] == "_":
            if s[j + 1:j + 2] == "{":
                sub, j = group(j + 1)
            else:
                sub, j = s[j + 1], j + 2
            return re.sub(r"[^A-Za-z0-9]", "", sub), j
        return "", j

    while i < len(s):
        c = s[i]
        if c.isspace():
            i += 1
        elif s.startswith("...", i):
            out.append(Tok("ellipsis", "..."))
            i += 3
        elif c.isdigit() or (c == "." and s[i + 1:i + 2].isdigit()):
            m = re.match(r"\d*\.?\d+|\d+\.?", s[i:])
            assert m
            out.append(Tok("num", m.group()))
            i += len(m.group())
        elif c.isalpha():
            sub, j = subscript(i + 1)
            out.append(Tok("name", ident(c, sub)))
            i = j
        elif c == "\\":
            m = re.match(r"\\([A-Za-z]+|.)", s[i:])
            assert m
            cmd, i = m.group(1), i + len(m.group())
            if cmd in (" ", ",", ";", "!", ":", "quad", "qquad"):
                continue
            if cmd in ("left", "right"):
                if s.startswith("\\{", i):
                    out.append(Tok("lbrace" if cmd == "left" else "rbrace", cmd))
                    i += 2
                elif s.startswith("|", i):
                    out.append(Tok("labs" if cmd == "left" else "rabs", "|"))
                    i += 1
                continue
            if cmd in ("{", "}"):
                out.append(Tok("lbrace" if cmd == "{" else "rbrace", cmd))
            elif cmd in ("cdot", "times"):
                out.append(Tok("op", "*"))
            elif cmd in ("le", "leq"):
                out.append(Tok("op", "<="))
            elif cmd in ("ge", "geq"):
                out.append(Tok("op", ">="))
            elif cmd in ("lt", "gt"):
                out.append(Tok("op", "<" if cmd == "lt" else ">"))
            elif cmd in ("frac", "sqrt"):
                out.append(Tok(cmd, cmd))
            elif cmd == "operatorname":
                name, i = group(i)
                if name in UNSUPPORTED:
                    raise NotTranslated(f"\\operatorname{{{name}}}")
                out.append(Tok("func", name))
            elif cmd in ("pi", "infty", "tau"):
                out.append(Tok("name", {"pi": "pi", "infty": "inf", "tau": "tau"}[cmd]))
            elif cmd in GREEK:
                sub, i = subscript(i)
                out.append(Tok("name", ident(cmd, sub)))
            elif cmd in FUNCS:
                out.append(Tok("func", cmd))
            elif cmd in UNSUPPORTED or cmd in ("prime",):
                raise NotTranslated(f"\\{cmd}")
            else:
                raise NotTranslated(f"unknown command \\{cmd}")
        elif c in "+-*/^()[]{},:=<>|!":
            out.append(Tok("op", c))
            i += 1
        else:
            raise NotTranslated(f"unexpected {c!r} in {latex!r}")
    return out


# ── tokens → a small AST ──────────────────────────────────────────────────────
# Nodes are tuples: ("num", "1.5"), ("name", "x_pos"), ("neg", a), ("bin", op, a, b),
# ("pow", a, b), ("call", f, [args], user), ("tuple", [..]), ("list", [..]),
# ("range", start, second, end), ("index", a, i), ("cmp", op, a, b), ("where", [(c, v)], default)


class Parser:
    def __init__(self, toks: list[Tok], functions: set[str]):
        self.t, self.i, self.functions = toks, 0, functions

    def peek(self, k: int = 0) -> Tok | None:
        j = self.i + k
        return self.t[j] if j < len(self.t) else None

    def at(self, kind: str, text: str | None = None) -> bool:
        tok = self.peek()
        return tok is not None and tok.kind == kind and (text is None or tok.text == text)

    def take(self, kind: str, text: str | None = None) -> Tok:
        if not self.at(kind, text):
            raise NotTranslated(f"expected {text or kind}, got {self.peek()}")
        tok = self.t[self.i]
        self.i += 1
        return tok

    def parse(self):
        node = self.comparison()
        if self.peek() is not None:
            raise NotTranslated(f"unexpected {self.peek()}")
        return node

    def comparison(self):
        node = self.sum()
        while self.at("op") and self.peek().text in ("<", ">", "<=", ">=", "="):  # type: ignore[union-attr]
            op = self.take("op").text
            if op in ("<", ">") and self.at("op", "="):
                self.take("op")
                op += "="
            node = ("cmp", "==" if op == "=" else op, node, self.sum())
        return node

    def sum(self):
        node = self.term()
        while self.at("op", "+") or self.at("op", "-"):
            op = self.take("op").text
            node = ("bin", op, node, self.term())
        return node

    def term(self):
        node = self.unary()
        while True:
            if self.at("op", "*") or self.at("op", "/"):
                op = self.take("op").text
                node = ("bin", op, node, self.unary())
            elif self.starts_atom():
                node = ("bin", "*", node, self.power())   # juxtaposition: tu_x is t·u_x
            else:
                return node

    def starts_atom(self) -> bool:
        tok = self.peek()
        if tok is None:
            return False
        return tok.kind in ("num", "name", "func", "frac", "sqrt", "lbrace", "labs") or (
            tok.kind == "op" and tok.text in ("(",))

    def unary(self):
        if self.at("op", "-"):
            self.take("op")
            return ("neg", self.unary())
        if self.at("op", "+"):
            self.take("op")
        return self.power()

    def power(self):
        base = self.postfix()
        if self.at("op", "^"):
            self.take("op")
            return ("pow", base, self.exponent())
        return base

    def exponent(self):
        if self.at("op", "{"):
            return self.braced()
        if self.at("num"):                        # x^23 in LaTeX is x^2 · 3
            tok = self.take("num")
            if len(tok.text) > 1:
                self.t.insert(self.i, Tok("num", tok.text[1:]))
            return ("num", tok.text[0])
        return self.postfix()

    def braced(self):
        self.take("op", "{")
        node = self.comparison()
        self.take("op", "}")
        return node

    def postfix(self):
        node = self.atom()
        while self.at("op", "[") or self.at("op", "!"):
            if self.take("op").text == "!":
                node = ("call", "_factorial", [node], False)
            else:
                index = self.sum()
                self.take("op", "]")
                node = ("index", node, index)
        return node

    def args(self) -> list:
        self.take("op", "(")
        items = [self.comparison()]
        while self.at("op", ","):
            self.take("op")
            items.append(self.comparison())
        self.take("op", ")")
        return items

    def atom(self):
        tok = self.peek()
        if tok is None:
            raise NotTranslated("expression ends early")
        if tok.kind == "num":
            self.i += 1
            return ("num", tok.text)
        if tok.kind == "name":
            self.i += 1
            if tok.text in self.functions and self.at("op", "("):
                return ("call", tok.text, self.args(), True)
            return ("name", tok.text)
        if tok.kind == "frac":
            self.i += 1
            return ("bin", "/", self.braced(), self.braced())
        if tok.kind == "sqrt":
            self.i += 1
            if self.at("op", "["):
                self.take("op")
                n = self.sum()
                self.take("op", "]")
                return ("pow", self.braced(), ("bin", "/", ("num", "1"), n))
            return ("call", "sqrt", [self.braced()], False)
        if tok.kind == "func":
            self.i += 1
            power = None
            if self.at("op", "^"):                # \sin^{2}(x) is sin(x)²
                self.take("op")
                power = self.exponent()
            if self.at("op", "("):
                args = self.args()
            else:                                 # \sin t: the argument runs to the next + or -
                args = [self.implicit_product()]
            node = ("call", tok.text, args, False)
            return ("pow", node, power) if power is not None else node
        if tok.kind == "labs":
            self.i += 1
            inner = self.sum()
            self.take("rabs")
            return ("call", "abs", [inner], False)
        if tok.kind == "lbrace":
            return self.piecewise()
        if tok.kind == "op" and tok.text == "(":
            items = self.args()
            return items[0] if len(items) == 1 else ("tuple", items)
        if tok.kind == "op" and tok.text == "[":
            return self.list_()
        if tok.kind == "op" and tok.text == "{":
            return self.braced()
        raise NotTranslated(f"unexpected {tok}")

    def implicit_product(self):
        node = self.power()
        while self.starts_atom() and not self.at("func"):
            node = ("bin", "*", node, self.power())
        return node

    def list_(self):
        self.take("op", "[")
        items: list = []
        while not self.at("op", "]"):
            if self.at("ellipsis"):
                self.take("ellipsis")
                if self.at("op", ","):
                    self.take("op")
                end = self.sum()
                start = items[0] if items else ("num", "1")
                second = items[1] if len(items) > 1 else None
                self.take("op", "]")
                return ("range", start, second, end)
            items.append(self.sum())
            if self.at("op", ","):
                self.take("op")
        self.take("op", "]")
        return ("list", items)

    def piecewise(self):
        self.take("lbrace")
        cases, default = [], None
        while not self.at("rbrace"):
            cond = self.comparison()
            if self.at("op", ":"):
                self.take("op")
                cases.append((cond, self.sum()))
            elif cond[0] == "cmp":
                cases.append((cond, ("num", "1")))
            else:
                default = cond
            if self.at("op", ","):
                self.take("op")
        self.take("rbrace")
        return ("where", cases, default)


def parse(latex: str, functions: set[str] = frozenset()):  # type: ignore[assignment]
    return Parser(tokenize(latex), set(functions)).parse()


def names_in(node) -> set[str]:
    """Every identifier a node reads (user function names included)."""
    if not isinstance(node, tuple):
        return set()
    if node[0] == "name":
        return {node[1]}
    out: set[str] = set()
    if node[0] == "call" and node[3]:
        out.add(node[1])
    for part in node[1:]:
        if isinstance(part, tuple):
            out |= names_in(part)
        elif isinstance(part, list):
            for x in part:
                if isinstance(x, tuple) and x and isinstance(x[0], tuple):   # piecewise (cond, value) pairs
                    out |= names_in(x[0]) | names_in(x[1])
                else:
                    out |= names_in(x)
    return out


# ── AST → Python ──────────────────────────────────────────────────────────────

PREC = {"cmp": 1, "+": 2, "-": 2, "*": 3, "/": 3, "neg": 4, "pow": 5, "atom": 6}


@dataclass
class Scope:
    """What a name means while emitting one definition."""
    params: set[str]                       # sliders: read as p.name
    defs: dict[str, list[str]]             # definitions: name -> the arguments it's called with
    bound: set[str]                        # this definition's own arguments
    complex: bool = False

    def name(self, n: str) -> str:
        if n in self.bound:
            return n
        if n in self.params:
            return f"p.{n}"
        if n in self.defs:
            return f"{n}({', '.join(self.defs[n])})"
        if n == "pi":
            return "np.pi"
        if n == "tau":
            return "2 * np.pi"
        if n == "inf":
            return "np.inf"
        if n == "e":
            return "np.e"
        if n == "i" and self.complex:
            return "1j"
        return n                            # a free variable: the caller binds it


def emit(node, sc: Scope) -> tuple[str, int]:
    kind = node[0]
    if kind == "num":
        txt = node[1]
        return (("0" + txt) if txt.startswith(".") else txt), PREC["atom"]
    if kind == "name":
        return sc.name(node[1]), PREC["atom"] if "+" not in sc.name(node[1]) else PREC["+"]
    if kind == "neg":
        a, pa = emit(node[1], sc)
        return f"-{_wrap(a, pa, PREC['neg'])}", PREC["neg"]
    if kind == "bin":
        op, a, b = node[1], emit(node[2], sc), emit(node[3], sc)
        p = PREC[op]
        right_strict = op in ("-", "/")
        sa = _wrap(a[0], a[1], p)
        sb = _wrap(b[0], b[1], p + (1 if right_strict else 0))
        return f"{sa} {op} {sb}", p
    if kind == "pow":
        base = node[1]
        if base == ("name", "e") and "e" not in sc.defs and "e" not in sc.params and "e" not in sc.bound:
            return f"np.exp({emit(node[2], sc)[0]})", PREC["atom"]
        a, b = emit(base, sc), emit(node[2], sc)
        return f"{_wrap(a[0], a[1], PREC['pow'] + 1)}**{_wrap(b[0], b[1], PREC['pow'])}", PREC["pow"]
    if kind == "call":
        f, args, user = node[1], node[2], node[3]
        sargs = [emit(a, sc)[0] for a in args]
        if user:
            extra = [x for x in sc.defs.get(f, [])[len(args):]]
            return f"{f}({', '.join(sargs + extra)})", PREC["atom"]
        if f == "sqrt" and sc.complex:
            return f"np.emath.sqrt({sargs[0]})", PREC["atom"]
        if f not in FUNCS and not f.startswith("_"):
            raise NotTranslated(f"function {f}")
        return f"{FUNCS.get(f, f)}({', '.join(sargs)})", PREC["atom"]
    if kind == "tuple":
        return f"pt({', '.join(emit(a, sc)[0] for a in node[1])})", PREC["atom"]
    if kind == "list":
        return f"lst({', '.join(emit(a, sc)[0] for a in node[1])})", PREC["atom"]
    if kind == "range":
        start, second, end = node[1], node[2], node[3]
        parts = [emit(start, sc)[0], emit(end, sc)[0]]
        if second is not None:
            parts.append(f"step={emit(('bin', '-', second, start), sc)[0]}")
        return f"drange({', '.join(parts)})", PREC["atom"]
    if kind == "index":
        return f"idx({emit(node[1], sc)[0]}, {emit(node[2], sc)[0]})", PREC["atom"]
    if kind == "cmp":
        a, b = emit(node[2], sc), emit(node[3], sc)
        return f"{_wrap(a[0], a[1], 2)} {node[1]} {_wrap(b[0], b[1], 2)}", PREC["cmp"]
    if kind == "where":
        out = emit(node[2], sc)[0] if node[2] is not None else "np.nan"
        for cond, val in reversed(node[1]):
            out = f"np.where({emit(cond, sc)[0]}, {emit(val, sc)[0]}, {out})"
        return out, PREC["atom"]
    raise NotTranslated(f"node {kind}")


def _wrap(code: str, prec: int, need: int) -> str:
    return f"({code})" if prec < need else code


# ── runtime: what the generated code calls ────────────────────────────────────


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


def pt(*coords) -> Point:
    """(x, y) or (x, y, z); list coordinates broadcast into a list of points."""
    arrs = np.broadcast_arrays(*(np.asarray(c) for c in coords))
    return np.array(arrs).view(Point)


def lst(*items):
    """A Desmos list: a 1-D array of numbers, or a Point list when the items are points."""
    if items and isinstance(items[0], Point):
        return np.stack([np.asarray(i) for i in items], axis=-1).view(Point)
    # Desmos has no nested lists, so an item that's an array is sampled (a grid of s, say):
    # the list runs along the first axis and the samples ride behind it.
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


@dataclass
class Vector:
    tail: Point
    head: Point


@dataclass
class Polygon:
    vertices: list[Point]


def vector(tail, head) -> Vector:
    t, h = np.broadcast_arrays(np.asarray(tail), np.asarray(head))
    return Vector(t.view(Point), h.view(Point))


def polygon(*vertices) -> Polygon:
    return Polygon([np.asarray(v).view(Point) for v in vertices])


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


def _ncr(n, k):
    from math import comb
    return comb(int(n), int(k))


def _factorial(n):
    from math import gamma
    return gamma(n + 1)


RUNTIME = ["np", "Params", "Point", "Drawn", "pt", "lst", "drange", "idx", "join", "vector", "polygon", "Vector", "Polygon",
           "_sec", "_csc", "_cot", "_arctan", "_sqrt", "_max", "_min", "_ncr", "_factorial"]


# ── the graph ─────────────────────────────────────────────────────────────────


@dataclass
class Slider:
    name: str
    value: float
    min: str | None = None          # Python, which may read other parameters (p.v_lim)
    max: str | None = None
    step: str | None = None
    period_s: float | None = None   # Desmos's animation period, when it was set
    playing: bool = False
    folder: str | None = None


@dataclass
class Item:
    """Something the graph draws, as read: its function's name, kind, domain and style."""
    name: str                        # its function's name in the generated code
    kind: str                        # point, curve, surface, vector, polygon, implicit, explicit, unknown
    args: tuple[str, ...]            # what it's a function of: (), ("t",), ("u", "v"), ("x", "y")
    domain: dict[str, tuple[str, str]] = field(default_factory=dict)   # arg -> (min, max), Python
    color: str | None = None
    folder: str | None = None
    hidden: bool = False
    style: dict[str, Any] = field(default_factory=dict)
    latex: str = ""
    label: str | None = None
    body: str | None = None         # Python, unless it's a definition's own function


@dataclass
class Definition:
    name: str
    args: list[str]                  # explicit (f(x) = …) then the free variables it inherits
    body: str                        # Python
    latex: str
    folder: str | None = None


@dataclass
class Graph:
    sliders: list[Slider]
    definitions: list[Definition]
    drawn: list[Item]
    notes: list[tuple[str | None, str]]          # (folder, text)
    untranslated: list[tuple[str, str]]          # (latex, why)
    viewport: dict[str, float]
    view: View | None
    complex: bool
    three_d: bool
    code: str = ""

    def namespace(self) -> dict[str, Any]:
        """Run the generated code and return its names: ``p``, every function, ``DRAWN``."""
        ns: dict[str, Any] = {}
        exec(compile(self.code, "<desmos>", "exec"), ns)  # noqa: S102 — the code this module just wrote
        return ns


def desmos_view(world_rotation: Sequence[float]) -> View:
    """The ManimCE camera for a Desmos 3D view.

    ``worldRotation3D`` holds one row per world axis, saying where that axis points in
    Desmos's view: (into the screen, left, up). So the first column is the direction the
    camera looks along, and the camera sits opposite it. Desmos keeps z vertical on
    screen, as ManimCE does, so (phi, theta) is the whole view; checked against Desmos's
    own drawing in tests/test_desmos.py."""
    m = np.asarray(world_rotation, dtype=float).reshape(3, 3)
    return view_from(-m[:, 0])


def desmos_screen(world_rotation: Sequence[float], v: Sequence[float]) -> np.ndarray:
    """Where Desmos draws the world vector ``v`` on screen, as (right, up)."""
    m = np.asarray(world_rotation, dtype=float).reshape(3, 3)
    w = np.asarray(v, dtype=float) @ m
    return np.array([-w[1], w[2]])


def _split_top(latex: str, ch: str = "=") -> list[str]:
    """Split at ``ch`` outside any brackets."""
    depth, parts, start = 0, [], 0
    for k, c in enumerate(latex):
        if c in "({[":
            depth += 1
        elif c in ")}]":
            depth -= 1
        elif c == ch and depth == 0 and latex[k - 1:k] not in ("<", ">", "\\"):
            parts.append(latex[start:k])
            start = k + 1
    parts.append(latex[start:])
    return parts


def _literal(node) -> float | None:
    if node[0] == "num":
        return float(node[1])
    if node[0] == "neg" and node[1][0] == "num":
        return -float(node[1][1])
    return None


def read(state: dict | str | Path) -> Graph:
    """Translate a Desmos state (or anything :func:`load` reads) into a :class:`Graph`."""
    if not isinstance(state, dict):
        state = load(state)
    g = state.get("graph", {})
    cplx = bool(g.get("complex"))
    three_d = bool(g.get("threeDMode")) or g.get("product") == "graphing-3d"
    items = state.get("expressions", {}).get("list", [])
    folders = {e["id"]: e.get("title", "") for e in items if e.get("type") == "folder"}
    axes = {"x", "y", "z"} if three_d else {"x", "y"}     # x = … and y = … are graphs, not definitions

    # Pass 1: which names are functions, so f(t) parses as a call and not f·t.
    functions: set[str] = set()
    for e in items:
        lhs = _split_top(e.get("latex", ""))[0] if e.get("type") == "expression" else ""
        m = re.fullmatch(r"\s*(.+?)\\left\((.*)\\right\)\s*|\s*(.+?)\((.*)\)\s*", lhs) if lhs else None
        if m and len(_split_top(e.get("latex", ""))) == 2:
            try:
                head = tokenize(m.group(1) or m.group(3))
            except NotTranslated:
                continue
            if len(head) == 1 and head[0].kind == "name":
                functions.add(head[0].text)

    sliders: list[Slider] = []
    raw_defs: dict[str, tuple[list[str], Any, str, str | None]] = {}   # name -> (args, ast, latex, folder)
    exprs: list[tuple[dict, Any]] = []                                 # drawn candidates
    notes: list[tuple[str | None, str]] = []
    untranslated: list[tuple[str, str]] = []

    for e in items:
        folder = folders.get(e.get("folderId", ""))
        if e.get("type") == "text":
            notes.append((folder, e.get("text", "")))
            continue
        if e.get("type") != "expression" or not e.get("latex", "").strip():
            continue
        latex = e["latex"]
        try:
            sides = _split_top(latex)
            if len(sides) == 2:
                lhs = tokenize(sides[0])
                rhs = parse(sides[1], functions)
                if len(lhs) == 1 and lhs[0].kind == "name" and lhs[0].text not in axes:
                    name = lhs[0].text
                    value = _literal(rhs)
                    if value is not None:
                        sl = e.get("slider", {})
                        sliders.append(Slider(name, value, sl.get("min"), sl.get("max"), sl.get("step"),
                                              sl.get("animationPeriod", 4000) / 1000 if sl else None,
                                              bool(sl.get("isPlaying")), folder))
                    else:
                        raw_defs[name] = ([], rhs, latex, folder)
                        exprs.append((e, ("name", name)))
                    continue
                if (len(lhs) >= 4 and lhs[0].kind == "name" and lhs[0].text in functions
                        and lhs[1].text == "(" and lhs[-1].text == ")"):
                    params = [t.text for t in lhs[2:-1] if t.kind == "name"]
                    raw_defs[lhs[0].text] = (params, rhs, latex, folder)
                    continue
                exprs.append((e, ("implicit", parse(sides[0], functions), rhs)))
            else:
                exprs.append((e, parse(latex, functions)))
        except NotTranslated as why:
            untranslated.append((latex, str(why)))

    params = {s.name for s in sliders}

    # Free variables, to a fixed point: a definition that reads an undefined name (or a
    # definition that does) is a function of it.
    free: dict[str, set[str]] = {}
    for name, (args, node, _, _) in raw_defs.items():
        free[name] = {n for n in names_in(node) if n not in params and n not in raw_defs and n not in args
                      and n not in CONSTANTS and not (n == "i" and cplx)} - set(args)
    changed = True
    while changed:
        changed = False
        for name, (args, node, _, _) in raw_defs.items():
            inherited = set().union(*(free[n] for n in names_in(node) if n in free and n != name)) - set(args)
            if not inherited <= free[name]:
                free[name] |= inherited
                changed = True
    call_args = {name: list(raw_defs[name][0]) + sorted(free[name]) for name in raw_defs}

    def free_of(node) -> list[str]:
        """The variables a drawn expression is a function of: names nothing defines, plus
        whatever the definitions it reads are functions of (not their explicit arguments)."""
        fv = {n for n in names_in(node) if n not in params and n not in call_args and n not in CONSTANTS
              and not (n == "i" and cplx)}
        for n in names_in(node):
            if n in call_args:
                fv |= free[n]
        return sorted(fv)

    definitions: list[Definition] = []
    for name, (args, node, latex, folder) in raw_defs.items():
        sc = Scope(params, call_args, set(call_args[name]), cplx)
        try:
            definitions.append(Definition(name, call_args[name], emit(node, sc)[0], latex, folder))
        except NotTranslated as why:
            untranslated.append((latex, str(why)))
            call_args.pop(name)

    # What's drawn.
    drawn: list[Item] = []
    for e, node in exprs:
        folder = folders.get(e.get("folderId", ""))
        did = e.get("id", str(len(drawn)))
        base = node[1] if node[0] == "name" else None
        try:
            if node[0] == "implicit":
                sc = Scope(params, call_args, {"x", "y", "z"}, cplx)
                lhs, rhs = emit(node[1], sc)[0], emit(node[2], sc)[0]
                names = names_in(node[1]) | names_in(node[2])
                if node[1] == ("name", "y") and "y" not in names_in(node[2]):
                    kind, args, body = "explicit", ("x",), rhs
                elif node[1] == ("name", "z") and three_d:
                    kind, args, body = "surface", ("x", "y"), f"pt(x, y, {rhs})"
                else:
                    kind = "implicit"
                    args = ("x", "y", "z") if three_d and "z" in names else ("x", "y")
                    body = f"({lhs}) - ({rhs})"
                fname = f"{kind}_{did}"
            else:
                if base is not None:
                    if base not in call_args or raw_defs[base][0]:
                        continue                      # a function definition, or one that didn't translate
                    fname, body = base, None
                    args = tuple(call_args[base])
                else:
                    args = tuple(free_of(node))
                    sc = Scope(params, call_args, set(args), cplx)
                    body = emit(node, sc)[0]
                    fname = f"expr_{did}"
                kind = "unknown"
                if args and not set(args) <= {"t", "u", "v", "x", "y", "z"}:
                    continue                          # a function of some other variable: math, not a drawing
                if "parametricDomain3Du" in e and set(args) >= {"u", "v"}:
                    kind = "surface"
                elif set(args) == {"t"}:
                    kind = "curve"
                elif not args:
                    kind = "value"          # a point, vector, polygon or number: decided once the code runs
                if kind == "unknown" and args and set(args) <= {"x"}:
                    kind = "explicit"
            domain: dict[str, tuple[str, str]] = {}
            sc = Scope(params, call_args, set(), cplx)
            for key, arg, default in (("parametricDomain", "t", (0.0, 1.0)), ("parametricDomain3Du", "u", (0.0, 1.0)),
                                      ("parametricDomain3Dv", "v", (0.0, 1.0))):
                if key in e and arg in args:
                    lo, hi = e[key].get("min", ""), e[key].get("max", "")
                    domain[arg] = (emit(parse(lo, functions), sc)[0] if lo.strip() else repr(default[0]),
                                   emit(parse(hi, functions), sc)[0] if hi.strip() else repr(default[1]))
            if kind == "curve" and "t" not in domain:
                domain["t"] = ("0.0", "1.0")
            style = {k: e[k] for k in ("lineWidth", "lineStyle", "lineOpacity", "fillOpacity", "pointSize",
                                       "fill", "lines", "points") if k in e}
            drawn.append(Item(fname, kind, args, domain, e.get("color"), folder, bool(e.get("hidden")), style,
                              e["latex"], e.get("label") if e.get("showLabel") else None, body))
        except NotTranslated as why:
            untranslated.append((e["latex"], str(why)))

    vp = {k: float(v) for k, v in g.get("viewport", {}).items()}
    view = desmos_view(g["worldRotation3D"]) if three_d and "worldRotation3D" in g else None
    graph = Graph(sliders, definitions, [], notes, untranslated, vp, view, cplx, three_d)
    graph.code = _code(graph, drawn)
    # Points, vectors and polygons only show what they are once computed.
    ns = graph.namespace()
    for d in drawn:
        if d.kind == "value":
            try:
                with np.errstate(all="ignore"):
                    val = ns[d.name]()
            except Exception:  # noqa: BLE001 — a value that won't compute is reported, not fatal
                d.kind = "unknown"
                continue
            d.kind = ("vector" if isinstance(val, Vector) else "polygon" if isinstance(val, Polygon)
                      else "point" if isinstance(val, Point) else "number")
    graph.drawn = [d for d in drawn if d.kind != "number"]
    graph.code = _code(graph, graph.drawn)
    return graph


def _code(graph: Graph, drawn: list[Item]) -> str:
    out = []
    out.append("p = Params(")
    for s in graph.sliders:
        rng = f"  # {s.min} .. {s.max}" if s.min is not None or s.max is not None else ""
        if s.step:
            rng += f", step {s.step}"
        out.append(f"    {s.name}={s.value!r},{rng}")
    out.append(")")
    out.append("")
    for d in graph.definitions:
        out.append(f"def {d.name}({', '.join(d.args)}):  # {d.latex}")
        out.append(f"    return {d.body}")
        out.append("")
    for d in drawn:
        if d.body is None:
            continue
        out.append(f"def {d.name}({', '.join(d.args)}):  # {d.latex}")
        out.append(f"    return {d.body}")
        out.append("")
    if drawn:
        out.append("DRAWN = [")
        for d in drawn:
            dom = "{" + ", ".join(f"{k!r}: ({lo}, {hi})" for k, (lo, hi) in d.domain.items()) + "}"
            dom_fn = f"lambda: {dom}" if d.domain else "dict"
            out.append(f"    Drawn({d.name!r}, {d.kind!r}, {d.args!r}, {d.color!r}, {d.folder!r}, {d.hidden!r}, "
                       f"{d.name}, {dom_fn}),")
        out.append("]")
    body = "\n".join(out)
    # Import only what the block calls, so a scene pasting it unedited stays lint-clean.
    helpers = ["Params"] + [n for n in RUNTIME if n not in ("np", "Params", "Point", "Vector", "Polygon")
                            and re.search(rf"(?<![\w.]){n}\(", body)]
    head = ["# ── from Desmos (amanim.desmos): the graph's math; parameters live on p ──",
            "import numpy as np", f"from amanim.desmos import {', '.join(sorted(helpers))}", ""]   # isort's order
    out = head + out + ["# ── end of the Desmos block ──"]
    for s in graph.sliders:
        for attr in ("min", "max", "step"):
            val = getattr(s, attr)
            if val:
                try:
                    setattr(s, attr, emit(parse(val), Scope({x.name for x in graph.sliders},
                                                            {d.name: d.args for d in graph.definitions},
                                                            set(), graph.complex))[0])
                except NotTranslated:
                    pass
    return "\n".join(out) + "\n"


@dataclass
class Drawn:
    """An entry of the generated code's DRAWN list: find a drawn thing and evaluate it.
    ``fn(*args)`` computes it; ``domain()`` gives each argument's (min, max) now."""
    name: str
    kind: str
    args: tuple[str, ...]
    color: str | None
    folder: str | None
    hidden: bool
    fn: Callable[..., Any]
    domain: Callable[[], dict[str, tuple[float, float]]]


# ── the brief ─────────────────────────────────────────────────────────────────


def brief(graph: Graph) -> str:
    """What a scene author needs before choreographing: the notes, what each slider does,
    what's drawn, the camera, and what didn't translate."""
    lines = []
    if graph.notes:
        lines.append("## The graph's own notes")
        lines += [f"- {'[' + f + '] ' if f else ''}{t.strip()}" for f, t in graph.notes if t.strip()]
    lines.append("\n## Sliders (each a ValueTracker candidate: p.<name> = ValueTracker(...))")
    for s in graph.sliders:
        extras = []
        if s.min or s.max:
            extras.append(f"{s.min or '…'} .. {s.max or '…'}")
        if s.step:
            extras.append(f"step {s.step}")
        if s.playing:
            extras.append(f"was playing, period {s.period_s} s")
        lines.append(f"- `{s.name}` = {s.value:g}" + (f" ({'; '.join(extras)})" if extras else ""))
    lines.append("\n## Drawn")
    for d in graph.drawn:
        dom = ", ".join(f"{k} in [{lo}, {hi}]" for k, (lo, hi) in d.domain.items())
        lines.append(f"- {d.kind} `{d.name}({', '.join(d.args)})`{' ' + dom if dom else ''}"
                     f"{' (hidden)' if d.hidden else ''}{' in ' + repr(d.folder) if d.folder else ''}: `{d.latex}`")
    if graph.view is not None:
        lines.append(f"\n## Camera\n- phi {np.degrees(graph.view.phi):.1f}°, theta {np.degrees(graph.view.theta):.1f}°"
                     f" (`set_camera_orientation(phi={graph.view.phi:.4f}, theta={graph.view.theta:.4f})`)")
    if graph.viewport:
        lines.append(f"- viewport {graph.viewport}")
    if graph.untranslated:
        lines.append("\n## Not translated (write these by hand)")
        lines += [f"- `{latex}`: {why}" for latex, why in graph.untranslated]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    import argparse
    import sys
    ap = argparse.ArgumentParser(description="Translate a Desmos graph's state into Python for a Manim scene.")
    ap.add_argument("state", help="a file holding the state, or - for stdin")
    ap.add_argument("--code", action="store_true", help="print the code block instead of the brief")
    a = ap.parse_args(argv)
    from amanim import desmos as this  # noqa: PLW0406 — not __main__'s copy: the generated code imports amanim.desmos
    text = sys.stdin.read() if a.state == "-" else Path(a.state).read_text(encoding="utf-8")
    graph = this.read(this.load(text))
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    brief = this.brief
    sys.stdout.write(graph.code if a.code else brief(graph))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
