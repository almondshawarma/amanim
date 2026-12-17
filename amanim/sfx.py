"""sfx.py — a small sound palette for a render's cues, computed like the tone stems: a soft tick for a ``reveal``, a
low swell for a ``section``, and a hit sized by its ``strength`` for ``hit``, ``absorb`` and ``emit``.

Every sound is synthesized here from the same partials as ``amanim.cues``' tones (a warm fundamental, a quiet
octave below, the octave and twelfth above), so the cues and the tones sound like one instrument. No stock effects
and no randomness: the same cues give the same bytes on every render, so a re-render never changes a sound the
editor already balanced.

**One stem per kind, not one file per cue.** The kit writes ``<slug>-sfx-reveal.wav``, ``-sfx-section.wav`` and
``-sfx-hit.wav``, each as long as the video with every cue of that kind at its own time. Why:

- It drops in exactly like the tone stems (at the timeline's start, and the FCPXML does it for you), instead of
  thirty clips each dragged to its marker.
- Each kind gets its own Fairlight track, so "the hits are too loud" is one fader, not thirty clip gains.
- If an edit moves a section, razor the stem with the picture, the same as the tone stems. To move one sound by
  itself, cut it out of its stem.

**Levels.** Sound effects sit at −20 to −15 dBFS under a voice peaking at −12 to −6, loud enough to
mark a moment and never to cover a word. Nothing in a stem passes CEILING_DBFS: a soft-knee limiter rounds off any pile-up of overlapping cues
instead of clipping it. A single cue never reaches the knee, so the limiter only acts when cues stack.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from amanim.cues import PARTIALS, SAMPLE_RATE, _tail

CEILING_DBFS = -15.0               # the loudest a cue stem can get
KNEE = 0.8                         # the limiter is the identity below 80% of the ceiling, so it leaves single cues alone
STEM_OF = {"reveal": "reveal", "section": "section", "hit": "hit", "absorb": "hit", "emit": "hit"}
BASE_HZ = 293.66                   # D4, the tone stems' default, so cues and tones share a key unless a scene says else

TICK_DBFS = -26.0                  # a reveal is frequent and small: felt more than heard
SWELL_DBFS = -21.0                 # a section break is a breath, under a voice
HIT_DBFS = (-32.0, -16.0)          # strength 0 to 1, linear in dB: loudness the ear hears as even steps


def dbfs(db: float) -> float:
    """Decibels relative to full scale, as a linear amplitude: −6 dBFS is about 0.5."""
    return 10 ** (db / 20)


def _house(freq: float, t: np.ndarray, sr: int) -> np.ndarray:
    """The house timbre at `freq`: the tone stems' partials, skipping any at or above Nyquist (they would alias)."""
    out = np.zeros_like(t)
    for mult, weight in PARTIALS:
        if freq * mult < sr / 2:
            out += weight * np.sin(2 * np.pi * freq * mult * t)
    return out


def _at_peak(x: np.ndarray, db: float) -> np.ndarray:
    """Scale `x` so its peak is exactly `db` dBFS: every voice is mixed by its peak, so the levels above mean what
    they say."""
    return x * (dbfs(db) / max(float(np.max(np.abs(x))), 1e-12))


def tick(base_hz: float = BASE_HZ, sr: int = SAMPLE_RATE) -> np.ndarray:
    """A soft tick, 120 ms: two octaves above base with a quiet fifth above that, a 1.5 ms rise (soft, not a click:
    an instant start has energy at every frequency) and a 22 ms decay."""
    t = np.arange(int(0.12 * sr)) / sr
    env = (1 - np.exp(-t / 0.0015)) * np.exp(-t / 0.022)
    x = np.sin(2 * np.pi * 4 * base_hz * t) + 0.35 * np.sin(2 * np.pi * 6 * base_hz * t)
    return _at_peak(x * env, TICK_DBFS)


def swell(base_hz: float = BASE_HZ, sr: int = SAMPLE_RATE) -> np.ndarray:
    """A low swell, 1.6 s: the house timbre an octave below base, rising over 0.35 s on a raised cosine (no corner
    at the top, so no bump) and dying away exponentially. It starts on the section's first frame, so it arrives
    with the new picture rather than announcing it."""
    t = np.arange(int(1.6 * sr)) / sr
    rise = 0.35
    env = np.where(t < rise, 0.5 * (1 - np.cos(np.pi * t / rise)), np.exp(-(t - rise) / 0.45))
    return _at_peak(_house(base_hz / 2, t, sr) * env, SWELL_DBFS)


def hit(strength: float = 1.0, base_hz: float = BASE_HZ, sr: int = SAMPLE_RATE) -> np.ndarray:
    """A hit sized by `strength` (0 to 1; the cue's energy fraction): the house timbre at base with a body an octave
    down that grows with strength, a 2 ms attack, and a decay from 80 ms (a tap) to 400 ms (a blow). Louder, longer
    and lower all at once, because a bigger impact is all three."""
    s = min(max(float(strength), 0.0), 1.0)
    tau = 0.08 + 0.32 * s
    t = np.arange(int((0.02 + 5 * tau) * sr)) / sr
    env = (1 - np.exp(-t / 0.002)) * np.exp(-t / tau)
    x = _house(base_hz, t, sr) + 0.6 * s * np.sin(2 * np.pi * base_hz / 2 * t)
    return _at_peak(x * env, HIT_DBFS[0] + (HIT_DBFS[1] - HIT_DBFS[0]) * s)


def limit(x: np.ndarray, ceiling_db: float = CEILING_DBFS) -> np.ndarray:
    """A soft-knee limiter with no memory: the identity up to KNEE × ceiling, then a tanh curve that meets it with
    the same slope (no kink, so no harshness) and never reaches the ceiling. Deterministic sample by sample, so it
    can't pump or smear the way a gain-riding limiter does."""
    c = dbfs(ceiling_db)
    k = KNEE * c
    a = np.abs(x)
    over = a > k
    y = a.copy()
    y[over] = k + (c - k) * np.tanh((a[over] - k) / (c - k))
    return np.sign(x) * y


def cue_stems(cues: list[dict[str, Any]], duration: float, base_hz: float = BASE_HZ,
              sr: int = SAMPLE_RATE) -> dict[str, np.ndarray]:
    """One mono stem per palette kind that has cues, each `duration` long with every cue's sound starting on the
    cue's sample. Kinds with no sound (say, caption, edit, move...) are skipped; so is a cue past the end."""
    n = max(1, math.ceil(duration * sr))
    made = {"reveal": tick(base_hz, sr), "section": swell(base_hz, sr)}      # the same every time: make them once
    stems: dict[str, np.ndarray] = {}
    for cue in sorted(cues, key=lambda c: c["t"]):
        stem = STEM_OF.get(str(cue.get("kind")))
        i0 = round(float(cue["t"]) * sr)
        if stem is None or not 0 <= i0 < n:
            continue
        sound = made.get(stem)
        if sound is None:
            sound = hit(float(cue.get("strength", 1.0)), base_hz, sr)
        out = stems.setdefault(stem, np.zeros(n))
        m = min(len(sound), n - i0)
        out[i0:i0 + m] += sound[:m]
    return {k: _tail(limit(v), sr) for k, v in stems.items()}
