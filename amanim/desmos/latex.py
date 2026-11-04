"""
Desmos LaTeX → a small AST → Python (numpy) source.

The grammar follows what Desmos itself does, checked against Desmos (2026-11-04):

- juxtaposition multiplies (``tu_x`` is t·u_x), ``\\cdot`` of two points is their dot
  product and ``\\times`` their cross product;
- ``\\sum``/``\\prod`` reach over one product term (``Σ n² + 1`` is (Σ n²) + 1);
- ``\\int_a^b … dx`` runs to its ``dx``;
- ``[f(i,j) for i=L, j=M]`` varies the first variable fastest;
- ``a<x<b`` is a chain (both hold), ``P.x`` is a coordinate, ``f'(x)`` a derivative.

A name in Desmos is one letter plus an optional subscript, which is how ``x_{pos}``
becomes ``x_pos``; Greek letters keep their names (``\\omega_{c}`` → ``omega_c``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

GREEK = {"alpha", "beta", "gamma", "delta", "epsilon", "varepsilon", "zeta", "eta", "theta", "vartheta", "iota",
         "kappa", "lambda", "mu", "nu", "xi", "rho", "sigma", "tau", "upsilon", "phi", "varphi", "chi", "psi",
         "omega", "Gamma", "Delta", "Theta", "Lambda", "Xi", "Pi", "Sigma", "Upsilon", "Phi", "Psi", "Omega"}
# Desmos's built-in functions, as the numpy (or runtime) call each becomes.
FUNCS = {"sin": "np.sin", "cos": "np.cos", "tan": "np.tan", "sec": "_sec", "csc": "_csc", "cot": "_cot",
         "arcsin": "np.arcsin", "arccos": "np.arccos", "arctan": "_arctan", "sinh": "np.sinh", "cosh": "np.cosh",
         "tanh": "np.tanh", "exp": "np.exp", "ln": "np.log", "log": "np.log10", "abs": "np.abs",
         "sign": "np.sign", "floor": "np.floor", "ceil": "np.ceil", "round": "np.round", "mod": "np.mod",
         "real": "np.real", "imag": "np.imag", "arg": "np.angle", "conj": "np.conj", "max": "_max", "min": "_min",
         "total": "np.sum", "mean": "np.mean", "median": "np.median", "stdev": "_stdev", "length": "_length",
         "count": "_length", "join": "join", "vector": "vector", "polygon": "polygon", "sqrt": "_sqrt",
         "nCr": "_ncr", "midpoint": "midpoint", "distance": "distance", "tone": "tone", "sort": "np.sort"}
UNSUPPORTED = {"with", "random", "shuffle", "unique", "prime", "regress", "frac{d}"}
RESERVED = {"lambda": "lam", "in": "in_", "is": "is_", "if": "if_", "or": "or_", "and": "and_", "not": "not_",
            "p": "p_", "np": "np_"}
CONSTANTS = {"pi", "tau", "inf", "e"}


class NotTranslated(ValueError):
    """Desmos syntax this translator doesn't handle; always reported, never dropped."""


@dataclass(frozen=True)
class Tok:
    kind: str     # num, name, func, frac, sqrt, op, ellipsis, labs, rabs, lbrace, rbrace, bigop, int, member, prime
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
        elif c == "." and s[i + 1:i + 2] in ("x", "y", "z") and not s[i + 2:i + 3].isalpha():
            out.append(Tok("member", s[i + 1]))           # P.x
            i += 2
        elif c in "'’":                              # f', or a typographic apostrophe from a label
            out.append(Tok("prime", "'"))
            i += 1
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
            elif cmd == "cdot":
                out.append(Tok("op", "*"))
            elif cmd == "times":
                out.append(Tok("op", "×"))
            elif cmd in ("le", "leq"):
                out.append(Tok("op", "<="))
            elif cmd in ("ge", "geq"):
                out.append(Tok("op", ">="))
            elif cmd in ("lt", "gt"):
                out.append(Tok("op", "<" if cmd == "lt" else ">"))
            elif cmd in ("frac", "sqrt"):
                out.append(Tok(cmd, cmd))
            elif cmd in ("sum", "prod"):
                out.append(Tok("bigop", cmd))
            elif cmd == "int":
                out.append(Tok("int", cmd))
            elif cmd == "operatorname":
                name, i = group(i)
                if name == "for":
                    out.append(Tok("op", "for"))
                elif name in UNSUPPORTED:
                    raise NotTranslated(f"\\operatorname{{{name}}}")
                else:
                    out.append(Tok("func", name))
            elif cmd in ("pi", "infty", "tau"):
                out.append(Tok("name", {"pi": "pi", "infty": "inf", "tau": "tau"}[cmd]))
            elif cmd in GREEK:
                sub, i = subscript(i)
                out.append(Tok("name", ident(cmd, sub)))
            elif cmd in FUNCS:
                out.append(Tok("func", cmd))
            elif cmd in UNSUPPORTED:
                raise NotTranslated(f"\\{cmd}")
            else:
                raise NotTranslated(f"unknown command \\{cmd}")
        elif c in "+-*/^_()[]{},:=<>|!":
            out.append(Tok("op", c))
            i += 1
        else:
            raise NotTranslated(f"unexpected {c!r} in {latex!r}")
    return out


# ── tokens → a small AST ──────────────────────────────────────────────────────
# Nodes are tuples:
#   ("num", "1.5"), ("name", "x_pos"), ("neg", a), ("bin", op, a, b), ("pow", a, b),
#   ("call", f, [args], user), ("deriv", f, order, [args]), ("tuple", [..]), ("list", [..]),
#   ("range", start, second, end), ("index", a, i), ("member", a, axis), ("cmp", op, a, b),
#   ("and", [cmp, ...]), ("where", [(cond, value)], default), ("bigop", "sum"|"prod", var, lo, hi, body),
#   ("int", var, lo, hi, body), ("comp", body, [(var, iterable), ...])


class Parser:
    def __init__(self, toks: list[Tok], functions: set[str]):
        self.t, self.i, self.functions = toks, 0, functions
        self.in_integral = 0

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
        chain = []
        while self.at("op") and self.peek().text in ("<", ">", "<=", ">=", "="):  # type: ignore[union-attr]
            op = self.take("op").text
            if op in ("<", ">") and self.at("op", "="):
                self.take("op")
                op += "="
            right = self.sum()
            left = chain[-1][3] if chain else node
            chain.append(("cmp", "==" if op == "=" else op, left, right))
        if not chain:
            return node
        return chain[0] if len(chain) == 1 else ("and", chain)      # a < x < b: both hold

    def sum(self):
        node = self.term()
        while self.at("op", "+") or self.at("op", "-"):
            op = self.take("op").text
            node = ("bin", op, node, self.term())
        return node

    def term(self):
        node = self.unary()
        while True:
            if self.at("op", "*") or self.at("op", "/") or self.at("op", "×"):
                op = self.take("op").text
                node = ("bin", op, node, self.unary())
            elif self.starts_atom():
                node = ("bin", "*", node, self.power())   # juxtaposition: tu_x is t·u_x
            else:
                return node

    def at_differential(self) -> bool:
        """``d`` then a single-letter variable, inside an integral: the integral's ``dx``."""
        a, b = self.peek(), self.peek(1)
        return bool(self.in_integral and a and b and a.kind == "name" and a.text == "d" and b.kind == "name")

    def starts_atom(self) -> bool:
        tok = self.peek()
        if tok is None or self.at_differential():
            return False
        return tok.kind in ("num", "name", "func", "frac", "sqrt", "lbrace", "labs", "bigop", "int") or (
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
        while self.at("op", "[") or self.at("op", "!") or self.at("member"):
            if self.at("member"):
                node = ("member", node, "xyz".index(self.take("member").text))
            elif self.take("op").text == "!":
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

    def limits(self):
        """``_{lo}^{hi}``, or ``_{n=1}^{k}`` for a sum: (variable or None, lo, hi)."""
        self.take("op", "_")
        sub = self.braced() if self.at("op", "{") else self.atom()
        self.take("op", "^")
        hi = self.exponent()
        if sub[0] == "cmp" and sub[1] == "==" and sub[2][0] == "name":
            return sub[2][1], sub[3], hi
        return None, sub, hi

    def atom(self):
        tok = self.peek()
        if tok is None:
            raise NotTranslated("expression ends early")
        if tok.kind == "num":
            self.i += 1
            return ("num", tok.text)
        if tok.kind == "name":
            self.i += 1
            order = 0
            while self.at("prime"):
                self.take("prime")
                order += 1
            if order and tok.text in self.functions and self.at("op", "("):
                return ("deriv", tok.text, order, self.args())
            if order:
                raise NotTranslated(f"{tok.text}' of something that isn't a function")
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
        if tok.kind == "bigop":
            self.i += 1
            var, lo, hi = self.limits()
            if var is None:
                raise NotTranslated(f"\\{tok.text} without an index (n=…)")
            return ("bigop", tok.text, var, lo, hi, self.implicit_product())
        if tok.kind == "int":
            self.i += 1
            _, lo, hi = self.limits()
            self.in_integral += 1
            body = self.integrand()
            self.in_integral -= 1
            if not self.at_differential_any():
                raise NotTranslated("integral without its d<variable>")
            self.take("name", "d")
            var = self.take("name").text
            return ("int", var, lo, hi, body)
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

    def at_differential_any(self) -> bool:
        a, b = self.peek(), self.peek(1)
        return bool(a and b and a.kind == "name" and a.text == "d" and b.kind == "name")

    def integrand(self):
        """Everything up to the integral's own ``d<variable>`` (sums inside included)."""
        node = self.term()
        while (self.at("op", "+") or self.at("op", "-")) and not self.at_differential():
            op = self.take("op").text
            node = ("bin", op, node, self.term())
        return node

    def implicit_product(self):
        node = self.power()
        while self.starts_atom() and not self.at("func"):
            node = ("bin", "*", node, self.power())
        while self.at("op", "*") or self.at("op", "×"):     # a sum's term: Σ n·2 is 2·Σ n... Desmos sums n·2
            op = self.take("op").text
            node = ("bin", op, node, self.power())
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
            items.append(self.comparison())
            if self.at("op", "for"):                       # [body for i=L, j=M]
                self.take("op")
                bindings = []
                while True:
                    var = self.take("name").text
                    self.take("op", "=")
                    bindings.append((var, self.sum()))
                    if not self.at("op", ","):
                        break
                    self.take("op")
                self.take("op", "]")
                return ("comp", items[0], bindings)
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
            elif cond[0] in ("cmp", "and"):
                cases.append((cond, ("num", "1")))
            else:
                default = cond
            if self.at("op", ","):
                self.take("op")
        self.take("rbrace")
        return ("where", cases, default)


def parse(latex: str, functions: set[str] | frozenset[str] = frozenset()):
    return Parser(tokenize(latex), set(functions)).parse()


def names_in(node) -> set[str]:
    """Every identifier a node reads freely (user function names included; a sum's index,
    an integral's variable and a comprehension's variables are bound, not read)."""
    if not isinstance(node, tuple):
        return set()
    kind = node[0]
    if kind == "name":
        return {node[1]}
    if kind == "bigop":
        return names_in(node[3]) | names_in(node[4]) | (names_in(node[5]) - {node[2]})
    if kind == "int":
        return names_in(node[2]) | names_in(node[3]) | (names_in(node[4]) - {node[1]})
    if kind == "comp":
        out = set().union(*(names_in(it) for _, it in node[2]))
        return out | (names_in(node[1]) - {v for v, _ in node[2]})
    out: set[str] = set()
    if (kind == "call" and node[3]) or kind == "deriv":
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


def walk(node):
    """Every sub-node, depth first (for the storyboard's pattern search)."""
    if not isinstance(node, tuple):
        return
    yield node
    for part in node[1:]:
        if isinstance(part, tuple):
            yield from walk(part)
        elif isinstance(part, list):
            for x in part:
                if isinstance(x, tuple) and x and isinstance(x[0], tuple):
                    yield from walk(x[0])
                    yield from walk(x[1])
                else:
                    yield from walk(x)


# ── AST → Python ──────────────────────────────────────────────────────────────

PREC = {"cmp": 1, "and": 1, "+": 2, "-": 2, "*": 3, "/": 3, "×": 3, "neg": 4, "pow": 5, "atom": 6}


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

    def binding(self, *names: str) -> Scope:
        return Scope(self.params, self.defs, self.bound | set(names), self.complex)


def emit(node, sc: Scope) -> tuple[str, int]:
    kind = node[0]
    if kind == "num":
        txt = node[1]
        return (("0" + txt) if txt.startswith(".") else txt), PREC["atom"]
    if kind == "name":
        code = sc.name(node[1])
        return code, PREC["+"] if " " in code else PREC["atom"]
    if kind == "neg":
        a, pa = emit(node[1], sc)
        return f"-{_wrap(a, pa, PREC['neg'])}", PREC["neg"]
    if kind == "bin":
        op, a, b = node[1], emit(node[2], sc), emit(node[3], sc)
        if op == "×":
            return f"_cross({a[0]}, {b[0]})", PREC["atom"]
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
            extra = list(sc.defs.get(f, [])[len(args):])
            return f"{f}({', '.join(sargs + extra)})", PREC["atom"]
        if f == "sqrt" and sc.complex:
            return f"np.emath.sqrt({sargs[0]})", PREC["atom"]
        if f not in FUNCS and not f.startswith("_"):
            raise NotTranslated(f"function {f}")
        return f"{FUNCS.get(f, f)}({', '.join(sargs)})", PREC["atom"]
    if kind == "deriv":
        f, order, args = node[1], node[2], node[3]
        sargs = [emit(a, sc)[0] for a in args]
        extra = list(sc.defs.get(f, [])[len(args):])
        rest = ", ".join(sargs[1:] + extra)
        fn = f"lambda _x: {f}(_x{', ' + rest if rest else ''})"
        return f"_deriv({fn}, {sargs[0]}, {order})", PREC["atom"]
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
    if kind == "member":
        return f"_coord({emit(node[1], sc)[0]}, {node[2]})", PREC["atom"]
    if kind == "cmp":
        a, b = emit(node[2], sc), emit(node[3], sc)
        return f"{_wrap(a[0], a[1], 2)} {node[1]} {_wrap(b[0], b[1], 2)}", PREC["cmp"]
    if kind == "and":
        return " & ".join(f"({emit(c, sc)[0]})" for c in node[1]), PREC["and"]
    if kind == "where":
        out = emit(node[2], sc)[0] if node[2] is not None else "np.nan"
        for cond, val in reversed(node[1]):
            out = f"np.where({emit(cond, sc)[0]}, {emit(val, sc)[0]}, {out})"
        return out, PREC["atom"]
    if kind == "bigop":
        op, var, lo, hi, body = node[1:]
        inner = emit(body, sc.binding(var))[0]
        return f"_{op}(lambda {var}: {inner}, {emit(lo, sc)[0]}, {emit(hi, sc)[0]})", PREC["atom"]
    if kind == "int":
        var, lo, hi, body = node[1:]
        inner = emit(body, sc.binding(var))[0]
        return f"_integral(lambda {var}: {inner}, {emit(lo, sc)[0]}, {emit(hi, sc)[0]})", PREC["atom"]
    if kind == "comp":
        body, bindings = node[1], node[2]
        names = [v for v, _ in bindings]
        inner = emit(body, sc.binding(*names))[0]
        its = ", ".join(emit(it, sc)[0] for _, it in bindings)
        return f"comp(lambda {', '.join(names)}: {inner}, {its})", PREC["atom"]
    raise NotTranslated(f"node {kind}")


def _wrap(code: str, prec: int, need: int) -> str:
    return f"({code})" if prec < need else code
