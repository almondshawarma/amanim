"""brands.py — what a brand is, whether it reads, and which one a scene uses.

amanim never carries a brand's values (technique is public, tokens are private). It carries the *shape* of one and
the arithmetic that says whether it works:

- :class:`Brand` — the roles every scene uses (``bg ink muted accent flow warm struct``), the teaching semantics
  (``good bad second``: outward/answer, inward/trap, the other actor), the quiet surfaces (``caption panel rule``),
  two sequential ramps for magnitude (``sun``) and fields (``flow_ramp``), five plot ``series``, fonts and a LaTeX
  preamble, opacity tiers, motion timings, and whether the canvas is dark or light.
- :func:`load_brand` / :func:`use_brand` — a brand is a Python module beside the scene (``brand.py``,
  ``brand_dark.py``...) with a ``PALETTE`` dict of roles and, optionally, ``RAMPS``, ``SERIES``, ``FONTS``,
  ``TEX_PREAMBLE``, ``MODE``, ``OPACITY``, ``MOTION``, ``POST_LOOK``, ``OFFICIAL``. Switching brands is one name:
  ``use_brand("light")``, or ``AMANIM_BRAND=light`` in the environment.
- :func:`check_brand` — text roles ≥ 4.5:1 on the background, line roles ≥ 3:1, the series ≥ 20 apart (CIEDE2000)
  and ≥ 10 apart for protan and deutan viewers, ramps that climb steadily in lightness, and a third party's
  ``OFFICIAL`` colours present unmodified.
"""

from __future__ import annotations

import importlib
import itertools
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, fields
from types import ModuleType
from typing import Any

from .palette import contrast_ratio, cvd_delta_e, delta_e, lab

ROLES = ("bg", "ink", "muted", "accent", "flow", "warm", "struct")
TEXT_ROLES = ("ink", "muted", "caption")
LINE_ROLES = ("accent", "flow", "warm", "good", "bad", "second")
SEMANTIC = ("accent", "flow", "good", "bad", "second")   # the ones a viewer must tell apart in one frame


def _mix(a: str, b: str, t: float) -> str:
    """Linear sRGB-space mix of two hex colours (t = 0 gives a), as hex."""
    ha, hb = a.lstrip("#"), b.lstrip("#")
    ca = [int(ha[i:i + 2], 16) for i in (0, 2, 4)]
    cb = [int(hb[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(ca, cb, strict=True))


@dataclass(frozen=True)
class Brand:
    """A brand's tokens, by role. Colours are hex strings; :meth:`color` gives a ManimColor."""

    name: str
    bg: str
    ink: str
    muted: str
    accent: str
    flow: str
    warm: str
    struct: str
    mode: str = "dark"                      # "dark" or "light": decides ramp direction and whether glow can add light
    caption: str | None = None              # defaults to muted
    panel: str | None = None                # a raised band
    rule: str | None = None                 # hairlines
    glow: str | None = None                 # the white-hot core of the one thing that glows
    good: str = "#5cc08a"                   # outward, positive, the answer
    bad: str = "#f07b72"                    # inward, negative, the trap
    second: str = "#c792ea"                 # a second actor: the other charge, the other vector
    sun: tuple[str, ...] = ()               # magnitude ramp, dark to light
    flow_ramp: tuple[str, ...] = ()         # field ramp, dark to light
    series: tuple[str, ...] = ()            # plot lines, in order
    fonts: Mapping[str, str] = field(default_factory=dict)
    tex_preamble: str | None = None         # LaTeX packages that set words and math in the brand's face
    opacity: Mapping[str, float] = field(default_factory=lambda: {"solid": 1.0, "default": 0.75, "dim": 0.4,
                                                                  "whisper": 0.08})
    motion: Mapping[str, float] = field(default_factory=lambda: {"explainer": 2.0, "transform": 1.0, "reveal": 0.6})
    post_look: str | None = None            # amanim.post look; None picks by mode (ethereal on dark, none on light)
    official: tuple[str, ...] = ()          # a third party's published colours, which must appear unmodified
    notes: Mapping[str, str] = field(default_factory=dict)   # role -> where a colour came from (official, derived...)

    # -- colours --

    def color(self, role: str):
        """A role's colour as a ManimColor: ``brand.color("accent")``."""
        from manim import ManimColor

        return ManimColor(self.hex(role))

    def hex(self, role: str) -> str:
        if role == "caption":
            return self.caption or self.muted
        v = getattr(self, role)
        if not isinstance(v, str):
            raise KeyError(f"{role} is not a single colour")
        return v

    def roles(self) -> dict[str, str]:
        """Every single-colour role that's set, by name."""
        out = {r: self.hex(r) for r in (*ROLES, "caption", "good", "bad", "second")}
        out.update({r: getattr(self, r) for r in ("panel", "rule", "glow") if getattr(self, r)})
        return out

    def _ramp(self, which: str) -> tuple[str, ...]:
        ramp = self.sun if which == "sun" else self.flow_ramp
        if ramp:
            return ramp
        # Always dark to light, whatever the canvas (magnitude() turns it round on a light one): black toward the
        # role's colour, then the colour toward white. Built from the background instead, a light canvas made it
        # white -> colour -> white, and 0 and 1 came out the same pale tint.
        end = self.accent if which == "sun" else self.flow
        return (tuple(_mix("#000000", end, t) for t in (0.3, 0.55, 0.8, 1.0))
                + tuple(_mix(end, "#FFFFFF", t) for t in (0.4, 0.75)))

    def magnitude(self, t: float, ramp: str = "sun"):
        """A ManimColor for a magnitude ``t`` in [0, 1]: near the background at 0, strongest at 1. On a dark canvas
        that climbs the ramp toward white; on a light one it climbs toward the dark end, so 0 always recedes."""
        from manim import ManimColor, interpolate_color

        r = list(self._ramp(ramp))
        if self.mode == "light":
            r = r[::-1]
        t = min(1.0, max(0.0, float(t))) * (len(r) - 1)
        i = min(int(t), len(r) - 2)
        return interpolate_color(ManimColor(r[i]), ManimColor(r[i + 1]), t - i)

    def diverging(self, t: float):
        """A ManimColor for a signed value ``t`` in [-1, 1]: flow for negative, sun for positive, receding at 0."""
        return self.magnitude(abs(t), "sun" if t >= 0 else "flow")

    # -- type and the scene --

    def tex_template(self):
        """A manim TexTemplate that sets words and math in the brand's face, or None for Manim's default."""
        if not self.tex_preamble:
            return None
        from manim import TexTemplate

        return TexTemplate(preamble=self.tex_preamble)

    def look(self, **kw: Any):
        """The :class:`amanim.scene.Look` for a CheckedScene: ``look = brand.look(log_prefix="VID")``."""
        from .scene import Look

        base: dict[str, Any] = dict(ground=self.color("bg"), ink=self.color("ink"), muted=self.color("muted"),
                                    accent=self.color("accent"), tex_template=self.tex_template())
        base.update(kw)
        return Look(**base)

    def apply(self) -> Brand:
        """Make this the brand of every scene rendered from here: Manim's background colour and TeX template."""
        from manim import config

        config.background_color = self.bg
        t = self.tex_template()
        if t is not None:
            config.tex_template = t
        return self

    @property
    def look_name(self) -> str:
        """The amanim.post look this brand wants: glow adds light, which a light canvas can't take."""
        return self.post_look or ("ethereal" if self.mode == "dark" else "none")


NEUTRAL = Brand(name="neutral", bg="#0f141b", ink="#e3e8ef", muted="#97a3b4", accent="#8aa4f2", flow="#e2a743",
                warm="#c6884c", struct="#444a54")


def from_module(mod: ModuleType, name: str | None = None) -> Brand:
    """Read a brand module: PALETTE (roles; ``ground`` is accepted for ``struct``, as the generated brand.py names
    it) plus any of RAMPS, SERIES, FONTS, TEX_PREAMBLE, MODE, OPACITY, MOTION, POST_LOOK, OFFICIAL, NOTES."""
    pal = dict(getattr(mod, "PALETTE"))
    pal.update(getattr(mod, "ROLES_EXTRA", None) or {})   # roles a generated brand.py keeps out of PALETTE
    if "struct" not in pal and "ground" in pal:
        pal["struct"] = pal.pop("ground")
    known = {f.name for f in fields(Brand)}
    kw: dict[str, Any] = {k: v for k, v in pal.items() if k in known}
    ramps = getattr(mod, "RAMPS", {}) or {}
    if ramps.get("sun"):
        kw["sun"] = tuple(ramps["sun"])
    if ramps.get("flow"):
        kw["flow_ramp"] = tuple(ramps["flow"])
    for attr, key in (("SERIES", "series"), ("OFFICIAL", "official")):
        if getattr(mod, attr, None):
            kw[key] = tuple(getattr(mod, attr))
    for attr, key in (("FONTS", "fonts"), ("OPACITY", "opacity"), ("MOTION", "motion"), ("NOTES", "notes"),
                      ("TEX_PREAMBLE", "tex_preamble"), ("MODE", "mode"), ("POST_LOOK", "post_look")):
        if getattr(mod, attr, None) is not None:
            kw[key] = getattr(mod, attr)
    return Brand(name=name or getattr(mod, "NAME", mod.__name__), **kw)


def load_brand(source: str | ModuleType | Brand | None = None, fallback: Brand | None = NEUTRAL) -> Brand:
    """The brand named by ``source``: a module name (``"brand"``, ``"brand_dark"``, or the short ``"dark"``,
    which tries ``brand_dark`` first), a module, or a Brand. With no source, ``AMANIM_BRAND`` from the
    environment, else ``"brand"``.

    A brand asked for by name (``source`` or ``AMANIM_BRAND``) must exist: a typo raises instead of quietly rendering
    the neutral look (a cold test of the skill caught that). Only the unnamed default, ``brand.py``, falls back to
    ``fallback`` when it's missing (a fresh clone without tokens); pass ``fallback=None`` to require it too.
    ``"neutral"`` is amanim's own look and needs no file."""
    if isinstance(source, Brand):
        return source
    if isinstance(source, ModuleType):
        return from_module(source)
    asked = source or os.environ.get("AMANIM_BRAND")
    name = asked or "brand"
    tried = [f"brand_{name}", name] if not name.startswith("brand") else [name]
    for mod_name in tried:
        try:
            return from_module(importlib.import_module(mod_name), name=name)
        except ModuleNotFoundError as e:
            if e.name != mod_name:
                raise
    if name == "neutral":                                  # amanim's own look, asked for by name
        return NEUTRAL
    if fallback is None or asked:
        raise ModuleNotFoundError(f"no brand module {' or '.join(tried)} on the path (asked for {name!r})")
    return fallback


def use_brand(source: str | ModuleType | Brand | None = None, fallback: Brand | None = NEUTRAL) -> Brand:
    """:func:`load_brand`, then :meth:`Brand.apply`: the one line at the top of a scene file."""
    return load_brand(source, fallback).apply()


# ---------- the check ----------

@dataclass(frozen=True)
class Finding:
    level: str        # "fail" or "warn"
    what: str
    value: float | None = None

    def __str__(self) -> str:
        return f"{self.level.upper()}: {self.what}" + ("" if self.value is None else f" ({self.value:.2f})")


def check_brand(b: Brand, text_min: float = 4.5, line_min: float = 3.0, series_min: float = 20.0,
                cvd_min: float = 10.0) -> list[Finding]:
    """Whether a brand reads. Fails: a text role under ``text_min`` contrast on the background, a line role under
    ``line_min``, two series closer than ``series_min`` (CIEDE2000) or closer than ``cvd_min`` for a protan or deutan
    viewer, a ramp whose lightness doesn't climb, an OFFICIAL colour missing. Warnings: ``struct`` too dark to be a
    line (it's a fill then: fine, but know it), and semantic roles a viewer could mistake for each other."""
    out: list[Finding] = []
    bg = b.bg
    for r in TEXT_ROLES:
        c = contrast_ratio(b.hex(r), bg)
        if c < text_min:
            out.append(Finding("fail", f"text role {r} {b.hex(r)} is under {text_min}:1 on {bg}", c))
    for r in LINE_ROLES:
        c = contrast_ratio(b.hex(r), bg)
        if c < line_min:
            out.append(Finding("fail", f"line role {r} {b.hex(r)} is under {line_min}:1 on {bg}", c))
    c = contrast_ratio(b.struct, bg)
    if c < line_min:
        out.append(Finding("warn", f"struct {b.struct} is a fill, not a line, on {bg}", c))
    for i, s in enumerate(b.series):
        c = contrast_ratio(s, bg)
        if c < line_min:
            out.append(Finding("fail", f"series {i + 1} {s} is under {line_min}:1 on {bg}", c))
    for (i, a), (j, s) in itertools.combinations(enumerate(b.series), 2):
        d = delta_e(a, s)
        if d < series_min:
            out.append(Finding("fail", f"series {i + 1} and {j + 1} look alike", d))
        for kind in ("protan", "deutan"):
            d = cvd_delta_e(a, s, kind)
            if d < cvd_min:
                out.append(Finding("fail", f"series {i + 1} and {j + 1} look alike to a {kind} viewer", d))
    for a, s in itertools.combinations(SEMANTIC, 2):
        d = delta_e(b.hex(a), b.hex(s))
        if d < series_min:
            out.append(Finding("warn", f"{a} and {s} look alike", d))
    for which, ramp in (("sun", b.sun), ("flow", b.flow_ramp)):
        ls = [lab(c)[0] for c in ramp]
        if any(y <= x for x, y in zip(ls, ls[1:])):
            out.append(Finding("fail", f"the {which} ramp's lightness doesn't climb steadily: "
                               + ", ".join(f"{x:.0f}" for x in ls)))
    have = {c.upper() for c in (*b.roles().values(), *b.sun, *b.flow_ramp, *b.series)}
    for c in b.official:
        if c.upper() not in have:
            out.append(Finding("fail", f"official colour {c} isn't used unmodified anywhere"))
    return out


def report(b: Brand) -> str:
    """A plain-text card for a brand: each role's contrast on the background, then the check's findings."""
    lines = [f"{b.name} ({b.mode}) on {b.bg}"]
    for r, c in b.roles().items():
        if r != "bg":
            lines.append(f"  {r:8s} {c}  {contrast_ratio(c, b.bg):5.2f}:1")
    for i, s in enumerate(b.series):
        lines.append(f"  series{i + 1}  {s}  {contrast_ratio(s, b.bg):5.2f}:1")
    found = check_brand(b)
    lines += [f"  {f}" for f in found] or ["  passes"]
    return "\n".join(lines)


def swatches(brands: Sequence[Brand]) -> dict[str, dict[str, str]]:
    """Every brand's roles side by side, for a gallery scene or a quick print."""
    return {b.name: b.roles() for b in brands}
