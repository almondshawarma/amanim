"""cues.py — a render's sound kit and edit kit for DaVinci Resolve, from the lines a CheckedScene prints.

Moved here from mnemosyne's ``scripts/cues.py`` (2026-12-12) so every project's renders get the same kit. A scene's
``self.cue()``, ``self.tone()``, ``next_section()`` and ``note()`` print ``<PREFIX>-CUE`` / ``<PREFIX>-TONE`` lines;
:func:`read_log` gathers them from a render's output, and :func:`write_kit` writes, beside the video:

- ``<slug>-markers.edl``: one marker per cue. In Resolve, Timeline > Import > Timeline Markers from EDL, onto the
  timeline holding the render at its start (01:00:00:00 by default, Resolve's own). Colours say what kind of moment
  it is (KIND_COLORS), and names carry the strength, so a sound can be sized to its hit.
- ``<slug>-tone-<name>.wav``: one mono stem per ``self.tone(...)`` track, 48 kHz 24-bit, as long as the video, so it
  lines up dropped at the timeline's start. The pitch is the scene's computed ratio times its base, glided frame to
  frame with a continuous phase (no clicks), and the loudness follows what's on screen.
- ``<slug>-script.md``: the voiceover script, one block per ``say`` cue (``self.cue(text, kind="say")``) under its
  section, with the timecode it should start at and the seconds it has before the next one, so a take can be read to
  the picture.
- ``<slug>-read.md``: the same lines to read aloud from, in one take: no times, symbols written as they're said, a
  line break at every breath. Then ``python -m amanim.retime`` makes the scene follow the recording.
- ``<slug>-captions.srt``: a draft caption file from the same ``say`` cues. University video must be captioned;
  after recording, replace it with captions from the real voice (Resolve's subtitle track, or Panopto's), and keep
  this one as the spelling reference for the physics words.
- ``<slug>-chapters.txt``: one line per section, ``M:SS name``, for a YouTube description or Panopto's contents.
- ``<slug>-sfx-<kind>.wav``: the cue stems (``amanim.sfx``): a soft tick on every ``reveal``, a low swell on every
  ``section``, a hit sized by its strength on every ``hit``/``absorb``/``emit``, one timeline-long stem per kind.
- ``<slug>-fx.wav``, ``<slug>-music.wav``: what the scene asked for with ``self.sound``, ``self.rain`` and
  ``self.music``, stereo (``amanim.sound``; needs ``pip install amanim[sound]``).
- ``<slug>-timeline.fcpxml`` (with ``--fcpxml``): the whole edit's starting point in one import (``amanim.fcpxml``):
  the section clips end to end from 01:00:00:00, every stem above on its own audio track, every cue a marker.

A track made with ``voice="buzz"`` is an ambient bed instead (``synth_buzz``): a low, harmonic-rich hum with a
beating twin and a breath of high air, about −15 dBFS, swelling with the scene's level.

A tone's timbre is a starting point for the sound: a warm fundamental with a quiet octave below, the octave and the
twelfth above (the fifth's partial, which reads as regal), a second voice a few cents sharp for shimmer, and a slight
tremolo for the buzz of held energy. It sits at −6 dBFS peak so there's headroom for reverb in Fairlight.

Command line, after a render whose output was saved (``manim ... 2>&1 | tee render.log``)::

    python -m amanim.cues render.log --video media/videos/scene/1080p60/Scene.mp4 --out exports/ --slug dq --fcpxml

or let ``python -m amanim.render`` render every theme and write the kit in one go.

numpy and the standard library only (ffprobe, if present, reads the video's length and frame rate).
"""

from __future__ import annotations

import json
import math
import re
import wave
from pathlib import Path
from typing import Any

import numpy as np

SAMPLE_RATE = 48000
KIND_COLORS = {                      # Resolve's marker colours, by the kind of moment
    "hit": "ResolveColorRed", "absorb": "ResolveColorRed", "emit": "ResolveColorYellow",
    "move": "ResolveColorGreen", "reveal": "ResolveColorCyan", "section": "ResolveColorBlue",
    "caption": "ResolveColorCream", "title": "ResolveColorPurple", "credits": "ResolveColorPurple",
    "say": "ResolveColorPink", "edit": "ResolveColorFuchsia",
}
PARTIALS = ((0.5, 0.35), (1.0, 1.0), (2.0, 0.42), (3.0, 0.22), (4.0, 0.08))   # (multiple, weight)
DETUNE_CENTS, VOICE2 = 4.0, 0.25     # the shimmer voice: it beats with the first about 0.7 times a second at D4
TREMOLO_HZ, TREMOLO_DEPTH = 5.5, 0.06
PEAK = 0.5                           # −6 dBFS
SMOOTH_S = 0.02                      # loudness smoothing, so a step in loudness can't click


def timecode(seconds: float, fps: int, start_hours: int = 1) -> str:
    """HH:MM:SS:FF, non-drop, from `start_hours` (Resolve's timelines start at 01:00:00:00)."""
    frames = round(seconds * fps) + start_hours * 3600 * fps
    f = frames % fps
    s = frames // fps
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}:{f:02d}"


GREEK = ("alpha", "beta", "gamma", "delta", "Delta", "epsilon", "theta", "lambda", "mu", "nu", "pi", "rho", "sigma",
         "tau", "phi", "varphi", "chi", "psi", "omega", "Omega", "hbar")


def plain(text: str) -> str:
    """A caption's TeX as plain ASCII for a marker: "$180^\\circ$, $\\Delta\\lambda$" -> "180 deg, Delta lambda".
    Greek letters keep their names, other commands go, and anything left that isn't ASCII is dropped (EDLs are
    ASCII), with '|' and line breaks too: EDL fields are split on '|'."""
    s = re.sub(r"\^\s*\{?\s*\\circ\s*\}?|°", " deg", text)
    s = re.sub(r"\\(" + "|".join(GREEK) + r")(?![A-Za-z])", lambda m: " " + m.group(1).replace("var", "") + " ", s)
    s = re.sub(r"\\[A-Za-z]+|[$\\{}^_]", "", s)
    s = s.encode("ascii", "ignore").decode()
    s = re.sub(r"[|\s]+", " ", s)
    return re.sub(r"\s+([,.;:)])", r"\1", re.sub(r"\(\s+", "(", s)).strip()


def marker_name(cue: dict[str, Any]) -> str:
    """What the marker says: the label (plain ASCII), and the strength when it's a hit worth sizing."""
    label = plain(str(cue.get("label", "")))
    kind = str(cue.get("kind", "hit"))
    if kind in ("hit", "absorb", "emit"):
        label = f"{kind} {float(cue.get('strength', 1.0)):.2f}" + (f" {label}" if label and label != kind else "")
    return label[:80] or kind


def marker_edl(title: str, cues: list[dict[str, Any]], fps: int = 60, start_hours: int = 1) -> str:
    """A CMX3600 EDL whose events are one-frame markers, the form Resolve exports and imports timeline markers in."""
    clean = plain(title)[:60]
    lines = [f"TITLE: {clean}", "FCM: NON-DROP FRAME", ""]
    for i, cue in enumerate(sorted(cues, key=lambda c: c["t"]), start=1):
        a = timecode(cue["t"], fps, start_hours)
        b = timecode(cue["t"] + 1 / fps, fps, start_hours)
        color = KIND_COLORS.get(str(cue.get("kind")), "ResolveColorBlue")
        lines.append(f"{i:03d}  001      V     C        {a} {b} {a} {b}  ")
        lines.append(f" |C:{color} |M:{marker_name(cue)} |D:1")
        lines.append("")
    return "\r\n".join(lines)


def _curves(samples: list[list[Any]], n: int, sr: int) -> tuple[np.ndarray, np.ndarray]:
    """The ratio and loudness at every audio sample, from per-frame samples [t, ratio or None, amp]. Repeated times
    keep the last (a play's first frame samples twice). In silence the pitch holds its last value, so a fade-out
    doesn't glide to nowhere; before the first pitch it takes the first."""
    by_t: dict[float, tuple[float | None, float]] = {}
    for t, ratio, amp in samples:
        by_t[float(t)] = (ratio, float(amp) if ratio is not None else 0.0)
    times = sorted(by_t)
    if not times:
        return np.ones(n), np.zeros(n)
    ratios: list[float] = []
    known: float = next((r for r, _ in (by_t[t] for t in times) if r is not None), 1.0)
    for t in times:
        r = by_t[t][0]
        if r is not None:
            known = float(r)
        ratios.append(known)
    amps = [by_t[t][1] for t in times]
    grid = np.arange(n) / sr
    return np.interp(grid, times, ratios), np.interp(grid, times, amps, left=0.0, right=0.0)


def _smooth(x: np.ndarray, k: int) -> np.ndarray:
    """A centred moving average over k samples, from a running sum: O(n) where np.convolve is O(n·k), which made a
    quarter-second window over a 40 s stem take minutes. The ends average over what's there."""
    if k <= 1:
        return x
    c = np.concatenate([[0.0], np.cumsum(x)])
    i = np.arange(len(x))
    lo, hi = np.clip(i - k // 2, 0, len(x)), np.clip(i - k // 2 + k, 0, len(x))
    return (c[hi] - c[lo]) / np.maximum(hi - lo, 1)


def synth_tone(samples: list[list[Any]], base_hz: float, duration: float, sr: int = SAMPLE_RATE) -> np.ndarray:
    """A mono float stem `duration` long: base_hz × the scene's ratio, phase-continuous, in the house timbre."""
    n = max(1, math.ceil(duration * sr))
    ratio, amp = _curves(samples, n, sr)
    k = max(1, int(SMOOTH_S * sr))
    amp = _smooth(amp, k)
    phase = 2 * np.pi * np.cumsum(base_hz * ratio) / sr
    sharp = 2 ** (DETUNE_CENTS / 1200)
    out = np.zeros(n)
    nyquist = sr / 2
    for mult, weight in PARTIALS:
        if base_hz * mult * float(ratio.max()) * sharp >= nyquist:
            continue
        out += weight * (np.sin(mult * phase) + VOICE2 * np.sin(mult * sharp * phase + 0.7))
    grid = np.arange(n) / sr
    out *= amp * (1 - TREMOLO_DEPTH * 0.5 * (1 - np.cos(2 * np.pi * TREMOLO_HZ * grid)))
    # One fixed scale, not each stem's own peak: loudness 1 is the same level in every stem and every render, so the
    # stems keep the scene's balance (the sweep's faint incoming ray stays half as loud as the scattered one).
    return _tail(out * (PEAK / (sum(w for _, w in PARTIALS) * (1 + VOICE2))), sr)


BUZZ_PEAK = 0.45                     # the bound; at full level it really peaks near −15 dBFS: a bed, never in front
BUZZ_HARMONICS, BUZZ_TOP_HZ = 16, 2500.0
TAIL_S = 0.5                         # every stem fades out over its last half second instead of stopping dead


def synth_buzz(samples: list[list[Any]], base_hz: float, duration: float, sr: int = SAMPLE_RATE,
               seed: int = 0) -> np.ndarray:
    """A faint bed of particle energy: a low hum rich in harmonics (base_hz × ratio, its overtones falling as
    1/k^1.1 up to BUZZ_TOP_HZ), a second hum 7 cents sharp that beats against it, and a breath of high air (noise
    band-passed to 1.5–7 kHz in the frequency domain) drifting on a slow swell. Loudness follows the scene's
    computed level, smoothed over a quarter second, since a bed should breathe, not twitch. `seed` keeps the noise
    the same on every render."""
    n = max(1, math.ceil(duration * sr))
    ratio, amp = _curves(samples, n, sr)
    k = max(1, int(0.25 * sr))
    amp = _smooth(amp, k)
    phase = 2 * np.pi * np.cumsum(base_hz * ratio) / sr
    sharp = 2 ** (7 / 1200)
    rng = np.random.default_rng(seed)
    hum = np.zeros(n)
    weights = 0.0
    for h in range(1, BUZZ_HARMONICS + 1):
        if base_hz * h * float(ratio.max()) * sharp >= BUZZ_TOP_HZ:
            break
        w = h ** -1.1
        offsets = rng.uniform(0, 2 * np.pi, 2)
        hum += w * (np.sin(h * phase + offsets[0]) + 0.4 * np.sin(h * sharp * phase + offsets[1]))
        weights += w * 1.4
    spectrum = np.fft.rfft(rng.standard_normal(n))
    freqs = np.fft.rfftfreq(n, 1 / sr)
    band = np.clip((freqs - 1500) / 500, 0, 1) * np.clip((7000 - freqs) / 2000, 0, 1)
    air = np.fft.irfft(spectrum * band, n)
    air /= max(float(np.std(air)), 1e-12)
    grid = np.arange(n) / sr
    swell = 1 - 0.3 * 0.5 * (1 - np.cos(2 * np.pi * 0.07 * grid))
    drift = 1 - 0.5 * 0.5 * (1 - np.cos(2 * np.pi * 0.17 * grid + 1.3))
    out = amp * swell * (hum / max(weights, 1e-12) + 0.06 * drift * air)
    return _tail(out * (BUZZ_PEAK / 1.25), sr)


def _tail(x: np.ndarray, sr: int) -> np.ndarray:
    """Fade the last TAIL_S out, so a stem never ends on a click."""
    m = min(len(x), int(TAIL_S * sr))
    if m > 1:
        x = x.copy()
        x[-m:] *= 0.5 * (1 + np.cos(np.linspace(0, np.pi, m)))
    return x


def write_wav(path: Path, x: np.ndarray, sr: int = SAMPLE_RATE) -> None:
    """24-bit PCM: mono from a 1-D array, stereo from an (n, 2) one."""
    pcm = (np.clip(x, -1.0, 1.0) * 8388607).astype("<i4").reshape(-1, 1).view(np.uint8)[:, :3]
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1 if x.ndim == 1 else x.shape[1])
        w.setsampwidth(3)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def read_log(text: str, prefix: str | None = None) -> dict[str, Any]:
    """The cues and tone tracks in a render's output: ``{"cues": [...], "tones": {name: {base_hz, voice, samples}}}``.
    ``prefix`` is the scene look's log_prefix (``MN``, ``VID``...); None takes any. Lines that don't parse are
    skipped: a render's output also carries Manim's own logging."""
    pat = re.compile(r"^(?P<p>[A-Z0-9]+)-(?P<k>CUE|TONE-TRACK|TONE|SOUND|MUSIC) (?P<v>.*)$")
    cues: list[dict[str, Any]] = []
    sounds: list[dict[str, Any]] = []
    music: dict[str, Any] | None = None
    tones: dict[str, dict[str, Any]] = {}
    for line in text.splitlines():
        m = pat.match(line.strip())
        if not m or (prefix and m["p"] != prefix):
            continue
        try:
            v = json.loads(m["v"])
        except ValueError:
            continue
        if m["k"] == "CUE" and isinstance(v, dict) and "t" in v:
            cues.append({"t": float(v["t"]), "kind": str(v.get("kind", "hit")), "label": str(v.get("label", "")),
                         "strength": float(v.get("strength", 1.0))})
        elif m["k"] == "SOUND" and isinstance(v, dict):
            sounds.append(v)
        elif m["k"] == "MUSIC" and isinstance(v, dict):
            music = v
        elif m["k"] == "TONE-TRACK" and isinstance(v, dict):
            tones.setdefault(str(v["name"]), {"samples": []}).update(base_hz=float(v.get("base_hz", 293.66)),
                                                                    voice=str(v.get("voice", "tone")))
        elif m["k"] == "TONE" and isinstance(v, list) and len(v) == 4:
            tones.setdefault(str(v[0]), {"base_hz": 293.66, "voice": "tone", "samples": []})["samples"].append(v[1:])
    out: dict[str, Any] = {"cues": sorted(cues, key=lambda c: c["t"]), "tones": tones}
    return out | ({"sounds": sounds} if sounds else {}) | ({"music": music} if music else {})


def probe(video: Path) -> tuple[float, int] | None:
    """A video's length in seconds and its frame rate, by ffprobe; None without ffprobe, or if it can't read the
    file (a render still being written, or a broken one): the caller falls back to the section index or the log."""
    import shutil
    import subprocess

    if not shutil.which("ffprobe"):
        return None
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=r_frame_rate:format=duration", "-of", "json", str(video)],
                             capture_output=True, text=True, check=True).stdout
        info = json.loads(out)
        num, den = info["streams"][0]["r_frame_rate"].split("/")
        return float(info["format"]["duration"]), round(int(num) / int(den))
    except (subprocess.CalledProcessError, ValueError, KeyError, IndexError, ZeroDivisionError):
        return None


def _clock(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 60}:{s % 60:02d}" if s < 3600 else f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"


def _srt_time(seconds: float) -> str:
    ms = round(seconds * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def chapters(cues: list[dict[str, Any]]) -> str:
    """``M:SS name`` per section (and the title card at 0:00), the form YouTube reads from a description."""
    rows = [(c["t"], plain(c["label"])) for c in cues if c["kind"] in ("title", "section", "credits")]
    if not rows or rows[0][0] > 0.5:
        rows.insert(0, (0.0, "Start"))
    return "\n".join(f"{_clock(t)} {name}" for t, name in rows) + "\n"


def _says(cues: list[dict[str, Any]], duration: float) -> list[tuple[float, float, str, str]]:
    """(start, end, section, text) for each say cue: it lasts until the next one, the next section, or the end."""
    out: list[tuple[float, float, str, str]] = []
    section = "Start"
    marks = sorted(cues, key=lambda c: c["t"])
    for i, c in enumerate(marks):
        if c["kind"] in ("section", "title"):
            section = plain(c["label"]) or section
        if c["kind"] != "say":
            continue
        nxt = next((d["t"] for d in marks[i + 1:] if d["kind"] in ("say", "section", "credits")), duration)
        out.append((c["t"], max(nxt, c["t"] + 0.5), section, c["label"]))
    return out


WORDS_PER_SECOND = 2.6      # an unhurried explainer voice: about 155 words a minute


def script(title: str, cues: list[dict[str, Any]], duration: float, fps: int = 60) -> str:
    """The voiceover script: each line with its start timecode (matching the marker EDL) and its room, flagged when
    the words won't fit the picture at an explainer's pace."""
    lines = [f"# {plain(title)}: voiceover", "",
             ("Read to the picture. Times are on the timeline (01:00:00:00 is the start); about "
              f"{WORDS_PER_SECOND * 60:.0f} words a minute fits."), ""]
    last = None
    for start, end, section, text in _says(cues, duration):
        if section != last:
            lines += [f"## {section}", ""]
            last = section
        room = end - start
        need = len(text.split()) / WORDS_PER_SECOND
        flag = "" if need <= room else f"  **long: needs ~{need:.1f} s**"
        lines += [f"`{timecode(start, fps)}` ({room:.1f} s){flag}", "", text, ""]
    return "\n".join(lines)


SAY_AS = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon", "θ": "theta", "λ": "lambda",
          "μ": "mu", "ν": "nu", "π": "pi", "ρ": "rho", "σ": "sigma", "τ": "tau", "φ": "phi", "χ": "chi", "ψ": "psi",
          "ω": "omega", "²": " squared", "³": " cubed", "₀": " naught", "=": " equals ", "+": " plus ", "°": " degrees",
          "∞": "infinity"}
FRACTIONS = {"1/2": "one half", "1/3": "one third", "2/3": "two thirds", "1/4": "one quarter", "3/4": "three quarters",
             "4/3": "four thirds"}


def say_as(text: str) -> str:
    """A script line as it's read aloud: "dq = 1/3 λ₀ L³" -> "d q equals one third lambda naught L cubed"."""
    s = re.sub(r"\$[^$]*\$", lambda m: f" {plain(m.group(0))} ", text)
    for a, b in FRACTIONS.items():
        s = re.sub(rf"(?<![\w/.]){a}(?![\w/.])", b, s)
    s = re.sub(r"(?<=\w)/(?=\w)", " over ", s)
    s = re.sub(r"\bd([A-Zlqrstxyzθφ])(?=\b|[²³₀])", r"d \1", s)       # dq, dθ, dr²: a small piece of something
    s = re.sub(r"(?<=\d)(?=[α-ω])", " ", s)                             # 2π
    for a, b in SAY_AS.items():
        s = s.replace(a, b)
    s = re.sub(r"[()]", "", re.sub(r"\bsin\b", "sine", re.sub(r"\bcos\b", "cosine", s)))
    return re.sub(r" +([,.;:?!)])", r"\1", re.sub(r"\s+", " ", s)).strip()


def breaths(text: str, least: int = 4) -> list[str]:
    """A line split where a reader breathes: at its punctuation, but never into pieces of under `least` words."""
    out: list[str] = []
    for piece in re.split(r"(?<=[,.;:?!])\s+", text):
        short = out and min(len(out[-1].split()), len(piece.split())) < least
        if short and not re.search(r"[.?!]$", out[-1]):
            out[-1] += " " + piece
        else:
            out.append(piece)
    return out


def reading(title: str, cues: list[dict[str, Any]]) -> str:
    """The script to record from, with how to record it."""
    says = _says(cues, (cues[-1]["t"] if cues else 0.0) + 60)
    lines = [f"# {plain(title)}: read this aloud", "",
             f"{len(says)} lines. Record them in one take, at whatever pace feels natural: the picture will follow you.",
             "",
             ("- Each row is about one breath. Stress and pause however you like, and leave at least half a second "
              "between numbered lines."),
             "- If you slip, pause, then say **the whole numbered line** again. The last whole try is the one used.",
             "- Read the words as written: that's how each line is found. A wrong small word is fine.",
             "- Leave two quiet seconds at the start.", ""]
    last = None
    for i, (_, _, section, text) in enumerate(says, 1):
        if section != last:
            lines += [f"## {section}", ""]
            last = section
        lines += [f"**{i}.** " + "  \n".join(breaths(say_as(text))), ""]
    return "\n".join(lines)


def _halves(text: str, max_chars: int) -> list[str]:
    """`text` in pieces of at most ``max_chars``, cut near the middle and after a comma if there's one about there, so
    no piece is a leftover word that flashes by."""
    if len(text) <= max_chars:
        return [text]
    spaces = [m.start() for m in re.finditer(" ", text)]
    if not spaces:
        return [text[:max_chars], *_halves(text[max_chars:], max_chars)]
    k = min(spaces, key=lambda i: abs(i - len(text) / 2) - (0.2 * len(text) if text[i - 1] in ",;:" else 0))
    return [*_halves(text[:k], max_chars), *_halves(text[k + 1:], max_chars)]


def caption_parts(text: str, max_chars: int = 84) -> list[str]:
    """One spoken line as captions: split at sentence ends, and within a sentence only if it's past ``max_chars`` (two
    lines of about 42, the usual limit)."""
    clean = re.sub(r"\$[^$]*\$", lambda m: plain(m.group(0)), text).strip()
    return [x for sentence in re.split(r"(?<=[.!?])\s+", clean) if sentence for x in _halves(sentence, max_chars)]


def srt_text(blocks: list[tuple[float, float, str]]) -> str:
    """An SRT file's text from (start, end, caption) in seconds."""
    return "".join(f"{i}\n{_srt_time(a)} --> {_srt_time(b)}\n{x}\n\n" for i, (a, b, x) in enumerate(blocks, 1))


def srt(cues: list[dict[str, Any]], duration: float, max_chars: int = 84) -> str:
    """A draft SRT from the say cues, each line's time shared out among its captions by length."""
    blocks: list[tuple[float, float, str]] = []
    for start, end, _, text in _says(cues, duration):
        parts = caption_parts(text, max_chars)
        total = sum(len(x) for x in parts) or 1
        t = start
        for x in parts:
            dt = (end - start) * len(x) / total
            blocks.append((t, t + dt, x))
            t += dt
    return srt_text(blocks)


def write_kit(meta: dict[str, Any], folder: Path, slug: str, fps: int = 60, *, sfx: bool = True,
              sfx_base_hz: float | None = None, clips: list[Any] | None = None,
              extra_stems: list[tuple[str, Path, int]] | None = None) -> list[Path]:
    """The markers and the stems for one render, into `folder`; returns what it wrote.

    `sfx` adds the cue stems (``amanim.sfx``: a tick per reveal, a swell per section, a hit per hit), one WAV per kind.
    `clips` (``amanim.fcpxml.Clip``s: the section clips, or the whole video as one) adds ``<slug>-timeline.fcpxml``,
    which lays them end to end with every stem under them and every cue as a marker: one import in Resolve.
    `extra_stems`, (name, path, samples) each, go first among them: a recorded voice, a music bed."""
    written: list[Path] = []
    stems: list[Any] = [(*s, 1) for s in extra_stems or []]     # (name, path, samples, channels), for the timeline
    cues = meta.get("cues") or []
    if cues:
        edl = folder / f"{slug}-markers.edl"
        edl.write_text(marker_edl(str(meta.get("title") or slug), cues, fps), encoding="utf-8", newline="")
        written.append(edl)
    duration = float(meta.get("duration") or 0)
    title = str(meta.get("title") or slug)
    if cues:
        chap = folder / f"{slug}-chapters.txt"
        chap.write_text(chapters(cues), encoding="utf-8")
        written.append(chap)
    if any(c.get("kind") == "say" for c in cues) and duration > 0:
        md = folder / f"{slug}-script.md"
        md.write_text(script(title, cues, duration, fps), encoding="utf-8")
        read = folder / f"{slug}-read.md"
        read.write_text(reading(title, cues), encoding="utf-8")
        cap = folder / f"{slug}-captions.srt"
        cap.write_text(srt(cues, duration), encoding="utf-8")
        written += [md, read, cap]
    for name, track in (meta.get("tones") or {}).items():
        if duration <= 0 or not track.get("samples"):
            continue
        wav = folder / f"{slug}-tone-{name}.wav"
        if track.get("voice") == "buzz":
            seed = sum(name.encode())
            x = synth_buzz(track["samples"], float(track["base_hz"]), duration, seed=seed)
        else:
            x = synth_tone(track["samples"], float(track["base_hz"]), duration)
        write_wav(wav, x)
        written.append(wav)
        stems.append((f"tone-{name}", wav, len(x), 1))
    if sfx and cues and duration > 0:
        from amanim.sfx import BASE_HZ, cue_stems      # here, not at the top: sfx imports this module

        for kind, x in cue_stems(cues, duration, sfx_base_hz or BASE_HZ).items():
            wav = folder / f"{slug}-sfx-{kind}.wav"
            write_wav(wav, x)
            written.append(wav)
            stems.append((f"sfx-{kind}", wav, len(x), 1))
    if (meta.get("sounds") or meta.get("music")) and duration > 0:
        try:
            from amanim.sound import scene_stems
        except ImportError as e:
            print(f"no fx or music stem: {e}")
        else:
            for name, x in scene_stems(meta.get("sounds") or [], meta.get("music"), duration).items():
                wav = folder / f"{slug}-{name}.wav"
                write_wav(wav, x)
                written.append(wav)
                stems.append((name, wav, len(x), 2))
    if clips:
        from amanim.fcpxml import Stem, timeline

        xml = folder / f"{slug}-timeline.fcpxml"
        xml.write_text(timeline(title, clips, cues, [Stem(path=p, name=n, samples=k, channels=c) for n, p, k, c in stems]),
                       encoding="utf-8")
        written.append(xml)
    return written


def make_kit(log_text: str, out: Path, slug: str, *, video: Path | None = None, sections: Path | None = None,
             title: str | None = None, prefix: str | None = None, fps: int = 60, duration: float | None = None,
             fcpxml: bool = False, sfx: bool = True, sfx_base_hz: float | None = None,
             extra_stems: list[tuple[str, Path, int]] | None = None) -> list[Path]:
    """The whole kit from a render's saved output: what ``python -m amanim.cues`` and ``python -m amanim.render`` do.

    The length and frame rate come from, in order: `duration` if given, then ffprobe on `video`, then the section
    index (Manim's ``--save_sections`` JSON: found beside the video in ``sections/<Scene>.json`` if not given), then
    the last thing the log mentions plus a second. With `fcpxml`, the timeline is built from the section clips, or
    from the whole video as one clip when there are no sections."""
    from amanim.fcpxml import Clip, read_sections

    meta = read_log(log_text, prefix)
    if sections is None and video is not None:
        guess = video.parent / "sections" / f"{video.stem}.json"
        sections = guess if guess.exists() else None
    clips = read_sections(sections) if sections is not None else []
    got = probe(video) if video is not None and video.exists() else None
    if got:
        fps = got[1]
        duration = duration or got[0]
    elif clips:
        fps = clips[0].fps
        duration = duration or sum(c.frames for c in clips) / fps
    if duration is None:
        duration = max([c["t"] for c in meta["cues"]] + [s[0] for t in meta["tones"].values() for s in t["samples"]]
                       + [0.0]) + 1.0
    duration = float(duration)
    if fcpxml and not clips:
        if video is None:
            raise ValueError("an FCPXML timeline needs the video or its section index (--video or --sections)")
        clips = [Clip(path=video.resolve(), name=video.stem, frames=round(duration * fps), fps=fps)]
    meta.update(duration=duration, title=title or slug)
    out.mkdir(parents=True, exist_ok=True)
    return write_kit(meta, out, slug, fps, sfx=sfx, sfx_base_hz=sfx_base_hz, clips=clips if fcpxml else None,
                     extra_stems=extra_stems)


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="python -m amanim.cues", description="A Resolve kit from a render's output.")
    ap.add_argument("log", type=Path, help="the render's saved output (manim ... 2>&1 | tee render.log)")
    ap.add_argument("--video", type=Path, help="the rendered video, for its length and frame rate")
    ap.add_argument("--out", type=Path, default=Path("."), help="where to write the kit")
    ap.add_argument("--slug", default=None, help="file name stem (default: the log's)")
    ap.add_argument("--title", default=None)
    ap.add_argument("--prefix", default=None, help="the scene's log prefix (MN, VID...); default any")
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--duration", type=float, default=None, help="seconds, if there's no video to probe")
    ap.add_argument("--sections", type=Path, default=None,
                    help="Manim's section index (--save_sections); default: sections/<Scene>.json beside --video")
    ap.add_argument("--fcpxml", action="store_true",
                    help="also write <slug>-timeline.fcpxml: sections end to end, stems under them, cues as markers")
    ap.add_argument("--no-sfx", dest="sfx", action="store_false", help="skip the cue stems (tick, swell, hit)")
    ap.add_argument("--sfx-base-hz", type=float, default=None, help="the cue stems' pitch (default D4, 293.66)")
    a = ap.parse_args(argv)
    try:
        written = make_kit(a.log.read_text(encoding="utf-8", errors="replace"), a.out, a.slug or a.log.stem,
                           video=a.video, sections=a.sections, title=a.title, prefix=a.prefix, fps=a.fps,
                           duration=a.duration, fcpxml=a.fcpxml, sfx=a.sfx, sfx_base_hz=a.sfx_base_hz)
    except ValueError as e:
        ap.error(str(e))
    for p in written:
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
