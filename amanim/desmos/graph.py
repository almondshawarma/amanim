"""
A Desmos state → a :class:`Graph`: sliders, definitions, what's drawn, and how the graph
is organised (folders, notes, labels, images), with the math as Python source.

Every expression keeps its Desmos id, so a test can ask for the value Desmos showed
(``graph.value(id)``). Nothing is dropped quietly: what doesn't translate is listed in
``untranslated`` with the reason, and what isn't math (tables, images) in ``skipped`` or
``images``.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from ..threed import View, view_from
from .latex import CONSTANTS, FUNCS, NotTranslated, Scope, emit, names_in, parse, tokenize
from .runtime import RUNTIME, Point, Polygon, Tone, Vector

DRAWABLE = {"t", "u", "v", "x", "y", "z", "theta"}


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


# ── what a graph holds ────────────────────────────────────────────────────────


@dataclass
class Folder:
    id: str
    title: str
    hidden: bool = False          # its items start switched off: an optional layer
    collapsed: bool = False


@dataclass
class Label:
    text: str                     # as Desmos stores it, `${…}` included
    live: list[tuple[str, str]]   # each `${…}`: (its latex, the Python that computes it)
    orientation: str | None = None


@dataclass
class Slider:
    id: str
    name: str
    value: float
    min: str | None = None        # Python, which may read other parameters (p.v_lim)
    max: str | None = None
    step: str | None = None
    period_s: float | None = None  # Desmos's animation period, when it was set
    playing: bool = False
    folder: str | None = None
    hidden: bool = False
    has_slider: bool = False      # False: a plain constant (no slider was ever made)
    latex: str = ""


@dataclass
class Definition:
    id: str
    name: str
    args: list[str]               # explicit (f(x) = …) then the free variables it inherits
    body: str                     # Python
    latex: str
    folder: str | None = None
    node: Any = None
    explicit: int = 0             # how many of args were written (f(x, y) = … has 2)


@dataclass
class Item:
    """Something the graph draws or shows, as read: its function, kind, domain and style."""
    id: str
    name: str                     # its function's name in the generated code
    kind: str                     # point, curve, surface, vector, polygon, implicit, explicit, explicit_x,
    #                               polar, tone, readout, unknown
    args: tuple[str, ...]         # what it's a function of: (), ("t",), ("u", "v"), ("x", "y"), ("theta",)
    domain: dict[str, tuple[str, str]] = field(default_factory=dict)   # arg -> (min, max), Python
    color: str | None = None
    folder: str | None = None
    hidden: bool = False
    style: dict[str, Any] = field(default_factory=dict)
    latex: str = ""
    label: Label | None = None
    body: str | None = None       # Python, unless it's a definition's own function
    node: Any = None
    drag: str | None = None       # Desmos's dragMode when one was set (NONE, X, Y, XY)


@dataclass
class Image:
    id: str
    name: str
    center: str | None            # Python
    width: str | None
    height: str | None
    opacity: str | None
    folder: str | None
    hidden: bool
    embedded: bool                # the picture's bytes live in the state (a data: URL)


@dataclass
class Note:
    id: str
    folder: str | None
    text: str


@dataclass
class Graph:
    sliders: list[Slider]
    definitions: list[Definition]
    drawn: list[Item]
    notes: list[Note]
    untranslated: list[tuple[str, str]]          # (latex, why)
    viewport: dict[str, float]
    view: View | None
    complex: bool
    three_d: bool
    folders: list[Folder] = field(default_factory=list)
    images: list[Image] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)   # (what, why): not math
    order: list[tuple[str, str]] = field(default_factory=list)     # (id, what) in the graph's own order
    title: str | None = None
    hash: str | None = None
    parent: str | None = None
    code: str = ""
    _ns: dict[str, Any] | None = None

    def namespace(self) -> dict[str, Any]:
        """Run the generated code and return its names: ``p``, every function, ``DRAWN``."""
        if self._ns is None:
            ns: dict[str, Any] = {}
            exec(compile(self.code, "<desmos>", "exec"), ns)  # noqa: S102 — the code this module just wrote
            self._ns = ns
        return self._ns

    def value(self, id: str) -> Any:
        """What the expression with this Desmos id computes now (sliders at their values)."""
        ns = self.namespace()
        for s in self.sliders:
            if s.id == id:
                return getattr(ns["p"], s.name)
        for d in self.definitions:
            if d.id == id and not d.args:
                return ns[d.name]()
        for it in self.drawn:
            if it.id == id and not it.args:
                return ns[it.name]()
            if it.id == id and it.node is not None and it.node[0] == "implicit":
                # x = h, y = 0: a line whose right side reads none of the axes; Desmos shows that number
                lhs, rhs = it.node[1], it.node[2]
                if lhs[0] == "name" and not (names_in(rhs) & DRAWABLE):
                    got = ns[it.name](*([np.float64(0)] * len(it.args)))
                    if it.kind == "surface":                 # z = 0 drawn as pt(x, y, 0): the number is one coordinate
                        return np.asarray(got)["xyz".index(lhs[1])]
                    return got
        raise KeyError(f"no value for expression {id}")

    def folder(self, title: str) -> Folder | None:
        return next((f for f in self.folders if f.title == title), None)


@dataclass
class Notebook:
    """A Desmos notebook: prose with live values, and graph cells."""
    title: str | None
    prose: list[str]                  # paragraphs, math as $…$, a live value as ‹…›, a cell as [graph N]
    cells: dict[str, Graph]


# ── the camera ────────────────────────────────────────────────────────────────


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


# ── reading ───────────────────────────────────────────────────────────────────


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


def _unwrap(state: dict) -> tuple[dict, dict]:
    """A state, and the metadata around it when it came from the API ({hash, title, state})."""
    if "state" in state and isinstance(state["state"], dict):
        return state["state"], state
    return state, {}


def read(state: dict | str | Path) -> Graph:
    """Translate a Desmos calculator state (or anything :func:`load` reads) into a :class:`Graph`.
    A notebook goes through :func:`read_notebook`."""
    if not isinstance(state, dict):
        state = load(state)
    state, meta = _unwrap(state)
    if "cells" in state:
        raise ValueError("this is a notebook: use read_notebook()")
    g = state.get("graph", {})
    cplx = bool(g.get("complex"))
    three_d = bool(g.get("threeDMode")) or g.get("product") == "graphing-3d" or meta.get("product") == "graphing-3d"
    items = state.get("expressions", {}).get("list", [])
    folders = [Folder(e["id"], e.get("title", ""), bool(e.get("hidden")), bool(e.get("collapsed")))
               for e in items if e.get("type") == "folder"]
    ftitle = {f.id: f.title for f in folders}
    fhidden = {f.id for f in folders if f.hidden}
    axes = {"x", "y", "z"} if three_d else {"x", "y", "r"}      # x = … and y = … are graphs; r = … is polar in 2D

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
    raw_defs: dict[str, tuple[list[str], Any, str, str | None, str]] = {}   # name -> (args, ast, latex, folder, id)
    exprs: list[tuple[dict, Any]] = []                                       # drawn candidates
    notes: list[Note] = []
    untranslated: list[tuple[str, str]] = []
    skipped: list[tuple[str, str]] = []
    image_items: list[dict] = []
    order: list[tuple[str, str]] = []

    for e in items:
        etype, eid = e.get("type"), str(e.get("id"))
        folder = ftitle.get(e.get("folderId", ""))
        if etype == "folder":
            order.append((eid, "folder"))
            continue
        if etype == "text":
            notes.append(Note(eid, folder, e.get("text", "")))
            order.append((eid, "note"))
            continue
        if etype == "image":
            image_items.append(e)
            order.append((eid, "image"))
            continue
        if etype != "expression":
            skipped.append((f"{etype} {eid}", f"a Desmos {etype}: not translated (tables become lists by hand)"))
            continue
        if not e.get("latex", "").strip():
            continue
        order.append((eid, "expression"))
        latex = e["latex"]
        try:
            sides = _split_top(latex)
            if len(sides) == 2:
                lhs = tokenize(sides[0])
                rhs = parse(sides[1], functions)
                single = len(lhs) == 1 and lhs[0].kind == "name"
                if single and (lhs[0].text not in axes or ("slider" in e and lhs[0].text == "r")):
                    name = lhs[0].text
                    value = _literal(rhs)
                    if value is not None:
                        sl = e.get("slider", {})
                        sliders.append(Slider(eid, name, value, sl.get("min"), sl.get("max"), sl.get("step"),
                                              sl.get("animationPeriod", 4000) / 1000 if sl else None,
                                              bool(sl.get("isPlaying")), folder, bool(e.get("hidden")),
                                              "slider" in e, latex))
                    else:
                        raw_defs[name] = ([], rhs, latex, folder, eid)
                        exprs.append((e, ("name", name)))
                    continue
                if (len(lhs) >= 4 and lhs[0].kind == "name" and lhs[0].text in functions
                        and lhs[1].text == "(" and lhs[-1].text == ")"):
                    params = [t.text for t in lhs[2:-1] if t.kind == "name"]
                    raw_defs[lhs[0].text] = (params, rhs, latex, folder, eid)
                    continue
                exprs.append((e, ("implicit", parse(sides[0], functions), rhs)))
            else:
                exprs.append((e, parse(latex, functions)))
        except NotTranslated as why:
            untranslated.append((latex, str(why)))

    params = {s.name for s in sliders}

    # Free variables, to a fixed point: a definition that reads an undefined name (or a
    # definition that does) is a function of it, as Desmos treats it.
    free: dict[str, set[str]] = {}
    for name, (args, node, _, _, _) in raw_defs.items():
        free[name] = {n for n in names_in(node) if n not in params and n not in raw_defs and n not in args
                      and n not in CONSTANTS and not (n == "i" and cplx)} - set(args)
    changed = True
    while changed:
        changed = False
        for name, (args, node, _, _, _) in raw_defs.items():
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
    for name, (args, node, latex, folder, eid) in raw_defs.items():
        sc = Scope(params, call_args, set(call_args[name]), cplx)
        try:
            definitions.append(Definition(eid, name, call_args[name], emit(node, sc)[0], latex, folder, node,
                                          len(args)))
        except NotTranslated as why:
            untranslated.append((latex, str(why)))
            call_args.pop(name)

    def py(latex: str | None) -> str | None:
        if not latex or not str(latex).strip():
            return None
        try:
            return emit(parse(str(latex), functions), Scope(params, call_args, set(), cplx))[0]
        except NotTranslated:
            return None

    def label_of(e: dict) -> Label | None:
        if not e.get("showLabel") or not e.get("label"):
            return None
        live = []
        for inner in re.findall(r"\$\{([^}]*(?:\}[^}]*)*?)\}", e["label"]):
            braced = re.sub(r"([A-Za-z])_([A-Za-z0-9]{2,})", r"\1_{\2}", inner)   # ${d_eterminant} is d_{eterminant}
            live.append((inner, py(braced) or inner))
        return Label(e["label"], live, e.get("labelOrientation"))

    # What's drawn.
    drawn: list[Item] = []
    for e, node in exprs:
        folder = ftitle.get(e.get("folderId", ""))
        hidden = bool(e.get("hidden")) or e.get("folderId") in fhidden
        did = str(e.get("id", len(drawn)))
        base = node[1] if node[0] == "name" else None
        try:
            if node[0] == "implicit":
                sc = Scope(params, call_args, {"x", "y", "z", "theta"}, cplx)
                lhs, rhs = emit(node[1], sc)[0], emit(node[2], sc)[0]
                names = names_in(node[1]) | names_in(node[2])
                rnames = names_in(node[2])
                if three_d and node[1] in (("name", "x"), ("name", "y"), ("name", "z")) and node[1][1] not in rnames:
                    axis = node[1][1]                  # x = f(y, z), y = f(x, z), z = f(x, y): surfaces in 3D
                    args = tuple(a for a in ("x", "y", "z") if a != axis)
                    coords = [rhs if a == axis else a for a in ("x", "y", "z")]
                    kind, body = "surface", f"pt({', '.join(coords)})"
                elif node[1] == ("name", "y") and "y" not in rnames:
                    kind, args, body = "explicit", ("x",), rhs
                elif node[1] == ("name", "x") and "x" not in rnames:
                    kind, args, body = "explicit_x", ("y",), rhs
                elif node[1] == ("name", "r") and not three_d and "r" not in names_in(node[2]):
                    kind, args, body = "polar", ("theta",), rhs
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
                if args and not set(args) <= DRAWABLE:
                    if base is None:                  # something on screen that reads an undefined name
                        stray = sorted(set(args) - DRAWABLE)
                        why = f"uses {', '.join(stray)}, which nothing in the graph defines (Desmos reports this too)"
                        untranslated.append((e["latex"], why))
                    continue                          # a definition that's a function of something: math, not drawn
                kind = "unknown"
                if "parametricDomain3Du" in e and set(args) >= {"u", "v"}:
                    kind = "surface"
                elif set(args) == {"t"}:
                    kind = "curve"
                elif set(args) == {"theta"}:
                    kind = "polar"
                elif not args:
                    kind = "value"          # a point, vector, polygon, tone or number: decided once the code runs
                elif set(args) <= {"x"}:
                    kind = "explicit"
            domain: dict[str, tuple[str, str]] = {}
            sc = Scope(params, call_args, set(), cplx)
            for key, arg, default in (("parametricDomain", "t", (0.0, 1.0)), ("parametricDomain3Du", "u", (0.0, 1.0)),
                                      ("parametricDomain3Dv", "v", (0.0, 1.0)),
                                      ("polarDomain", "theta", (0.0, 12 * np.pi))):
                if arg in args and (key in e or arg == "theta"):
                    lo, hi = e.get(key, {}).get("min", ""), e.get(key, {}).get("max", "")
                    domain[arg] = (emit(parse(lo, functions), sc)[0] if lo.strip() else repr(default[0]),
                                   emit(parse(hi, functions), sc)[0] if hi.strip() else repr(default[1]))
            if kind == "curve" and "t" not in domain:
                domain["t"] = ("0.0", "1.0")
            style = {k: e[k] for k in ("lineWidth", "lineStyle", "lineOpacity", "fillOpacity", "pointSize",
                                       "fill", "lines", "points", "pointStyle") if k in e}
            drawn.append(Item(did, fname, kind, args, domain, e.get("color"), folder, hidden, style,
                              e["latex"], label_of(e), body, node, e.get("dragMode")))
        except NotTranslated as why:
            untranslated.append((e["latex"], str(why)))

    images = [Image(str(e["id"]), e.get("name", ""), py(e.get("center")), py(e.get("width")), py(e.get("height")),
                    py(e.get("opacity")), ftitle.get(e.get("folderId", "")), bool(e.get("hidden")),
                    str(e.get("image_url", "")).startswith("data:")) for e in image_items]

    vp = {k: float(v) for k, v in g.get("viewport", {}).items()}
    view = desmos_view(g["worldRotation3D"]) if three_d and "worldRotation3D" in g else None
    graph = Graph(sliders, definitions, [], notes, untranslated, vp, view, cplx, three_d, folders, images,
                  skipped, order, meta.get("title"), meta.get("hash"), meta.get("parent_hash"))
    graph.code = _code(graph, drawn)
    # Points, vectors, polygons, tones and readouts only show what they are once computed.
    ns = graph.namespace()
    for d in drawn:
        if d.kind != "value":
            continue
        try:
            with np.errstate(all="ignore"):
                val = ns[d.name]()
        except Exception as why:  # noqa: BLE001 — a value that won't compute is reported, not fatal
            d.kind = "unknown"
            untranslated.append((d.latex, f"translated, but computing it failed: {type(why).__name__}: {why}"))
            continue
        d.kind = ("vector" if isinstance(val, Vector) else "polygon" if isinstance(val, Polygon)
                  else "tone" if isinstance(val, Tone) else "point" if isinstance(val, Point) else "readout")
    graph.drawn = drawn
    graph.code = _code(graph, drawn)
    graph._ns = None
    return graph


def _code(graph: Graph, drawn: list[Item]) -> str:
    sc = Scope({x.name for x in graph.sliders}, {d.name: d.args for d in graph.definitions}, set(), graph.complex)
    out = ["p = Params("]
    for s in graph.sliders:
        notes = []
        if s.min is not None or s.max is not None:
            notes.append(f"{s.min or '…'} .. {s.max or '…'}")
        if s.step:
            notes.append(f"step {s.step}")
        out.append(f"    {s.name}={s.value!r}," + (f"  # {', '.join(notes)}" if notes else ""))
    out.append(")")
    out.append("")
    for d in graph.definitions:
        out.append(f"def {d.name}({', '.join(d.args)}):  # {_one_line(d.latex)}")
        out.append(f"    return {d.body}")
        out.append("")
    for d in drawn:
        if d.body is None:
            continue
        out.append(f"def {d.name}({', '.join(d.args)}):  # {_one_line(d.latex)}")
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
    helpers = ["Params"] + [n for n in RUNTIME if n not in ("np", "Params", "Point", "Vector", "Polygon", "Tone")
                            and re.search(rf"(?<![\w.]){n}\(", body)]
    head = ["# ── from Desmos (amanim.desmos): the graph's math; parameters live on p ──",
            "import numpy as np", f"from amanim.desmos import {', '.join(sorted(helpers))}", ""]   # isort's order
    out = head + out + ["# ── end of the Desmos block ──"]
    for s in graph.sliders:
        for attr in ("min", "max", "step"):
            val = getattr(s, attr)
            if val:
                try:
                    setattr(s, attr, emit(parse(val), sc)[0])
                except NotTranslated:
                    pass
    return "\n".join(out) + "\n"


def _one_line(latex: str) -> str:
    return latex.replace("\n", " ")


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


# ── notebooks ─────────────────────────────────────────────────────────────────


_DEFINES = re.compile(r"^\s*([A-Za-z](?:_\{[A-Za-z0-9]*\})?)\s*=(?!=)")


def _with_shared(graph: dict, graphs: dict[str, dict]) -> dict:
    """A notebook cell's state with the notebook's shared values added (hidden) where the cell
    reads them: a slider marked "connect to notebook" in one cell is the same value in every cell."""
    def defined(g: dict) -> dict[str, dict]:
        out = {}
        for e in g.get("expressions", {}).get("list", []):
            m = _DEFINES.match(e.get("latex", "") or "")
            if m:
                out[m.group(1)] = e
        return out

    own = defined(graph)
    shared: dict[str, dict] = {}
    for g in graphs.values():
        if g is graph:
            continue
        for name, e in defined(g).items():
            if e.get("connectToNotebook") and name not in own and name not in shared:
                shared[name] = {**e, "id": f"shared.{e.get('id')}", "hidden": True, "folderId": None}
    if not shared:
        return graph
    exprs = dict(graph.get("expressions", {}))
    exprs["list"] = [*shared.values(), *exprs.get("list", [])]
    return {**graph, "expressions": exprs}


def read_notebook(state: dict | str | Path) -> Notebook:
    """A Desmos notebook: its prose (math as $…$, live values as ‹…›, cells as [graph N])
    and each graph cell read as a :class:`Graph`."""
    if not isinstance(state, dict):
        state = load(state)
    state, meta = _unwrap(state)
    graphs = {cid: c["calculatorState"] for cid, c in state.get("cells", {}).items() if "calculatorState" in c}
    cells = {cid: read(_with_shared(g, graphs)) for cid, g in graphs.items()}
    prose: list[str] = []

    def text_of(node: dict) -> str:
        t = node.get("type")
        if t == "text":
            return node.get("text", "")
        if t == "mq":
            latex = node.get("attrs", {}).get("latex", "")
            return re.sub(r"\\token\{\d+\}", "‹live›", f"${latex}$")
        if t == "graph-cell":
            return f"[graph {node.get('attrs', {}).get('id')}]"
        return "".join(text_of(c) for c in node.get("content", []))

    def walk(node: dict) -> None:
        t = node.get("type")
        if t in ("paragraph", "graph-cell", "heading"):
            line = text_of(node).strip()
            if line:
                prose.append(line)
            return
        for c in node.get("content", []):
            walk(c)

    walk(state.get("doc", {}))
    return Notebook(meta.get("title"), prose, cells)


# ── the brief ─────────────────────────────────────────────────────────────────


def brief(graph: Graph) -> str:
    """What a scene author needs before choreographing: the notes, what each slider does,
    what's drawn, the camera, the storyboard, and what didn't translate."""
    from .storyboard import render as render_storyboard, storyboard

    lines = [f"# {graph.title}" + (f"  (forked from {graph.parent})" if graph.parent else "")] if graph.title else []
    if graph.notes:
        lines.append("## The graph's own notes")
        lines += [f"- {'[' + n.folder + '] ' if n.folder else ''}{n.text.strip()}" for n in graph.notes if n.text.strip()]
    lines.append("\n## Sliders (each a ValueTracker candidate: p.<name> = ValueTracker(...))")
    for s in graph.sliders:
        extras = []
        if s.min or s.max:
            extras.append(f"{s.min or '…'} .. {s.max or '…'}")
        if s.step:
            extras.append(f"step {s.step}")
        if s.playing:
            extras.append(f"was playing, period {s.period_s} s")
        if not s.has_slider:
            extras.append("a constant")
        lines.append(f"- `{s.name}` = {s.value:g}" + (f" ({'; '.join(extras)})" if extras else ""))
    lines.append("\n## Drawn")
    for d in graph.drawn:
        dom = ", ".join(f"{k} in [{lo}, {hi}]" for k, (lo, hi) in d.domain.items())
        extra = f" label {d.label.text!r}" if d.label else ""
        lines.append(f"- {d.kind} `{d.name}({', '.join(d.args)})`{' ' + dom if dom else ''}"
                     f"{' (hidden)' if d.hidden else ''}{' in ' + repr(d.folder) if d.folder else ''}: "
                     f"`{d.latex}`{extra}")
    if graph.images:
        lines.append("\n## Images (pictures, not math: place them by hand)")
        lines += [f"- {im.name or im.id} at {im.center}, {im.width} × {im.height}"
                  f"{', opacity ' + im.opacity if im.opacity else ''}" for im in graph.images]
    if graph.view is not None:
        lines.append(f"\n## Camera\n- phi {np.degrees(graph.view.phi):.1f}°, theta {np.degrees(graph.view.theta):.1f}°"
                     f" (`set_camera_orientation(phi={graph.view.phi:.4f}, theta={graph.view.theta:.4f})`)")
    if graph.viewport:
        lines.append(f"- viewport {graph.viewport}")
    lines.append("")
    lines.append(render_storyboard(storyboard(graph)))
    if graph.untranslated:
        lines.append("\n## Not translated (write these by hand)")
        lines += [f"- `{latex}`: {why}" for latex, why in graph.untranslated]
    if graph.skipped:
        lines.append("\n## Skipped")
        lines += [f"- {what}: {why}" for what, why in graph.skipped]
    return "\n".join(lines) + "\n"


__all__ = ["DRAWABLE", "FUNCS", "Definition", "Drawn", "Folder", "Graph", "Image", "Item", "Label", "Note",
           "Notebook", "Slider", "brief", "desmos_screen", "desmos_view", "load", "read", "read_notebook"]
