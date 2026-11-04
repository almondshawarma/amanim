"""
The storyboard: Aman's Desmos habits, recognised, each with what it becomes in a clip
or an explorable.

Read from 41 of his graphs (2026-11-04), the moves are:

- **morph:** a 0→1 slider s in ``(1−s)·A + s·B``. Desmos's way to animate, Manim's ``Transform``;
- **reveal:** a curve's or surface's domain ending at a slider (a path drawn up to now, a
  torus unrolling, a trap cut away): ``Create`` or a trail;
- **clock:** a slider left playing, or a time variable: ``self.clock()``;
- **cases:** a step-1 selector over a list or piecewise: one section per case, ``Transform``
  between them;
- **drag:** a point the reader moves: a tracker on a path in a clip, a handle in an explorable;
- **readout:** a label with live values (``${k}``): a ``DecimalNumber`` or a redrawn label;
- **anchor:** a hidden point that only carries a label: the label, placed;
- **sound:** ``tone()``: a computed tone stem (``self.tone``);
- **chapters:** folders, in order; a hidden folder is an optional layer; notes are captions;
- **questions:** notes and labels that ask something: ask them after the clip.

It also reads two things that hurt: numbers typed in where a constant should be computed,
and parameters a folder or note admits are only for show.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .graph import Graph, Item
from .latex import walk

# CODATA 2018 / SI-exact values, to catch a constant typed in from memory.
CONSTANTS = {
    "elementary charge e (C)": 1.602176634e-19,
    "atomic mass unit (kg)": 1.66053906660e-27,
    "speed of light c (m/s)": 299792458.0,
    "Planck constant h (J s)": 6.62607015e-34,
    "Boltzmann constant k_B (J/K)": 1.380649e-23,
    "vacuum permittivity ε0 (F/m)": 8.8541878128e-12,
    "vacuum permeability μ0 (H/m)": 1.25663706212e-6,
    "electron mass (kg)": 9.1093837015e-31,
    "proton mass (kg)": 1.67262192369e-27,
    "Avogadro constant (1/mol)": 6.02214076e23,
    "standard gravity (m/s²)": 9.80665,
    "middle C (Hz)": 261.6255653,
}


@dataclass
class Move:
    kind: str
    names: list[str]              # the sliders or items it's about
    ids: list[str]                # Desmos expression ids
    evidence: str                 # the latex or note that shows it
    clip: str                     # what it becomes in a Manim clip
    explorable: str               # what it becomes on a web page
    folder: str | None = None


@dataclass
class Section:
    title: str
    folder: str | None
    optional: bool                # a hidden folder: off until the reader turns it on
    captions: list[str] = field(default_factory=list)
    items: list[str] = field(default_factory=list)
    moves: list[Move] = field(default_factory=list)


@dataclass
class Storyboard:
    sections: list[Section]
    moves: list[Move]
    questions: list[str]
    constants: list[str]          # typed numbers that are near, but not, a known constant
    for_show: list[str]           # parameters the graph itself calls arbitrary or display-only


def _aliases(graph: Graph) -> dict[str, str]:
    """``a = t_{ime}``: a definition that is just another name."""
    return {d.name: d.node[1] for d in graph.definitions if not d.args and d.node and d.node[0] == "name"}


def _resolve(name: str, aliases: dict[str, str], sliders: set[str]) -> str | None:
    seen = set()
    while name not in sliders and name in aliases and name not in seen:
        seen.add(name)
        name = aliases[name]
    return name if name in sliders else None


def storyboard(graph: Graph) -> Storyboard:
    sliders = {s.name: s for s in graph.sliders}
    aliases = _aliases(graph)
    nodes = [(d.id, d.name, d.node, d.folder, d.latex) for d in graph.definitions if d.node is not None]
    nodes += [(it.id, it.name, it.node, it.folder, it.latex) for it in graph.drawn if it.node is not None]
    moves: list[Move] = []

    def slider_names(text: str) -> set[str]:
        found = set(re.findall(r"p\.(\w+)", text)) | set(re.findall(r"(\w+)\(\)", text))
        return {s for s in (_resolve(n, aliases, set(sliders)) for n in found) if s}

    # morph: (1 - s)·A + s·B
    morph: dict[str, list[tuple[str, str, str | None]]] = {}
    for eid, _name, node, folder, latex in nodes:
        for sub in walk(node):
            if sub[0] == "bin" and sub[1] == "-" and sub[2] == ("num", "1") and sub[3][0] == "name":
                s = _resolve(sub[3][1], aliases, set(sliders))
                if s:
                    morph.setdefault(s, []).append((eid, latex, folder))
    for s, uses in morph.items():
        moves.append(Move("morph", [s], [u[0] for u in uses], uses[0][1],
                          f"Transform from the s=0 picture to the s=1 one (a ValueTracker for {s}, 0 → 1); the "
                          "lerp (1−s)A + sB is what Transform does, so keep it only if the in-between frames matter",
                          f"a scrubbable {s} slider with Play", uses[0][2]))

    # reveal: a domain that ends at a slider
    for it in graph.drawn:
        driving = set()
        for lo, hi in it.domain.values():
            driving |= slider_names(lo) | slider_names(hi)
        if driving:
            what = "unroll or cut away the surface" if it.kind == "surface" else "draw the path up to the tracker"
            moves.append(Move("reveal", sorted(driving), [it.id], it.latex,
                              f"{what}: an always_redraw over [start, tracker] (or Create for a one-shot)",
                              "the same slider, bound to the domain", it.folder))

    # clock: playing sliders and time variables
    for s in graph.sliders:
        timeish = s.name in ("t", "t_ime", "time", "T_ime") or s.name.startswith("t_")
        if s.playing or (timeish and s.has_slider and s.name not in morph):
            moves.append(Move("clock", [s.name], [s.id], s.latex,
                              f"drive {s.name} from self.clock() (period {s.period_s} s in Desmos)",
                              "an animation loop", s.folder))

    # cases: a step-1 selector
    for s in graph.sliders:
        if str(s.step) not in ("1", "1.0"):
            continue
        used = []
        for eid, _name, node, folder, latex in nodes:
            for sub in walk(node):
                if (sub[0] == "index" and sub[2][0] == "name" and _resolve(sub[2][1], aliases, set(sliders)) == s.name) \
                        or (sub[0] == "cmp" and sub[1] == "==" and sub[2] == ("name", s.name)):
                    used.append((eid, latex, folder))
                    break
        if used:
            moves.append(Move("cases", [s.name], [u[0] for u in used], used[0][1],
                              f"one section per value of {s.name} ({s.min} … {s.max}), Transform between them",
                              f"a {s.name} picker", s.folder))

    # drag: points the reader moves
    for it in graph.drawn:
        if it.kind != "point" or it.drag == "NONE" or it.node is None:
            continue
        movers = sorted({_resolve(n[1], aliases, set(sliders)) for n in walk(it.node) if n[0] == "name"} - {None})
        if movers and (it.drag or it.node[0] == "tuple"):
            moves.append(Move("drag", movers, [it.id], it.latex,  # type: ignore[arg-type]
                              f"move {', '.join(movers)} along a path you choose (the reader dragged it)",
                              "a draggable handle", it.folder))

    # readouts and anchors
    for it in graph.drawn:
        if it.label and it.label.live:
            moves.append(Move("readout", [py for _, py in it.label.live], [it.id], it.label.text,
                              "a DecimalNumber (or a redrawn MathTex) bound to these values",
                              "a live label", it.folder))
        if it.label and it.hidden and it.kind == "point":
            moves.append(Move("anchor", [it.name], [it.id], it.label.text,
                              "a label at this point, no dot (use self.place to keep it clear)",
                              "a label, no marker", it.folder))

    # sound
    for it in graph.drawn:
        if it.kind == "tone":
            moves.append(Move("sound", [it.name], [it.id], it.latex,
                              "self.tone(...) with these frequencies and gains (a stem for Resolve)",
                              "Web Audio", it.folder))

    questions = [q for n in graph.notes for q in _questions(n.text)]
    questions += [q for it in graph.drawn if it.label for q in _questions(it.label.text)]

    moves = _merged(moves)
    sections = _sections(graph, moves)
    return Storyboard(sections, moves, questions, _typed_constants(graph), _for_show(graph))


def _merged(moves: list[Move]) -> list[Move]:
    """Eight curves revealed by the same slider in one folder are one move."""
    out: dict[tuple, Move] = {}
    for m in moves:
        key = (m.kind, tuple(m.names), m.folder)
        if key in out:
            out[key].ids += [i for i in m.ids if i not in out[key].ids]
        else:
            out[key] = m
    return list(out.values())


def _questions(text: str) -> list[str]:
    out = []
    for part in re.split(r"(?<=[.!?])\s+", text.replace("`", "")):
        if part.strip().endswith("?"):
            out.append(part.strip())
    return out


def _sections(graph: Graph, moves: list[Move]) -> list[Section]:
    opening = Section("Opening", None, False)
    sections = [opening]
    by_title: dict[str, Section] = {}
    pending: list[str] = []
    notes = {n.id: n for n in graph.notes}
    folders = {f.id: f for f in graph.folders}
    seen_folder = False
    for eid, what in graph.order:
        if what == "folder":
            f = folders[eid]
            sec = Section(f.title or "(untitled folder)", f.title, f.hidden, list(pending))
            pending = []
            sections.append(sec)
            by_title[f.title] = sec
            seen_folder = True
        elif what == "note" and notes[eid].folder is None:
            (pending if seen_folder else opening.captions).append(notes[eid].text.strip())
    if pending:
        sections.append(Section("Closing", None, False, pending))
    for n in graph.notes:
        if n.folder and n.folder in by_title:
            by_title[n.folder].captions.append(n.text.strip())
    for it in graph.drawn:
        (by_title.get(it.folder or "", opening)).items.append(it.id)
    for m in moves:
        (by_title.get(m.folder or "", opening)).moves.append(m)
    return [s for s in sections if s.captions or s.items or s.moves or s is opening]


def _typed_constants(graph: Graph) -> list[str]:
    out = []
    texts = [s.latex for s in graph.sliders] + [d.latex for d in graph.definitions]
    for latex in texts:
        for mant, exp in re.findall(r"(\d+(?:\.\d+)?)\s*\\(?:cdot|times)\s*10\^\{(-?\d+)\}", latex):
            out += _match(float(mant) * 10.0 ** int(exp), f"{mant}·10^{exp}", latex)
        for num in re.findall(r"(?<![\d.^{])(\d{5,}(?:\.\d+)?|\d+\.\d{3,})(?![\d}])", latex):
            out += _match(float(num), num, latex)
    return sorted(set(out))


def _match(value: float, shown: str, latex: str) -> list[str]:
    """Flag a typed number only when the constant nearest it is near but not equal: 1.66054e-27 is the
    atomic mass unit to the digits typed (fine), 1.6e-19 is e off by 0.14% (compute it)."""
    best = None
    for name, exact in CONSTANTS.items():
        for scale in (1.0, 0.5, 2.0):                 # half and double too: an octave down from middle C
            rel = abs(value - exact * scale) / (exact * scale)
            if best is None or rel < best[0]:
                best = (rel, name if scale == 1.0 else f"{scale:g} × {name}", exact * scale)
    if best is None or not 1e-5 < best[0] < 0.02:
        return []
    rel, what, exact = best
    return [f"`{shown}` in `{latex}` is {what} = {exact:.10g}, off by {rel:.2%}: compute it, don't type it"]


def _for_show(graph: Graph) -> list[str]:
    hints = ("arbitrar", "for user experience", "display", "scaled for", "for visual", "just for")
    flagged_folders = {n.folder for n in graph.notes if n.folder and any(h in n.text.lower() for h in hints)}
    out = [s.name for s in graph.sliders if s.folder in flagged_folders or "display" in s.name or "scale" in s.name]
    out += [d.name for d in graph.definitions if d.folder in flagged_folders or "display" in d.name]
    return sorted(set(out))


def render(sb: Storyboard) -> str:
    lines = ["## Storyboard"]
    if sb.moves:
        lines.append("### Your moves in this graph")
        for m in sb.moves:
            lines.append(f"- **{m.kind}** `{', '.join(m.names)}`: {m.clip}. *Web:* {m.explorable}. "
                         f"(`{m.evidence[:90]}`)")
    lines.append("### Sections, in the graph's order")
    for k, s in enumerate(sb.sections, 1):
        tag = " *(optional layer: hidden in Desmos)*" if s.optional else ""
        lines.append(f"{k}. **{s.title}**{tag}: {len(s.items)} drawn, {len(s.moves)} moves")
        lines += [f"   - caption: {c[:160]}" for c in s.captions if c]
    if sb.questions:
        lines.append("### Questions the graph asks (ask them after; don't answer them in the clip)")
        lines += [f"- {q}" for q in sb.questions]
    if sb.constants:
        lines.append("### Typed constants")
        lines += [f"- {c}" for c in sb.constants]
    if sb.for_show:
        lines.append("### For show (the graph says so): label them as illustrative, or compute them")
        lines.append("- " + ", ".join(f"`{n}`" for n in sb.for_show))
    return "\n".join(lines)


__all__ = ["Item", "Move", "Section", "Storyboard", "render", "storyboard"]
