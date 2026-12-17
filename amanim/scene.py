"""scene.py — Scenes that check themselves: layout, stills, motion, and the moments that want a sound.

Moved here from mnemosyne's ``mn_style.py`` (2026-12-12) so every project gets the same safety net; mnemosyne's
``MnScene`` is now this with mnemosyne's own tokens. Nothing here knows a brand: colours, sizes and the log prefix come from a
:class:`Look` on the scene class (``look = brand.look()``, see :mod:`amanim.brands`).

What a ``CheckedScene`` does, at every ``next_section()`` and at the end:

- **Layout.** Text pushed off the frame (past ``look.safe``), text overlapping text, text over a shape passed to
  ``keep_clear()``, and text drawn smaller than ``look.small`` (scaled or zoomed, as drawn). Each prints a
  ``<PREFIX>-LAYOUT [section] ...`` line.
- **Stills.** A section's last frame is its still (mnemosyne's /watch shows it; a teaching video's chapter thumbnail
  is the same idea). Nearly empty, only the caption left, ended on a fade-out, or (3D) ended on a camera move back to
  where it began, or still turning: reported. Clean up at the start of a section, never the end.
- **Motion.** ``self.clock()`` is the drawn frame's own time, so it never stalls at a play. Every play is checked for
  freezing something that was moving (FadeIn/FadeOut pause a mobject's updaters, so it stands still, then snaps):
  ``<PREFIX>-MOTION``. Fade moving things through a tracker (``amanim.glow.fader``).
- **Sound.** ``self.cue(label, at=, kind=, strength=)`` marks a moment (``<PREFIX>-CUE``), ``self.tone(name, fn)``
  samples a computed pitch every frame (``<PREFIX>-TONE``). Sections, captions and cards cue themselves.
  :mod:`amanim.cues` turns those lines into a Resolve marker EDL and WAV stems.

- **The voice.** ``self.line(text)`` is a voiceover line that takes as long as it takes to say: an estimate until
  it's recorded, then the recording's own length (``AMANIM_VOICE``, written by :mod:`amanim.retime`). Fill it with
  ``room()``, ``beats()`` or a hold. A beat whose picture can't fit its line prints ``<PREFIX>-VOICE``.

Plus label placement that asks the layout check *before* drawing (``place``), one caption line (``note``),
``clean``, ``bring_in`` for live mobjects, and optional title/end cards.

``CheckedScene3D`` adds what a tilted camera breaks (pinned overlays, facing labels, projected checks);
``CheckedZoomScene`` keeps captions and pins fixed while the frame pans and zooms.
"""

from __future__ import annotations

import json
import math
import os
import re
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from itertools import combinations
from typing import Any, TypeVar

import numpy as np
from manim import (DOWN, LEFT, ORIGIN, OUT, PI, RIGHT, UP, Animation, AnimationGroup, BackgroundRectangle, Create,
                   DecimalNumber, FadeIn, FadeOut, FullScreenRectangle, Line, ManimColor, MarkupText, MathTex, Mobject,
                   MovingCameraScene, Scene, SingleStringMathTex, Tex, TexTemplate, Text, ThreeDScene, ValueTracker,
                   VGroup, VMobject, Wait, always_redraw, config, linear)
from manim.animation.animation import prepare_animation
from manim.mobject.mobject import _AnimationBuilder

M = TypeVar("M", bound=Mobject)
Box = tuple[float, float, float, float]
TEXT_TYPES = (DecimalNumber, SingleStringMathTex, Text, MarkupText)


@dataclass(frozen=True)
class Look:
    """What a checked scene needs from a brand: four colours, the type sizes, margins, and how it reports.

    ``small`` is the floor: nothing on screen is drawn smaller (at 720p on a phone held sideways, 32 is about body
    text). ``safe`` is how far text keeps from the frame's edge. ``log_prefix`` starts every report line
    (mnemosyne's render.json collects ``MN-`` lines). ``tex_template`` sets words and math in the brand's face."""

    ground: ManimColor = field(default_factory=lambda: ManimColor("#0f141b"))
    ink: ManimColor = field(default_factory=lambda: ManimColor("#e3e8ef"))
    muted: ManimColor = field(default_factory=lambda: ManimColor("#97a3b4"))
    accent: ManimColor = field(default_factory=lambda: ManimColor("#8aa4f2"))
    title: float = 48
    body: float = 40
    small: float = 32
    safe: float = 0.3
    label_z: int = 5
    pin_z: int = 10
    log_prefix: str = "MN"
    channel: str = ""
    cards: bool = False
    end_card_lines: tuple[str, ...] = ("Every number in this clip is computed,",
                                       "and checked against an independent result.")
    tex_template: TexTemplate | None = None

    def with_(self, **kw: Any) -> Look:
        """A copy with some fields changed: ``look.with_(log_prefix="VID")``."""
        return replace(self, **kw)


# ---------- text, as functions of a look (scenes call the bound methods: self.tex, self.words, self.backed) ----------

def tex(*parts: str, size: float = 40, color: ManimColor | str = "#e3e8ef", template: TexTemplate | None = None,
        **kw: Any) -> MathTex:
    """Math. Several parts make separately addressable pieces."""
    if template is not None:
        kw.setdefault("tex_template", template)
    return MathTex(*parts, font_size=size, color=color, **kw)


def words(text: str, size: float = 40, color: ManimColor | str = "#e3e8ef", template: TexTemplate | None = None,
          **kw: Any) -> Tex:
    """A line of text, set by LaTeX so it matches the math beside it. Inline math goes in $...$. A bare % is
    escaped: in LaTeX it starts a comment, which ate the rest of a caption ("within 1% of ...") and failed the
    render."""
    if template is not None:
        kw.setdefault("tex_template", template)
    return Tex(re.sub(r"(?<!\\)%", r"\\%", text), font_size=size, color=color, **kw)


def backed(m: Mobject, ground: ManimColor | str = "#0f141b", opacity: float = 0.88, buff: float = 0.12) -> VGroup:
    """`m` on a plate of the background colour, so a grid or field lines behind it don't cut through the letters."""
    plate = BackgroundRectangle(m, color=ground, fill_opacity=opacity, buff=buff)
    return VGroup(plate, m)


def arrange_rows(rows: Sequence[Mobject], buff: float = 0.35) -> VGroup:
    """Equations stacked and aligned on their left edges: how a derivation reads on paper."""
    return VGroup(*rows).arrange(DOWN, aligned_edge=LEFT, buff=buff)


# ---------- the layout check's geometry ----------

def _state(m: Mobject) -> np.ndarray:
    """Everything an updater can change that shows: every point of the family, and every opacity."""
    fam = m.family_members_with_points()
    if not fam:
        return np.zeros(0)
    parts = [f.points.ravel() for f in fam]
    parts += [np.array([f.get_fill_opacity(), f.get_stroke_opacity()]) for f in fam if isinstance(f, VMobject)]
    return np.concatenate(parts)


def _leaf_animations(args: Iterable[object]) -> list[Animation]:
    """The animations a play() will run, groups (LaggedStart, Succession) opened up and `.animate` built."""
    out: list[Animation] = []
    for a in args:
        if isinstance(a, Wait) or not isinstance(a, (Animation, _AnimationBuilder)):
            continue
        anim = prepare_animation(a)
        if isinstance(anim, AnimationGroup):
            out.extend(_leaf_animations(anim.animations))
        else:
            out.append(anim)
    return out


def _texts(mobs: Iterable[Mobject]) -> list[Mobject]:
    """The outermost text mobjects under `mobs`: a MathTex counts once, not once per glyph. A group marked
    `backdrop = True` (amanim's depth_plate: faint math out of focus behind everything) is set dressing, not text to
    read, so it's skipped."""
    found: list[Mobject] = []

    def walk(m: Mobject) -> None:
        if getattr(m, "backdrop", False):
            return
        if isinstance(m, TEXT_TYPES):
            found.append(m)
            return
        for sub in m.submobjects:
            walk(sub)

    for m in mobs:
        walk(m)
    return [m for m in found if _visible(m)]


def _visible(m: Mobject) -> bool:
    family = [f for f in m.get_family() if f.has_points()]
    if not family:
        return False
    return any(max(f.get_fill_opacity(), f.get_stroke_opacity()) > 0.05 for f in family if isinstance(f, VMobject))


def _overlap(a: Box, b: Box) -> float:
    ax0, ax1, ay0, ay1 = a
    bx0, bx1, by0, by1 = b
    return max(0.0, min(ax1, bx1) - max(ax0, bx0)) * max(0.0, min(ay1, by1) - max(ay0, by0))


def _meet(a: Box, b: Box) -> bool:
    """Whether two boxes touch at all. Not an area test: a straight horizontal line's box has no height."""
    return a[0] <= b[1] and b[0] <= a[1] and a[2] <= b[3] and b[2] <= a[3]


def _name(m: Mobject) -> str:
    if isinstance(m, DecimalNumber):
        return f"number {m.get_value():g}"
    s = getattr(m, "tex_string", None) or getattr(m, "text", None) or type(m).__name__
    return repr(str(s)[:40])


def _segment_hits(p: np.ndarray, q: np.ndarray, box: Box) -> bool:
    """Whether the segment p-q passes through the box (Liang-Barsky clipping, x and y only)."""
    x0, x1, y0, y1 = box
    dx, dy = q[0] - p[0], q[1] - p[1]
    lo, hi = 0.0, 1.0
    for step, room in ((-dx, p[0] - x0), (dx, x1 - p[0]), (-dy, p[1] - y0), (dy, y1 - p[1])):
        if step == 0:
            if room < 0:
                return False
            continue
        t = room / step
        if step < 0:
            lo = max(lo, t)
        else:
            hi = min(hi, t)
        if lo > hi:
            return False
    return True


def _visible_anywhere(m: Mobject) -> bool:
    return any(f.has_points() and (not isinstance(f, VMobject) or max(f.get_fill_opacity(), f.get_stroke_opacity()) > 0.05)
               for f in m.get_family())


def _related(a: Mobject, b: Mobject) -> bool:
    """Parts of one formula (a matrix's entries, a DecimalNumber's glyphs) may touch."""
    return a in b.get_family() or b in a.get_family()


PAUSE = 0.25               # the least silence after a recorded line. There's no most: a pause in a script that's read aloud
                           # is meant, so it's kept, unless AMANIM_LONGEST_PAUSE (retime's --longest-pause) trims it
LAST_PAUSE = 0.9           # after the last line, where the recording doesn't say
STRETCH = (0.6, 1.6)       # how far voice_stretch may change a move: past this it looks wrong, so the rest is a hold
LATE_OK = 0.5              # seconds of extra silence after a line before it's reported


def _estimate(text: str) -> float:
    """Seconds a line takes to say at an explainer's pace, with λ₀ counted as the two words it is, and a breath."""
    from amanim.cues import WORDS_PER_SECOND
    from amanim.voice import spoken

    return len(spoken(text)) / WORDS_PER_SECOND + 0.3


@dataclass(frozen=True)
class _Said:
    """The line being said: when it started, and its span of the recording if there is one."""

    text: str
    at: float
    span: Any = None                  # an amanim.voice.Span

    def recorded(self) -> float:
        """Its length in the recording, with the pause after it; 0 if it isn't there."""
        s = self.span
        if s is None or s.start is None or s.end is None:
            return 0.0
        longest = float(os.environ.get("AMANIM_LONGEST_PAUSE") or "inf")
        pause = LAST_PAUSE if s.pause is None else max(min(s.pause, longest), PAUSE)
        return float(s.end - s.start + pause)


class _Recording:
    """The lines of a recording, handed out in the script's order."""

    def __init__(self, path: str) -> None:
        from pathlib import Path

        from amanim.voice import Span, read_lines

        self.missing = Span
        self.left = read_lines(Path(path))

    def next(self, text: str) -> Any:
        """The first unused span with this text. A line the scene has and the recording doesn't is a Span with no
        start, so it's timed by estimate and reported, and the lines after it still find theirs."""
        for i, s in enumerate(self.left):
            if s.text == text:
                return self.left.pop(i)
        return self.missing(text)


class CheckedScene(Scene):
    """A Scene that checks its layout at every section break and at the end (see the module docstring), and asks the
    same check before drawing: `place(text, at, toward=, avoid=)` puts a label at the first clear spot around a point.
    Also `note()` (the one caption), `keep_clear()`, `clean()` (at the start of a section), and `bring_in()`.

    Set ``look`` on your subclass (``look = use_brand("dark").look()``); the default is a neutral dark look."""

    look: Look = Look()
    voice_stretch = False      # True: plays written with fixed run_times also follow a recording's pace (see line())

    # -- the look, bound: text that matches the scene's brand --

    def tex(self, *parts: str, size: float | None = None, color: ManimColor | None = None, **kw: Any) -> MathTex:
        return tex(*parts, size=self.look.body if size is None else size, color=color or self.look.ink,
                   template=self.look.tex_template, **kw)

    def words(self, text: str, size: float | None = None, color: ManimColor | None = None, **kw: Any) -> Tex:
        return words(text, size=self.look.body if size is None else size, color=color or self.look.ink,
                     template=self.look.tex_template, **kw)

    def backed(self, m: Mobject, opacity: float = 0.88, buff: float = 0.12) -> VGroup:
        return backed(m, ground=self.look.ground, opacity=opacity, buff=buff)

    def cards(self) -> bool:
        """Whether this render gets a title card and an end card (mnemosyne turns them on for exports)."""
        return self.look.cards

    def _log(self, kind: str, message: str) -> None:
        print(f"{self.look.log_prefix}-{kind} {message}", flush=True)

    def setup(self) -> None:
        super().setup()
        self._clear: list[Mobject] = []
        self._caption: Mobject | None = None
        self._section = "start"
        path = os.environ.get("AMANIM_VOICE", "")
        self._recorded = _Recording(path) if path else None
        self._said: _Said | None = None
        self._voice_until: float | None = None
        self._stretching = True
        self._begin_section()
        if self.cards():
            self.title_card()

    # -- cards: off unless look.cards (or a subclass's cards()) says so --

    def clip_info(self) -> dict[str, Any]:
        """The scene module's CLIP block: the title, the credits."""
        clip = getattr(sys.modules.get(type(self).__module__), "CLIP", None)
        return clip if isinstance(clip, dict) else {}

    def title_card(self) -> None:
        """The opening card: the title (its part before a colon, large; the rest beneath), and the channel's name
        once it has one. It fades out before the scene starts, and its section counts for no still."""
        lk = self.look
        head, _, rest = str(self.clip_info().get("title") or type(self).__name__).partition(":")
        main = self.words(head.strip(), size=lk.title + 8)
        half = max(main.width, 3.0) / 2
        line = Line(half * LEFT, half * RIGHT, color=lk.accent, stroke_width=3)
        parts: list[Mobject] = [main, line]
        if rest.strip():
            parts.append(self.words(rest.strip(), size=lk.body, color=lk.muted))
        if lk.channel:
            parts.append(self.words(lk.channel, size=lk.small, color=lk.muted))
        card = self._on_screen(VGroup(*parts).arrange(DOWN, buff=0.3))
        self.cue(head.strip(), kind="title")
        self.play(FadeIn(card[0], shift=0.15 * UP), Create(card[1]), *(FadeIn(p) for p in card[2:]), run_time=1.2)
        self.wait(1.8)
        self.play(FadeOut(card), run_time=0.6)
        self._begin_section()          # the card's own section ends empty on purpose

    def end_card(self) -> None:
        """The closing card. The scene keeps moving under a cover that fades in (a FadeOut of everything would
        freeze it: MOTION), then: the look's end-card lines, the clip's CLIP['credits'], and the tools."""
        lk = self.look
        cover = FullScreenRectangle(fill_color=lk.ground, fill_opacity=0.0, stroke_width=0)
        cover = self._on_screen(cover).set_z_index(lk.pin_z + 1)
        rows: list[Mobject] = [self.words(s, size=lk.body) for s in lk.end_card_lines]
        lead = len(rows)
        credits = [str(c) for c in self.clip_info().get("credits") or []]
        if credits:
            rows.append(self.words("Sources and credits", size=lk.small + 4, color=lk.accent))
            rows += [self.words(c, size=lk.small, color=lk.muted) for c in credits]
        rows.append(self.words("Made with Manim Community Edition and amanim", size=lk.small, color=lk.muted))
        card = VGroup(*rows).arrange(DOWN, buff=0.22)
        card[lead:].shift(0.25 * DOWN)
        card = self._on_screen(card.move_to(ORIGIN)).set_z_index(lk.pin_z + 2)
        self.add(cover)
        self.play(cover.animate.set_fill(opacity=1.0), run_time=0.8)
        self.remove(*[m for m in self.mobjects if m is not cover          # hidden now: nothing under it is drawn,
                      and not getattr(m, "mn_sound", False)])              # but the sound keeps sampling
        self._caption = None
        self.play(FadeIn(card, shift=0.1 * UP), run_time=0.8)
        self.wait(4.5)

    def _begin_section(self) -> None:
        self._plays = 0
        self._ink_peak = 0.0
        self._ink_last: float | None = None
        self._ink_before_last: float | None = None
        self._last_kind = "none"
        self._placed: list[Mobject] = []

    # -- automatic label placement: the layout check, asked before a label is drawn instead of after --

    def place(self, text: str | Mobject, at: Sequence[float] | np.ndarray, color: ManimColor | None = None,
              size: float | None = None, toward: Sequence[float] | np.ndarray | None = None, plate: bool = False,
              avoid: Sequence[Mobject] = (), gap: float = 0.15) -> Mobject:
        """A label beside the point `at`, at the first spot around it that the layout check would call clear: inside
        the frame, off every text on screen (and every label placed this section, shown or not), and off every
        kept-clear shape and anything in `avoid`.

        Spots are tried in rings around the point, `gap` from it and then further out. In each ring it starts on
        the screen direction of `toward` (a vector's own direction puts its label past the tip) or on the right,
        then turns 45 degrees at a time. When no spot is clear it keeps the least bad one, and the layout check
        reports it. In 3D the spot is judged from the camera as it is now: place labels after the camera is set,
        and again for a view that changes them. Returns the label unshown, like `label()`: FadeIn it."""
        lab = self._new_label(text, at, color or self.look.ink, self.look.small if size is None else size, plate)
        anchor = np.asarray(at, dtype=float)
        right, up = self._screen_basis()
        others = [self.screen_box(t) for t in _texts([*self.mobjects, *self._placed])
                  if t not in lab.get_family()]
        shown = {id(f) for top in self.mobjects for f in top.get_family()}
        shapes = [p for c in self._clear for p in ([c] if id(c) in shown else c.submobjects) if id(p) in shown]
        shapes += list(avoid)
        base = 0.0
        if toward is not None:
            s = self._screen_direction(np.asarray(toward, dtype=float))
            if np.linalg.norm(s) > 1e-6:
                base = float(np.arctan2(s[1], s[0]))
        lab.move_to(anchor)
        x0, x1, y0, y1 = self.screen_box(lab)
        w, h = x1 - x0, y1 - y0
        best: tuple[float, np.ndarray] | None = None
        for dist in (gap, gap + 0.35, gap + 0.8):
            for k in (0, 1, -1, 2, -2, 3, -3, 4):
                ang = base + k * PI / 4
                u = np.array([np.cos(ang), np.sin(ang)])
                reach = dist + abs(u[0]) * w / 2 + abs(u[1]) * h / 2   # center so the box's edge is `dist` away
                spot = anchor + reach * (u[0] * right + u[1] * up)
                lab.move_to(spot)
                cost = self._placement_cost(self.screen_box(lab), others, shapes, lab)
                if cost == 0:
                    self._placed.append(lab)
                    return lab
                if best is None or cost < best[0]:
                    best = (cost, spot)
        assert best is not None
        lab.move_to(best[1])
        self._placed.append(lab)
        return lab

    def _new_label(self, text: str | Mobject, at: Sequence[float] | np.ndarray, color: ManimColor, size: float,
                   plate: bool) -> Mobject:
        lab: Mobject = self.tex(text, size=size, color=color) if isinstance(text, str) else text
        return (self.backed(lab) if plate else lab).move_to(np.asarray(at, dtype=float)).set_z_index(self.look.label_z)

    def _screen_basis(self) -> tuple[np.ndarray, np.ndarray]:
        """World vectors that move a label one frame unit right and one up on screen. The 3D scene projects."""
        frame = getattr(self.renderer.camera, "frame", None)
        s = frame.width / config.frame_width if frame is not None else 1.0
        return s * RIGHT, s * UP

    def _screen_direction(self, v: np.ndarray) -> np.ndarray:
        return v[:2]

    def _placement_cost(self, box: Box, others: list[Box], shapes: Sequence[Mobject], lab: Mobject) -> float:
        """0 when the spot is clear; otherwise how bad it is: off the frame, then on text, then across shapes."""
        x0, x1, y0, y1 = box
        safe = self.look.safe
        half_w, half_h = config.frame_width / 2 - safe, config.frame_height / 2 - safe
        cost = 10 * (max(0.0, -half_w - x0) + max(0.0, x1 - half_w) + max(0.0, -half_h - y0) + max(0.0, y1 - half_h))
        cost += sum(_overlap(box, o) for o in others)
        cost += sum(0.5 for s in shapes if s not in lab.get_family() and _meet(box, self.screen_box(s))
                    and self._crosses(box, s))
        return cost

    def keep_clear(self, *mobs: Mobject) -> None:
        """Text must not overlap these (a circuit, a surface): checked like text against text."""
        self._clear.extend(mobs)

    def note(self, text: str, run_time: float = 0.6) -> None:
        """Set the caption line at the bottom, replacing the last one. One caption at a time keeps the eye free."""
        lk = self.look
        new = self._on_screen(self.backed(self.words(text, size=lk.small + 4, color=lk.muted))
                              .to_edge(DOWN, buff=lk.safe))
        self.cue(text, kind="caption")                  # raw TeX: amanim.cues makes the marker's name plain
        if self._caption is None:
            self.play(FadeIn(new, shift=0.2 * UP), run_time=run_time)
        else:
            self.play(FadeOut(self._caption), FadeIn(new), run_time=run_time)
        self._caption = new

    def clean(self, *keep: Mobject, run_time: float = 0.6) -> None:
        """Fade out everything but `keep`, caption included. Call it at the START of a section, never at the end:
        a section's last frame is its still, and a section that ends on a fade-out shows nothing."""
        kept = {f for k in keep for f in k.get_family()}
        gone = [m for m in self.mobjects if m not in kept and any(f.has_points() for f in m.get_family())]
        if gone:
            self.play(*(FadeOut(m) for m in gone), run_time=run_time)
        if self._caption is not None and self._caption not in kept:
            self._caption = None
        self._clear = [c for c in self._clear if c in kept]
        self._placed = [p for p in self._placed if p in kept]

    def _zoom(self) -> float:
        """World units per screen unit: 1 unless the frame is zoomed (CheckedZoomScene)."""
        return 1.0

    def _on_screen(self, m: M) -> M:
        """Ready `m` to be drawn in screen space. A 2D camera already draws that way; the 3D scene pins it."""
        return m

    def bring_in(self, *builds: Callable[[], Mobject], anim: type[Animation] = FadeIn,
                 extra: Sequence[Animation] = (), **kw: object) -> list[Mobject]:
        """Animate live mobjects in: each `build()` is redrawn every frame from then on (always_redraw).

        Animating a live mobject directly fails when its number of parts changes between frames (field lines that
        cross a surface once, then three times): an animation pairs up parts when it starts. So animate a snapshot,
        then swap the live one in."""
        snapshots = [b() for b in builds]
        self.play(*(anim(s) for s in snapshots), *extra, **kw)  # pyright: ignore[reportArgumentType]
        live = [always_redraw(b) for b in builds]
        self.remove(*snapshots)
        self.add(*live)
        return live

    def next_section(self, name: str = "unnamed", *args: object, **kwargs: object) -> None:
        if self._voice_until is not None:     # a scene with its own pacing never sets it, and keeps its own
            self.finish_line()
        self._check_voice()
        self.check_layout()
        self.check_still()
        self._section = name
        self._begin_section()
        self.cue(name, kind="credits" if self.cards() and name == "credits" else "section")   # the end card's own
        super().next_section(name, *args, **kwargs)  # pyright: ignore[reportArgumentType]

    def tear_down(self) -> None:
        if self._voice_until is not None:
            self.finish_line()
        self._check_voice()
        if self.cards():
            self.next_section("credits")   # checks the scene's last section first, then the card's
            self.end_card()
        self.check_layout()
        self.check_still()
        super().tear_down()

    # -- the still: each section's last frame --

    def play(self, *args: Any, **kwargs: Any) -> None:
        args, kwargs = self._stretched(args, kwargs)
        frozen = self.frozen_candidates(args)
        before = self._ink_last
        super().play(*args, **kwargs)
        self.report_frozen(frozen)
        moves = [a for a in args if not isinstance(a, Wait)]
        if moves:   # a wait doesn't change what kind of ending this is
            self._last_kind = "fade-out" if all(isinstance(a, FadeOut) for a in moves) else "other"
            self._ink_before_last = before
        ink = self._ink()
        if ink is not None:
            self._plays += 1
            self._ink_last = ink
            self._ink_peak = max(self._ink_peak, ink)

    # -- motion: one clock, and an animation pauses the updaters of what it animates --

    def clock(self) -> ValueTracker:
        """The scene's clock, added to the scene: its value is the time of the frame being drawn. Drive everything
        that moves physically from it (positions, phases, pulses).

        Not the usual `tracker.add_updater(lambda m, dt: m.increment_value(dt))`: Manim steps each play through
        t = 0, 1/fps, ..., so every play's first frame comes with dt = 0. A dt clock then repeats a frame at every
        play, wait and caption, and loses 1/fps of physics each time (study mode saw it as a dip in the motion curve
        at each one, in the second Faraday draft). The renderer's own time counts the frames written, so this one
        advances exactly 1/fps per frame.

        The updater takes dt (and ignores it) on purpose: Manim renders a wait() as one frozen frame unless some
        mobject has a time-based updater (Scene.should_update_mobjects), so a clock without one froze every wait
        (the first draft of this clock did, in all four clips)."""
        # It starts at the renderer's time, not 0: a title card has already run before construct(), so a scene that
        # plans ahead from clock.get_value() would otherwise plan in the past, and everything driven by it would jump.
        c = ValueTracker(self.renderer.time)
        c.add_updater(lambda m, dt: m.set_value(self.renderer.time))
        self.add(c)
        return c

    # -- sound: moments and pitches for an exported video's sound (amanim.cues turns them into an EDL and stems) --

    def cue(self, label: str, at: float | None = None, kind: str = "hit", strength: float = 1.0) -> None:
        """Mark a moment that wants a sound: a flare, a hit, a reveal. `at` is on the scene clock (the video's own
        time, title card included; default now), so a moment computed ahead (an amanim `Flare`) can be cued when it's
        built. `kind` picks the marker's colour in Resolve (hit, absorb, emit, move, reveal; section, caption, title
        and credits are cued by themselves), and `strength` (an energy fraction, like a Flare's) goes in its name so
        the sound can be sized to it."""
        t = self.renderer.time if at is None else float(at)
        text = str(label) if kind == "say" else str(label)[:160]     # a script line is never cut short
        self._log("CUE", json.dumps({"t": round(t, 4), "kind": kind, "label": text,
                                     "strength": round(float(strength), 3)}))

    def sound(self, name: str, db: float = -16.0, at: float | None = None, **options: Any) -> None:
        """One synthesized effect from ``amanim.sound.SOUNDS`` ("whoosh", "bell", "thud"...), at `at` on the scene
        clock (default now), `db` against the voice. Options are that sound's own arguments, plus ``pan`` (-1 to 1).
        Nothing plays here: the kit writes ``<slug>-fx.wav`` (it needs ``pip install amanim[sound]``)."""
        t = self.renderer.time if at is None else float(at)
        self._log("SOUND", json.dumps({"t": round(t, 4), "name": name, "db": float(db), "options": options}))

    def rain(self, when: Any, db: float = -24.0, pitches: tuple[float, ...] = (880.0, 1174.0, 1318.0), every: int = 1,
             name: str = "plink") -> None:
        """One small sound per event of the physics, at its own moment on the scene clock: every particle lost, every
        decay, every count. The rhythm is then data the viewer hears. `when` may hold nan for "never happens"; `every`
        keeps one in that many when there are too many to tell apart."""
        t = np.asarray(when, dtype=float).ravel()
        self._log("SOUND", json.dumps({"rain": [round(float(x), 4) for x in np.sort(t[np.isfinite(t)])], "name": name,
                                       "db": float(db), "pitches": [float(p) for p in pitches], "every": int(every)}))

    def music(self, spec: dict[str, Any], db: float = -15.0) -> None:
        """The video's music, as an ``amanim.sound.score`` spec, `db` against the voice. Call it once. The times in its
        ``layers`` are the video's seconds, so they move when the picture is retimed only if you compute them from the
        scene: call this at the end, with the section starts you kept."""
        self._log("MUSIC", json.dumps({"spec": spec, "db": float(db)}))

    def say(self, text: str) -> None:
        """A line of voiceover, starting now. Nothing shows: it becomes a pink marker, a line of the timed script and
        a draft caption (amanim.cues). Write it beside the play it narrates, so the picture and the words are timed
        together; a line that needs more seconds than the picture gives is flagged in the script. ``line()`` is this
        plus the waiting, and is usually what you want."""
        self._check_voice()
        self.cue(text, kind="say")
        self._said = _Said(text, self.renderer.time, self._recorded.next(text) if self._recorded else None)

    # -- the voice leads: how long a line lasts, and filling it --

    def line_length(self, guess: float | None = None) -> float:
        """Seconds the line just said lasts. With a recording (``AMANIM_VOICE``), its own length there plus the pause
        the speaker left. Without one, `guess`, or an estimate from the words."""
        if self._said is None:
            return 0.0
        return self._said.recorded() or (_estimate(self._said.text) if guess is None else guess)

    def line(self, text: str) -> None:
        """Say `text`, after waiting out whatever is left of the line before. Then fill it: give a play
        ``run_time=self.room()``, spread several over it with ``beats()``, or leave it, and the next line (or section)
        holds the picture until the voice is done."""
        self.finish_line()
        self.say(text)
        self._voice_until = self.renderer.time + self.line_length()

    def room(self, at_least: float = 0.0) -> float:
        """Seconds left in the current line, at least `at_least`: a run_time that ends a move with the voice."""
        return max(at_least, (self._voice_until or 0.0) - self.renderer.time)

    def hold(self, seconds: float) -> None:
        """Let `seconds` pass. Override it to keep a long hold alive (a slow camera drift, say)."""
        if seconds > 1 / config.frame_rate:
            self._stretching = False             # already the voice's own seconds
            self.wait(seconds)
            self._stretching = True

    def finish_line(self) -> None:
        """Hold until the current line has been said. Whatever the scene holds after this is its own choice, so a
        picture that ran past the voice is judged (and reported) here."""
        if self._voice_until is not None:
            self._check_voice()
            self.hold(self.room())
            self._voice_until = None

    def beats(self, *steps: tuple[Any, float]) -> None:
        """Spread one line's moves over it, so the picture moves while the voice talks instead of finishing early and
        sitting still. A step is (animation or list of them, run_time), or (a function that plays, run_time); spare
        time is shared out as a hold after each step. If a recording says the line faster than the steps need, the
        animations tighten to fit, down to STRETCH's lower bound; a function plays at its own length."""
        need = sum(t for _, t in steps)
        tight = self._said is not None and self._said.recorded() > 0 and self.room() < need
        k = max(self.room() / need, STRETCH[0]) if tight and need else 1.0
        for i, (step, run_time) in enumerate(steps):
            if callable(step) and not isinstance(step, (Animation, _AnimationBuilder)):
                step()
            else:
                self._stretching = False         # fitted here already
                self.play(*(step if isinstance(step, (list, tuple)) else (step,)), run_time=run_time * k)
                self._stretching = True
            to_come = sum(t * k for _, t in steps[i + 1:])
            self.hold((self.room() - to_come) / (len(steps) - i))

    def _pace(self) -> float:
        """How much longer the current line is than the estimate its run_times were written for, within STRETCH."""
        s = self._said
        if not (self.voice_stretch and self._stretching and s is not None and s.recorded()):
            return 1.0
        return min(max(s.recorded() / _estimate(s.text), STRETCH[0]), STRETCH[1])

    def _stretched(self, args: Sequence[Any], kwargs: dict[str, Any]) -> tuple[Sequence[Any], dict[str, Any]]:
        """A play at the voice's pace. Eased moves and holds stretch; anything with a linear rate_func is left alone,
        because linear is how physics is drawn, and physics keeps its own rate (so does all on ``clock()``)."""
        k = self._pace()
        if k == 1.0 or kwargs.get("rate_func") is linear:
            return args, kwargs
        if "run_time" in kwargs:
            return args, {**kwargs, "run_time": kwargs["run_time"] * k}
        anims = [prepare_animation(a) for a in args]
        for a in anims:
            if isinstance(a, Wait):
                a.duration = a.run_time = a.run_time * k
            elif a.rate_func is not linear:
                a.run_time *= k
        return anims, kwargs

    def _check_voice(self) -> None:
        """Report a recorded line whose picture ran on after it: the next line starts late, after a silence."""
        s, self._said = self._said, None
        if s is None or s.span is None:
            return
        late = self.renderer.time - s.at - s.recorded()
        if s.span.start is None:
            self._log("VOICE", f"[{self._section}] not in the recording, timed by estimate: {s.text[:60]}")
        elif late > LATE_OK:
            self._log("VOICE", f"[{self._section}] the picture runs {late:.1f} s past the voice "
                               f"({s.recorded():.1f} s): {s.text[:60]}")

    def mark(self, label: str) -> None:
        """A note to the editor, now: "punch in here", "music drops". A fuchsia marker, nothing on screen."""
        self.cue(label, kind="edit")

    def tone(self, name: str, fn: Callable[[], float | tuple[float, float] | None], base_hz: float = 293.66,
             voice: str = "tone") -> None:
        """A computed pitch, sampled every frame, for a WAV stem: `fn()` returns a frequency ratio (to `base_hz`), or
        (ratio, loudness 0-1), or None for silence. Make the ratio the physics (a photon's energy over E₀) and the
        loudness what's on screen (how much of the packet is still in frame), so what's heard is as computed as
        what's seen. The default base is D4 (293.66 Hz); retune it in Resolve if the bed is in another key.
        `voice="buzz"` makes it an ambient bed instead (a faint harmonic hum and air, amanim.cues), for the
        energy in the scene: give it a low base (D2, 73.42 Hz) and a loudness that follows what's held. It keeps
        sounding under the end card."""
        self._log("TONE-TRACK", json.dumps({"name": str(name)[:40], "base_hz": float(base_hz), "voice": voice}))

        def sample(m: Mobject, dt: float) -> None:
            v = fn()
            ratio, amp = (None, 0.0) if v is None else (v if isinstance(v, tuple) else (v, 1.0))
            if ratio is not None and not (math.isfinite(ratio) and ratio > 0):
                ratio, amp = None, 0.0
            self._log("TONE", json.dumps([str(name)[:40], round(self.renderer.time, 4),
                                          None if ratio is None else round(float(ratio), 6), round(float(amp), 4)]))

        probe = Mobject()              # no points: never drawn, never checked; it's only here for its updater
        probe.mn_sound = True          # the end card keeps it, so a bed plays on under the credits
        probe.add_updater(sample)
        self.add(probe)

    # -- motion: an animation pauses the updaters of what it animates --

    def frozen_candidates(self, args: Sequence[object]) -> list[tuple[str, Mobject, np.ndarray]]:
        """Animations about to freeze something with updaters, each with a snapshot of it. Manim suspends the
        updaters of an animation's mobject until it ends (Animation.begin/finish), so a moving thing brought in with
        FadeIn stands still for the fade, then snaps to where its clock says it should be (the first Faraday clip:
        the wave at 1.6 s, the phasors at 7.8 s, the electrons at 17 s)."""
        out = []
        for anim in _leaf_animations(args):
            mob = getattr(anim, "mobject", None)
            if mob is None or not getattr(anim, "suspend_mobject_updating", False) or isinstance(mob, ValueTracker):
                continue
            if any(f.updaters for f in mob.get_family()):
                ghost = mob.copy()                  # never animated: its updaters say where the real one should be
                ghost.update(0)
                out.append((type(anim).__name__, ghost, _state(ghost)))
        return out

    def report_frozen(self, frozen: list[tuple[str, Mobject, np.ndarray]]) -> None:
        """Report the frozen ones that were alive: run each one's un-animated copy forward over the play, and if its
        updaters changed it (moved, redrew, re-lit), the real one stood still for the animation and then snapped.
        One that would have sat still anyway froze invisibly: not reported. The fix: fade it through a tracker
        (amanim's `fader`, `pulse(..., gain=)`, or a tracker inside the always_redraw function)."""
        for name, ghost, before in frozen:
            ghost.update(getattr(self, "duration", 0.0))   # dt updaters (a drift) need the play's length
            after = _state(ghost)
            if after.shape != before.shape or np.abs(after - before).max() > 1e-3:
                self._log("MOTION", f"[{self._section}] {name} froze a {type(ghost).__name__} that was moving: it "
                          "stood still for the animation, then snapped. Fade it through a tracker its updater reads "
                          "(fader)")

    def _ink(self) -> float | None:
        """How much of the frame just drawn isn't background: a share of pixels, 0 to 1."""
        if self.renderer.skip_animations:
            return None
        px = getattr(self.renderer.camera, "pixel_array", None)
        if px is None:
            return None
        sub = np.asarray(px[::6, ::6, :3], dtype=np.int16)   # every 6th pixel is plenty to judge emptiness
        bg = np.array(ManimColor(config.background_color).to_int_rgb(), dtype=np.int16)
        return float((np.abs(sub - bg).max(axis=2) > 24).mean())

    def still_problems(self) -> list[str]:
        """What's wrong with the section's last frame as its still, if anything."""
        final, peak, before = self._ink_last, self._ink_peak, self._ink_before_last
        if not self._plays or final is None:
            return []
        problems: list[str] = []
        # Pixels for "empty" (a text-only still is about 1% ink, a blank one 0), structure for "only the caption".
        # A share of the section's fullest frame would be wrong: an edge-on plane is a line, and that's the point.
        shown = [m for m in self.mobjects if m is not self._caption and _visible_anywhere(m)]
        if final < 0.003:
            problems.append("the still is nearly empty")
        elif not shown and self._caption is not None and peak > final:
            problems.append("the still shows only the caption")
        if self._last_kind == "fade-out" and before and final < 0.75 * before:
            problems.append(f"the section ends on a fade-out that clears {1 - final / before:.0%} of the frame")
        return problems

    def check_still(self) -> None:
        for p in self.still_problems():
            self._log("LAYOUT", f"[{self._section}] {p}: clean up at the start of the next section, not the end of "
                      "this one")

    # -- where things are on screen: every check below runs on what the camera draws --

    def screen_points(self, m: Mobject, points: np.ndarray | None = None) -> np.ndarray:
        """`m`'s points (or `points`, taken as m's) as the camera draws them, in frame units with (0, 0) at the
        center. A 3D camera projects them, except pinned mobjects (already screen-space) and labels (moved to their
        projected center, unrotated); a moving camera's frame pans and zooms them."""
        cam: Any = self.renderer.camera
        if hasattr(cam, "reset_rotation_matrix"):   # a 3D camera caches its rotation until it draws a frame
            cam.reset_rotation_matrix()
        pts = cam.transform_points_pre_display(m, m.points if points is None else points)
        frame = getattr(cam, "frame", None)
        if frame is not None:   # MovingCamera: the frame is a rectangle in the scene; scale it to the full frame
            pts = (pts - frame.get_center()) * (config.frame_width / frame.width)
        return pts

    def screen_box(self, m: Mobject) -> Box:
        """The box `m` covers on screen: x0, x1, y0, y1 in frame units."""
        parts = [self.screen_points(f) for f in m.get_family() if f.has_points()]
        if not parts:
            c = m.get_center()
            return c[0], c[0], c[1], c[1]
        pts = np.vstack(parts)
        return float(pts[:, 0].min()), float(pts[:, 0].max()), float(pts[:, 1].min()), float(pts[:, 1].max())

    def _crosses(self, box: Box, shape: Mobject) -> bool:
        """Whether any point of the shape's outline, as drawn, lies inside the text's box (a box overlap alone is too
        coarse: a label inside a loop overlaps the loop's box without touching its wire)."""
        s = np.linspace(0, 1, 9)
        for f in shape.get_family():
            if isinstance(f, VMobject) and f.has_points():
                # Sample along each Bézier (its anchors alone can miss a bend), project the samples, and test the
                # segments between them against the box: points alone step right over a small label on a long line.
                for curve in f.get_curve_functions():
                    pts = self.screen_points(f, np.array([curve(t) for t in s]))
                    if any(_segment_hits(pts[i], pts[i + 1], box) for i in range(len(pts) - 1)):
                        return True
        return False

    def check_layout(self) -> None:
        texts = _texts(self.mobjects)
        boxes = {id(t): self.screen_box(t) for t in texts}
        lk = self.look
        half_w, half_h = config.frame_width / 2 - lk.safe + 0.05, config.frame_height / 2 - lk.safe + 0.05
        for t in texts:
            x0, x1, y0, y1 = boxes[id(t)]
            if x0 < -half_w or x1 > half_w or y0 < -half_h or y1 > half_h:
                self._log("LAYOUT", f"[{self._section}] off the frame: {_name(t)}")
            size = getattr(t, "font_size", None)       # tracks scaling: a 40 scaled by 0.8 is 32
            size = None if size is None else size / self._zoom()   # as drawn: a zoomed-in frame enlarges text
            if size is not None and size < lk.small - 0.5:
                self._log("LAYOUT", f"[{self._section}] text below the SMALL floor ({size:.0f} < {lk.small:g}): "
                          f"{_name(t)}")
        for a, b in combinations(texts, 2):
            if _overlap(boxes[id(a)], boxes[id(b)]) > 0.01 and not _related(a, b):
                self._log("LAYOUT", f"[{self._section}] text overlaps text: {_name(a)} x {_name(b)}")
        # A kept-clear shape counts by whichever of its parts are on screen: a group is often animated in part by part
        # (split_parallelogram's arrows, then its dashed sides), so the group itself is never added to the scene.
        shown = {id(f) for top in self.mobjects for f in top.get_family()}
        for c in self._clear:
            parts = [p for p in c.submobjects if id(p) in shown] if id(c) not in shown else [c]
            if not parts:
                continue
            for t in texts:
                if t in c.get_family():
                    continue
                for p in parts:
                    if _meet(boxes[id(t)], self.screen_box(p)) and self._crosses(boxes[id(t)], p):
                        self._log("LAYOUT", f"[{self._section}] text overlaps a kept-clear shape: {_name(t)}")
                        break


class CheckedScene3D(CheckedScene, ThreeDScene):
    """CheckedScene with a 3D camera. Everything CheckedScene does, plus what a tilted camera breaks:

    - `note()` pins its caption to the frame, so it doesn't lie in the floor in perspective;
    - `pin(m)` does the same for any overlay: an inset diagram, a heading, an equation;
    - `label(text, at)` puts a label at a 3D point that always faces the camera;
    - `axes(names)` is a quiet set of axes with facing labels.

    The camera starts at phi=0, theta=-90 degrees, which is the flat 2D view, so a 2D section needs nothing special.
    Compute views with amanim.threed (`oblique_view`, `edge_on_view`) instead of guessing angles: a guessed angle can
    lie inside a plane and draw it as a line."""

    # MRO: CheckedScene3D -> CheckedScene -> ThreeDScene -> Scene. CheckedScene defines no __init__, so ThreeDScene's
    # runs and sets camera_class=ThreeDCamera; CheckedScene's setup, next_section and tear_down call super(), which
    # reaches ThreeDScene and Scene.

    def pin(self, m: M, *more: Mobject) -> M:
        """Fix overlays to the frame (they ignore the camera) and draw them above everything. They're registered,
        not shown: animate them in (FadeIn) or `add` them. Returns the first, so `g = self.pin(diagram)` reads.
        A pinned DecimalNumber may change its digits: parts it grows later are pinned too (`update_mobjects`)."""
        for x in (m, *more):
            x.set_z_index(self.look.pin_z)
            self._pinned.append(x)
        self.add_fixed_in_frame_mobjects(m, *more)
        self.remove(m, *more)
        return m

    def update_mobjects(self, dt: float) -> None:
        """After the updaters run, register any parts they built: the camera fixes mobjects one by one, so a
        DecimalNumber's new digits would otherwise be drawn in 3D, in perspective, somewhere else."""
        super().update_mobjects(dt)
        cam: Any = self.renderer.camera
        for root in self._pinned:
            cam.fixed_in_frame_mobjects.update(root.get_family())
        for root in self._labels:
            if root not in cam.fixed_orientation_mobjects:
                continue
            center = cam.fixed_orientation_mobjects[root]
            for f in root.get_family():
                cam.fixed_orientation_mobjects.setdefault(f, center)

    def _on_screen(self, m: M) -> M:
        return self.pin(m)

    def _view(self) -> tuple[float, float, float]:
        cam: Any = self.renderer.camera
        return cam.get_phi(), cam.get_theta(), cam.get_zoom()

    def setup(self) -> None:
        self._pinned: list[Mobject] = []
        self._labels: list[Mobject] = []
        super().setup()

    def _begin_section(self) -> None:
        super()._begin_section()
        self._view0 = self._view()
        self._camera_moved = False

    def move_camera(self, *args: Any, **kwargs: Any) -> None:
        before = self._view()
        super().move_camera(*args, **kwargs)
        if not np.allclose(before, self._view(), atol=1e-3):
            self._camera_moved = True
            self._last_kind = "camera"

    def still_problems(self) -> list[str]:
        problems = super().still_problems()
        cam: Any = self.renderer.camera
        if any(t.updaters for t in (cam.phi_tracker, cam.theta_tracker)):
            problems.append("the camera is still turning when the section ends (stop the ambient rotation first)")
        elif self._last_kind == "camera" and self._camera_moved and np.allclose(self._view(), self._view0, atol=1e-3):
            problems.append("the section ends on a camera move back to where it began, so the still misses the view "
                            "it was about")
        return problems

    def _new_label(self, text: str | Mobject, at: Sequence[float] | np.ndarray, color: ManimColor, size: float,
                   plate: bool) -> Mobject:
        return self.label(text, at, color=color, size=size, plate=plate)

    def _screen_basis(self) -> tuple[np.ndarray, np.ndarray]:
        # The camera's rotation takes world to screen: its first two rows are the world directions of screen
        # right and up. A facing label is drawn at its projected center, so a world offset along them moves it on
        # screen by about offset * zoom (perspective changes that a little; place() checks the drawn box anyway).
        cam: Any = self.renderer.camera
        cam.reset_rotation_matrix()
        rot = cam.get_rotation_matrix()
        return rot[0] / cam.get_zoom(), rot[1] / cam.get_zoom()

    def _screen_direction(self, v: np.ndarray) -> np.ndarray:
        cam: Any = self.renderer.camera
        cam.reset_rotation_matrix()
        return (cam.get_rotation_matrix() @ v)[:2]

    def label(self, text: str | Mobject, at: Sequence[float] | np.ndarray, color: ManimColor | None = None,
              size: float | None = None, plate: bool = False) -> Mobject:
        """A label at the 3D point `at` that always faces the camera (it moves with the point, never tilts).
        `plate=True` backs it, for a label over a plane's grid. Registered, not shown, like `pin`."""
        lab: Mobject = (self.tex(text, size=self.look.small if size is None else size, color=color or self.look.ink)
                        if isinstance(text, str) else text)
        if plate:
            lab = self.backed(lab)
        lab.move_to(np.asarray(at, dtype=float)).set_z_index(self.look.label_z)
        self.add_fixed_orientation_mobjects(lab)
        self.remove(lab)
        self._labels.append(lab)
        return lab

    def axes(self, names: Sequence[str] = ("x", "y", "z"), extent: float = 3.0,
             color: ManimColor | None = None) -> tuple[VGroup, VGroup]:
        """Axes through the origin (one unit is one frame unit) and a facing label past each positive end. The
        labels come back separately: fade out the ones a view stacks on top of each other (edge-on views do that).

        They're amanim's `axes_3d`, three plain arrows: ManimCE's ThreeDAxes costs about nine times as much to
        draw while the camera moves. Build a ThreeDAxes yourself when you need its c2p (a plotted surface)."""
        from .threed import axes_3d

        color = color or self.look.muted
        ax = axes_3d(extent, color=color)
        labels = VGroup(*(self.label(n, (extent + 0.4) * d, color=color) for n, d in zip(names, (RIGHT, UP, OUT),
                                                                                         strict=True)))
        return ax, labels


def _follower(frame: Mobject) -> Callable[[Mobject], None]:
    """An updater that keeps a mobject fixed to a moving camera's frame. A closure, not a method: Manim deep-copies a
    mobject's updaters when it copies the mobject (FadeOut does), and a method would drag the scene along."""

    def follow(x: Mobject) -> None:
        s = frame.width / config.frame_width
        x.scale(s / x.mn_scale)  # pyright: ignore[reportAttributeAccessIssue]
        x.mn_scale = s  # pyright: ignore[reportAttributeAccessIssue]
        x.move_to(frame.get_center() + s * x.mn_offset)  # pyright: ignore[reportAttributeAccessIssue]

    return follow


class CheckedZoomScene(CheckedScene, MovingCameraScene):
    """CheckedScene with a camera that pans and zooms (`self.camera.frame.animate.scale(0.4).move_to(detail)`).

    A moving camera zooms everything in the scene, the caption included, so `note()` and `pin(m)` keep their
    mobjects fixed to the frame: an updater rescales and moves each one with `camera.frame` every frame. Place a
    pinned mobject where it belongs on the full frame, before the zoom; the layout check measures it there."""

    def pin(self, m: M, *more: Mobject) -> M:
        """Fix overlays to the frame: they stay the same size and place on screen however the camera zooms. They're
        returned unshown, like CheckedScene3D's: animate them in."""
        frame = self.camera.frame
        follow = _follower(frame)
        for x in (m, *more):
            s = frame.width / config.frame_width
            # Where it sits and how big it is on the full, unzoomed frame; the updater keeps it there on screen.
            x.mn_offset = (x.get_center() - frame.get_center()) / s  # pyright: ignore[reportAttributeAccessIssue]
            x.mn_scale = s  # pyright: ignore[reportAttributeAccessIssue]
            x.set_z_index(self.look.pin_z)
            x.add_updater(follow)
        return m

    def _zoom(self) -> float:
        return self.camera.frame.width / config.frame_width

    def _on_screen(self, m: M) -> M:
        # The caption is built for the full frame; scale it to the frame as it is now, then keep it there.
        frame = self.camera.frame
        s = frame.width / config.frame_width
        m.scale(s, about_point=ORIGIN).shift(frame.get_center())
        return self.pin(m)


def cards_from_env(var: str = "AMANIM_CARDS") -> bool:
    """Whether an environment variable asks for title and end cards ("1")."""
    return os.environ.get(var) == "1"
