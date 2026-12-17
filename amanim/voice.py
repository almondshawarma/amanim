"""voice.py — put a recorded voiceover onto the picture, line by line, and caption it with what was really said.

The kit (``amanim.cues``) writes a script whose every line has a time: where its ``self.say(...)`` fires. Record it in
one take, at any pace, with any pauses. Kairos (github.com/almondshawarma/kairos) then finds when each word was said::

    kairos index take.wav                               # finds every word
    kairos words take.wav                               # writes take.words.json
    python -m amanim.voice render.log --voice take.wav --video Scene.mp4 --out editing/dq --slug dq

and this writes, beside the rest of the kit:

- ``<slug>-voice.wav``: the take cut at the pauses between lines, with each line laid where its marker is. As long as
  the video, so it drops at the timeline's start like every other stem.
- ``<slug>-voice-captions.srt``: the script's own spelling (Whisper can't know λ₀), at the times the voice says it.

and prints a line for everything that needs a person: a line that wasn't heard, one that ran past its room, one with a
lot of words the script doesn't have (a restart, a second try), and a cut that landed on sound instead of a pause.

**How a line is found.** The script's words and the heard words are lined up in order (``difflib``), after both are
put in spoken form (λ is "lambda", y² is "y squared"). Few words of an equation match, so the cut between two lines
isn't placed by words: it goes at the longest pause between the last word that surely belongs to one and the first that
surely belongs to the next.

**Cuts only ever fall in pauses.** A word's times can be off by a tenth of a second or more, so each piece keeps up to
``PAD`` of the pause on both sides, never past the pause's middle. Nothing inside a line is cut.

The only thing the two tools share is the words file, a JSON list of ``{"text", "start", "end", ...}`` in seconds, so
neither imports the other. numpy, the standard library, and ffmpeg to read the take.
"""

from __future__ import annotations

import difflib
import itertools
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from amanim.cues import SAMPLE_RATE, _says, plain, probe, read_log, srt, timecode, write_wav

PAD = 0.25            # seconds of pause kept around a line, at most
BREATH = 0.15         # the least silence between two lines when one runs late
FADE = 0.01           # each cut fades over this long, so it can't click
OUTER_PAUSE = 0.6     # a pause this long separates the take's first or last line from talk that isn't the script
MIN_HEARD = 0.4       # a line with fewer of its words found than this counts as not heard

SPOKEN = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon", "θ": "theta", "λ": "lambda",
          "μ": "mu", "ν": "nu", "π": "pi", "ρ": "rho", "σ": "sigma", "τ": "tau", "φ": "phi", "χ": "chi", "ψ": "psi",
          "ω": "omega", "²": "squared", "³": "cubed", "₀": "naught", "=": "equals", "+": "plus", "°": "degrees",
          "∞": "infinity"}


@dataclass(frozen=True)
class Line:
    """One line of the script, and where it is in the take and on the timeline. Times are in seconds."""

    text: str
    cue: float                        # where the picture wants it
    room: float                       # seconds until the next line or section
    heard: float = 0.0                # the share of its words found in the take
    extra: int = 0                    # words said beyond the script's
    start: float | None = None        # its first word in the take; None if it wasn't heard
    end: float | None = None          # its last word's end in the take
    cut_in: float = 0.0               # the piece of the take to use, pauses included
    cut_out: float = 0.0
    at: float = 0.0                   # where its first word lands on the timeline


def spoken(text: str) -> list[str]:
    """The words of `text` as they'd be heard, lower case: "λ₀ y²" -> lambda, naught, y, squared."""
    text = re.sub(r"\$[^$]*\$", lambda m: f" {plain(m.group(0))} ", text).lower().replace("’", "'")
    for sign, word in SPOKEN.items():
        text = text.replace(sign, f" {word} ")
    return re.findall(r"[a-z0-9]+(?:'[a-z]+)?", text)


def _widest(words: list[dict[str, Any]], lo: int, hi: int) -> int:
    """The k in lo..hi with the longest pause just before word k."""
    return max(range(lo, hi + 1), key=lambda k: words[k]["start"] - words[k - 1]["end"])


def find_lines(cues: list[dict[str, Any]], words: list[dict[str, Any]], duration: float) -> list[Line]:
    """Every say cue, with where it was said in the take and where it goes on the timeline."""
    says = _says(cues, duration)
    script = [(tok, i) for i, (_, _, _, text) in enumerate(says) for tok in spoken(text)]
    heard = [(tok, k) for k, w in enumerate(words) for tok in spoken(str(w["text"]))]
    size = [len(spoken(text)) for _, _, _, text in says]
    found: list[list[int]] = [[] for _ in says]            # for each line, the heard words that matched it
    match = difflib.SequenceMatcher(None, [t for t, _ in script], [t for t, _ in heard], autojunk=False)
    for a, b, n in match.get_matching_blocks():
        for j in range(n):
            found[script[a + j][1]].append(heard[b + j][1])
    sure = [i for i, f in enumerate(found) if f and len(f) >= MIN_HEARD * size[i]]

    first: dict[int, int] = {}                             # line -> index of its first word, and one past its last
    last: dict[int, int] = {}
    for i, j in itertools.pairwise(sure):
        k = _widest(words, found[i][-1] + 1, found[j][0]) if found[j][0] > found[i][-1] else found[j][0]
        last[i] = first[j] = k
    if sure:
        i, j = sure[0], sure[-1]
        first[i], last[j] = 0, len(words)
        if (f := found[i][0]) > 0:                         # talk before the first line ("okay, take two")
            k = _widest(words, 1, f)
            first[i] = k if words[k]["start"] - words[k - 1]["end"] >= OUTER_PAUSE else 0
        if (f := found[j][-1]) < len(words) - 1:           # and after the last
            k = _widest(words, f + 1, len(words) - 1)
            last[j] = k if words[k]["start"] - words[k - 1]["end"] >= OUTER_PAUSE else len(words)

    out: list[Line] = []
    free = 0.0                                             # when the line before has finished, on the timeline
    for i, (cue, end, _, text) in enumerate(says):
        if i not in first:
            out.append(Line(text, cue, end - cue, heard=len(found[i]) / max(size[i], 1)))
            continue
        a, b = first[i], last[i]
        t0, t1 = float(words[a]["start"]), float(words[b - 1]["end"])
        before = t0 - float(words[a - 1]["end"]) if a else 2 * t0
        after = float(words[b]["start"]) - t1 if b < len(words) else 2 * PAD
        lead, tail = min(PAD, max(before, 0) / 2), min(PAD, max(after, 0) / 2)
        at = max(cue, free + BREATH if free else 0.0)
        out.append(Line(text, cue, end - cue, heard=len(found[i]) / max(size[i], 1),
                        extra=max(sum(a <= k < b for _, k in heard) - size[i], 0),
                        start=t0, end=t1, cut_in=t0 - lead, cut_out=t1 + tail, at=at))
        free = at + t1 - t0
    return out


def lay(take: np.ndarray, lines: list[Line], duration: float, sr: int = SAMPLE_RATE) -> np.ndarray:
    """The take's pieces on one track: at least as long as the video, and longer if the voice runs past its end."""
    end = max([duration] + [ln.at + ln.cut_out - (ln.start or 0) for ln in lines if ln.start is not None])
    out = np.zeros(round(end * sr) + 1)
    n = round(FADE * sr)
    for ln in lines:
        if ln.start is None:
            continue
        piece = take[round(ln.cut_in * sr): round(ln.cut_out * sr)].astype(float)
        if len(piece) > 2 * n:
            ramp = np.linspace(0, 1, n)
            piece[:n] *= ramp
            piece[-n:] *= ramp[::-1]
        i = round((ln.at - (ln.start - ln.cut_in)) * sr)
        piece, i = piece[max(-i, 0):], max(i, 0)           # a line at 0:00 has no room for its lead-in
        out[i: i + len(piece)] += piece[: len(out) - i]    # two pads may overlap; two voices never do
    return out[: max(round(duration * sr), len(out) - 1)]


def loud_cuts(take: np.ndarray, lines: list[Line], sr: int = SAMPLE_RATE) -> list[Line]:
    """The lines with a cut that isn't in a pause: the 20 ms at the cut are over a tenth as loud as the line itself.
    The word times said it was quiet there, and the sound says otherwise."""
    def level(t0: float, t1: float) -> float:
        x = take[max(round(t0 * sr), 0): max(round(t1 * sr), 0)]
        return float(np.sqrt(np.mean(np.square(x, dtype=float)))) if len(x) else 0.0

    half = 0.01
    return [ln for ln in lines if ln.start is not None and ln.end is not None and
            max(level(c - half, c + half) for c in (ln.cut_in, ln.cut_out)) > 0.1 * level(ln.start, ln.end)]


def captions(lines: list[Line], duration: float) -> str:
    """An SRT with the script's words at the voice's times."""
    marks: list[dict[str, Any]] = []
    for ln in lines:
        if ln.start is not None and ln.end is not None:
            marks += [{"t": ln.at, "kind": "say", "label": ln.text},
                      {"t": ln.at + ln.end - ln.start, "kind": "section", "label": ""}]
    return srt(marks, duration)


def report(lines: list[Line], fps: int) -> list[str]:
    """What a person should look at, by timecode. Empty when every line was heard and fits."""
    out: list[str] = []
    for ln in lines:
        where = f"{timecode(ln.cue, fps)}  {ln.text[:60]}"
        if ln.start is None or ln.end is None:
            out.append(f"NOT HEARD  {where}  ({ln.heard:.0%} of its words found)")
            continue
        if ln.at - ln.cue > 0.05:
            out.append(f"LATE       {where}  (starts {ln.at - ln.cue:.1f} s after its marker)")
        if (over := ln.at + ln.end - ln.start - ln.cue - ln.room) > 0.05:
            out.append(f"TOO LONG   {where}  (runs {over:.1f} s past its room)")
        if ln.extra > 3 + 0.3 * len(spoken(ln.text)):
            out.append(f"EXTRA      {where}  ({ln.extra} words that aren't in the script: a second try?)")
    return out


def read_audio(path: Path, sr: int = SAMPLE_RATE) -> np.ndarray:
    """A file's sound as mono floats, on the file's own clock (a late start is kept as silence, as Kairos does)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-af",
                          f"aresample={sr}:async=1:first_pts=0", "-f", "f32le", "-"], capture_output=True, check=True)
    return np.frombuffer(raw.stdout, dtype="<f4")


def main(argv: list[str] | None = None) -> int:
    import argparse
    import sys

    ap = argparse.ArgumentParser(prog="python -m amanim.voice", description="Lay a recorded voiceover on its markers.")
    ap.add_argument("log", type=Path, help="the render's saved output, the one the kit was made from")
    ap.add_argument("--voice", type=Path, required=True, help="the recording (any audio or video file)")
    ap.add_argument("--words", type=Path, help="Kairos's words file (default: <voice>.words.json)")
    ap.add_argument("--video", type=Path, required=True, help="the rendered video, for its length and frame rate")
    ap.add_argument("--out", type=Path, default=Path("."))
    ap.add_argument("--slug", default=None, help="file name stem (default: the log's)")
    ap.add_argument("--prefix", default=None, help="the scene's log prefix (MN, VID...); default any")
    a = ap.parse_args(argv)
    words_file = a.words or a.voice.with_suffix(".words.json")
    if not words_file.exists():
        ap.error(f"no {words_file}: run `kairos index \"{a.voice}\"`, then `kairos words \"{a.voice}\"`")
    got = probe(a.video)
    if got is None:
        ap.error(f"ffprobe can't read {a.video}")
    duration, fps = got
    cues = read_log(a.log.read_text(encoding="utf-8", errors="replace"), a.prefix)["cues"]
    lines = find_lines(cues, json.loads(words_file.read_text(encoding="utf-8")), duration)
    if not lines:
        ap.error("that log has no say() lines")

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")           # a Windows console can't print λ otherwise
    a.out.mkdir(parents=True, exist_ok=True)
    slug = a.slug or a.log.stem
    wav, cap = a.out / f"{slug}-voice.wav", a.out / f"{slug}-voice-captions.srt"
    take = read_audio(a.voice)
    write_wav(wav, lay(take, lines, duration))
    cap.write_text(captions(lines, duration), encoding="utf-8")
    print(f"{sum(ln.start is not None for ln in lines)} of {len(lines)} lines placed")
    for row in report(lines, fps):
        print(row)
    for ln in loud_cuts(take, lines):
        print(f"CHECK CUT  {timecode(ln.cue, fps)}  {ln.text[:60]}  (sound at the cut: a word may be clipped)")
    print(wav)
    print(cap)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
