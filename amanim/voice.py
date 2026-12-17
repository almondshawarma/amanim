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

**The other direction.** Here the picture leads and the voice is cut to it. ``amanim.retime`` lets the voice lead: it
finds the lines with the same matcher, re-renders the scene with each line as long as it was spoken, then lays the
voice with this module. Because both use :func:`match`, they can't disagree about where a line is.

**How a line is found.** The script's words and the heard words are lined up in order (``difflib``), after both are
put in spoken form (λ is "lambda", y² is "y squared"). Few words of an equation match, so the cut between two lines
isn't placed by words: it goes at the longest pause between the last word that surely belongs to one and the first that
surely belongs to the next.

**Cuts only ever fall in pauses.** A word's times can be off by a tenth of a second or more, so each piece keeps up to
``PAD`` of the pause on both sides, never past the pause's middle. And a word can be placed in the wrong spot
altogether ("watch E z", with the z put after the pause), so :func:`listen` then checks the recording: an edge with
sound still going on moves outward until it's quiet. Nothing inside a line is cut, with one exception:
a line read twice ("Take a ring, sorry. Take a ring of charge.") keeps its last whole try, and says so (``RETAKE``).

The only thing the two tools share is the words file, a JSON list of ``{"text", "start", "end", ...}`` in seconds, so
neither imports the other. numpy, the standard library, and ffmpeg to read the take.
"""

from __future__ import annotations

import difflib
import itertools
import json
import re
import subprocess
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import Any

import numpy as np

from amanim.cues import SAMPLE_RATE, _says, caption_parts, plain, probe, read_log, srt_text, timecode, write_wav

PAD = 0.25            # seconds of pause kept around a line, at most
BREATH = 0.15         # the least silence between two lines when one runs late
FADE = 0.01           # each cut fades over this long, so it can't click
RUN_ON = 0.2          # two lines with less than this between them, beside a pause of OUTER_PAUSE: a word put on the
                      # wrong side of it. The cut goes to the pause, where no sound is lost whoever was right
OUTER_PAUSE = 0.6     # a pause this long separates the take's first or last line from talk that isn't the script
MIN_HEARD = 0.4       # a line with fewer of its words found than this counts as not heard
TRY_PAUSE = 0.35      # a pause this long can separate two tries at a line
QUIET_S = 0.2         # sound has stopped when it stays stopped this long: longer than the gap inside "eight"
JOIN = 0.1            # how far the cut between two lines said in one breath may move to find the quiet between them
REACH = 1.5           # how far listen() moves an edge at most, so a noisy recording can't run away with it
TRY_WHOLE = 0.8       # what's kept of a line read twice must have this share of the script's word count

SPOKEN = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon", "θ": "theta", "λ": "lambda",
          "μ": "mu", "ν": "nu", "π": "pi", "ρ": "rho", "σ": "sigma", "τ": "tau", "φ": "phi", "χ": "chi", "ψ": "psi",
          "ω": "omega", "²": "squared", "³": "cubed", "₀": "naught", "=": "equals", "+": "plus", "°": "degrees",
          "∞": "infinity"}


@dataclass(frozen=True)
class Span:
    """Where one script line is in the take, in seconds: from :func:`match`, or written by hand in a lines file."""

    text: str
    heard: float = 0.0                # the share of its words found in the take
    extra: int = 0                    # words said beyond the script's
    start: float | None = None        # its first word; None if it wasn't heard
    end: float | None = None          # its last word's end
    cut_in: float = 0.0               # the piece to use, pauses included
    cut_out: float = 0.0
    dropped: float = 0.0              # seconds of earlier tries left out
    pause: float | None = None        # the silence after it, before the next line; None at the take's end
    words: tuple[float, ...] = ()     # when each of its spoken words starts, for captions that follow a pause inside it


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
    dropped: float = 0.0              # seconds of earlier tries left out
    pause: float | None = None        # the silence after it in the take
    words: tuple[float, ...] = ()     # when each of its spoken words starts in the take


def spoken(text: str) -> list[str]:
    """The words of `text` as they'd be heard, lower case: "λ₀ y²" -> lambda, naught, y, squared."""
    text = re.sub(r"\$[^$]*\$", lambda m: f" {plain(m.group(0))} ", text).lower().replace("’", "'")
    for sign, word in SPOKEN.items():
        text = text.replace(sign, f" {word} ")
    text = re.sub(r"\bcos\b", "cosine", re.sub(r"\bsin\b", "sine", text))
    return re.findall(r"[a-z0-9]+(?:'[a-z]+)?", text)


def _gap(words: list[dict[str, Any]], k: int) -> float:
    """The pause just before word k."""
    return float(words[k]["start"] - words[k - 1]["end"])


def _widest(words: list[dict[str, Any]], lo: int, hi: int) -> int:
    """The k in lo..hi with the longest pause just before word k."""
    return max(range(lo, hi + 1), key=lambda k: words[k]["start"] - words[k - 1]["end"])


def _whole_try(want: list[str], words: list[dict[str, Any]], a: int, b: int) -> tuple[int, int]:
    """The part of words a..b to keep for a line that was read more than once: the run of whole phrases that has the
    most of the script's words and the fewest others, the last one if two are as good. A run shorter than the line is
    never chosen, so a phrase the recogniser misheard can't be mistaken for a failed try and cut."""
    starts = [a] + [k for k in range(a + 1, b) if words[k]["start"] - words[k - 1]["end"] >= TRY_PAUSE]
    stops = starts[1:] + [b]
    best, keep = -1.0, (a, b)
    for i, p in enumerate(starts):
        for q in stops[i:]:
            said = [t for w in words[p:q] for t in spoken(str(w["text"]))]
            if len(said) < TRY_WHOLE * len(want):
                continue
            same = sum(n for _, _, n in difflib.SequenceMatcher(None, want, said, autojunk=False).get_matching_blocks())
            score = same - 0.5 * (len(said) - same)
            if score >= best:                              # >=, going forward in time: ties go to the later try
                best, keep = score, (p, q)
    return keep


def _word_starts(want: list[str], words: list[dict[str, Any]]) -> tuple[float, ...]:
    """When each word the script wants was said, from the words heard for that line. One that was misheard gets a time
    between its neighbours'."""
    heard = [(tok, float(w["start"])) for w in words for tok in spoken(str(w["text"]))]
    known: dict[int, float] = {0: float(words[0]["start"]), len(want): float(words[-1]["end"])}
    for a, b, n in difflib.SequenceMatcher(None, want, [t for t, _ in heard], autojunk=False).get_matching_blocks():
        known.update({a + j: heard[b + j][1] for j in range(n)})
    return tuple(float(x) for x in np.interp(range(len(want)), sorted(known), [known[k] for k in sorted(known)]))


def match(texts: list[str], words: list[dict[str, Any]]) -> list[Span]:
    """Where each line of the script was said in the take, in order."""
    script = [(tok, i) for i, text in enumerate(texts) for tok in spoken(text)]
    heard = [(tok, k) for k, w in enumerate(words) for tok in spoken(str(w["text"]))]
    size = [len(spoken(text)) for text in texts]
    found: list[list[int]] = [[] for _ in texts]           # for each line, the heard words that matched it
    lined_up = difflib.SequenceMatcher(None, [t for t, _ in script], [t for t, _ in heard], autojunk=False)
    for a, b, n in lined_up.get_matching_blocks():
        for j in range(n):
            found[script[a + j][1]].append(heard[b + j][1])
    sure = [i for i, f in enumerate(found) if f and len(f) >= MIN_HEARD * size[i]]

    first: dict[int, int] = {}                             # line -> index of its first word, and one past its last
    last: dict[int, int] = {}
    for i, j in itertools.pairwise(sure):
        k = _widest(words, found[i][-1] + 1, found[j][0]) if found[j][0] > found[i][-1] else found[j][0]
        if _gap(words, k) < RUN_ON:                        # no pause here: is there a long one a word or two away?
            near = _widest(words, max(found[i][0] + 1, k - 2), min(found[j][-1], k + 2))
            k = near if _gap(words, near) >= OUTER_PAUSE else k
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

    kept: dict[int, tuple[int, int]] = {}
    extra: dict[int, int] = {}
    for i in sure:
        a, b = first[i], last[i]
        extra[i] = max(sum(a <= k < b for _, k in heard) - size[i], 0)
        kept[i] = _whole_try(spoken(texts[i]), words, a, b) if _too_many(extra[i], size[i]) else (a, b)
        if kept[i] != (a, b):
            extra[i] = max(sum(kept[i][0] <= k < kept[i][1] for _, k in heard) - size[i], 0)

    out: list[Span] = []
    for i, text in enumerate(texts):
        share = len(found[i]) / max(size[i], 1)
        if i not in kept:
            out.append(Span(text, heard=share))
            continue
        a, b = kept[i]
        t0, t1 = float(words[a]["start"]), float(words[b - 1]["end"])
        before = t0 - float(words[a - 1]["end"]) if a else 2 * t0
        after = float(words[b]["start"]) - t1 if b < len(words) else None
        lead, tail = min(PAD, max(before, 0) / 2), min(PAD, max(2 * PAD if after is None else after, 0) / 2)
        whole = float(words[last[i] - 1]["end"]) - float(words[first[i]]["start"])
        out.append(Span(text, heard=share, extra=extra[i], start=t0, end=t1, cut_in=t0 - lead, cut_out=t1 + tail,
                        dropped=whole - (t1 - t0), pause=after, words=_word_starts(spoken(text), words[a:b])))
    return out


def listen(take: np.ndarray, spans: list[Span], sr: int = SAMPLE_RATE) -> list[Span]:
    """The same lines with their edges checked against the sound. The words file says where a line starts and ends;
    if the recording is still loud there, the edge moves out until it has been quiet for QUIET_S, as far as the
    neighbouring words and REACH allow. Edges only move outward, so this can keep a sound too many and never cut a
    word. "Loud" is over a thirtieth of the line's own level and three times the room's, so a soft last "s" counts
    and an air conditioner doesn't."""
    step = max(round(0.01 * sr), 1)                        # a level every 10 ms
    n = len(take) // step
    if not n:
        return spans
    level = np.sqrt(np.mean(np.square(take[: n * step].astype(float)).reshape(n, step), axis=1))
    room = float(np.percentile(level, 10))
    frame = step / sr
    quiet = max(round(QUIET_S / frame), 1)

    out: list[Span] = []
    behind = 0.0                                           # where the line before ends: never reach into it
    for s in spans:
        if s.start is None or s.end is None:
            out.append(s)
            continue
        i, j = int(s.start / frame), min(max(int(s.end / frame), int(s.start / frame) + 1), n)
        loud = level > max(float(np.sqrt(np.mean(level[i:j] ** 2))) / 30 if j > i else 0.0, 3 * room)
        ahead = s.end + s.pause if s.pause is not None else n * frame
        low, high = max(behind, s.start - REACH, 0.0), min(ahead, s.end + REACH, n * frame)
        start, end = s.start, s.end
        while (k := np.flatnonzero(loud[max(int(start / frame) - quiet, 0): int(start / frame)])).size and start > low:
            start = max(min((max(int(start / frame) - quiet, 0) + int(k[0])) * frame, start - frame), low)
        while (k := np.flatnonzero(loud[int(end / frame): int(end / frame) + quiet])).size and end < high:
            end = min(max((int(end / frame) + int(k[-1]) + 1) * frame, end + frame), high)
        lead = min(s.start - s.cut_in, max(start - behind, 0.0) / 2)
        tail = min(s.cut_out - s.end, max(ahead - end, 0.0) / 2)
        out.append(replace(s, start=start, end=end, cut_in=start - lead, cut_out=end + tail,
                           pause=None if s.pause is None else ahead - end))
        behind = end
    # Two lines said in one breath meet at a word time, and a word time can be a few hundredths of a second off: enough
    # to put the cut on the next word's first sound. Cut at the quietest moment beside it instead.
    for i, (a, b) in enumerate(itertools.pairwise(out)):
        if a.end is None or b.start is None or b.start - a.end > frame:
            continue
        low = max(int((a.end - JOIN) / frame), int((a.start or 0.0) / frame) + 1)
        high = min(int((b.start + JOIN) / frame) + 1, int((b.end or b.start) / frame), n)
        if high <= low:
            continue
        near = level[low:high]
        first = last = int(np.argmin(near))
        if near[first] > level[min(int(a.end / frame), n - 1)] / 2:                # nowhere quieter: the words decide
            continue
        hush = max(2 * float(near[first]), room)                                   # the quiet stretch: cut in its middle
        while first > 0 and near[first - 1] <= hush:
            first -= 1
        while last < len(near) - 1 and near[last + 1] <= hush:
            last += 1
        cut = (low + (first + last + 1) / 2) * frame
        out[i] = replace(a, end=cut, cut_out=cut, pause=None if a.pause is None else 0.0)
        out[i + 1] = replace(b, start=cut, cut_in=cut)
    return out


def _too_many(extra: int, size: int) -> bool:
    """Whether a line has so many words the script doesn't that it was probably started more than once."""
    return extra > 3 + 0.3 * size


def write_lines(path: Path, spans: list[Span], voice: str = "") -> None:
    """The lines file: where each script line is in the take. A scene reads it (``AMANIM_VOICE``) to time itself."""
    path.write_text(json.dumps({"voice": voice, "lines": [asdict(s) for s in spans]}, indent=1, ensure_ascii=False),
                    encoding="utf-8")


def read_lines(path: Path) -> list[Span]:
    """The spans in a lines file. Only ``text``, ``start`` and ``end`` are needed, so one can be written by hand (to
    time a scene to a narration whose words aren't the script's); the rest defaults to a cut right at the words."""
    known = {f.name for f in fields(Span)}
    out: list[Span] = []
    for row in json.loads(path.read_text(encoding="utf-8"))["lines"]:
        s = {k: v for k, v in row.items() if k in known}
        if s.get("start") is not None:
            s.setdefault("heard", 1.0)
            s.setdefault("cut_in", s["start"])
            s.setdefault("cut_out", s["end"])
        s["words"] = tuple(s.get("words", ()))
        out.append(Span(**s))
    return out


def put_lines(cues: list[dict[str, Any]], spans: list[Span], duration: float) -> list[Line]:
    """Each say cue with its span of the take and where it lands: on its marker, or just after the line before if that
    one ran long. `spans` are in the script's order, one per say cue."""
    says = _says(cues, duration)
    if [t for *_, t in says] != [s.text for s in spans]:
        raise ValueError("the recording's lines and the render's say() lines differ: match them again")
    out: list[Line] = []
    free = 0.0                                             # when the line before has finished, on the timeline
    for (cue, end, _, text), s in zip(says, spans, strict=True):
        if s.start is None or s.end is None:
            out.append(Line(text, cue, end - cue, heard=s.heard))
            continue
        at = max(cue, free + BREATH if free else 0.0)
        out.append(Line(text, cue, end - cue, heard=s.heard, extra=s.extra, start=s.start, end=s.end, cut_in=s.cut_in,
                        cut_out=s.cut_out, at=at, dropped=s.dropped, pause=s.pause,
                        words=tuple(s.words)))
        free = at + s.end - s.start
    return out


def find_lines(cues: list[dict[str, Any]], words: list[dict[str, Any]], duration: float) -> list[Line]:
    """Every say cue, with where it was said in the take and where it goes on the timeline."""
    return put_lines(cues, match([text for *_, text in _says(cues, duration)], words), duration)


def lay(take: np.ndarray, lines: list[Line], duration: float, sr: int = SAMPLE_RATE) -> np.ndarray:
    """The take's pieces on one track: at least as long as the video, and longer if the voice runs past its end. Each
    piece runs on into the pause after it, as far as the next one, so a pause sounds like the room it was recorded in
    and not like the sound being switched off."""
    end = max([duration] + [ln.at + ln.cut_out - (ln.start or 0) for ln in lines if ln.start is not None])
    out = np.zeros(round(end * sr) + 1)
    n = round(FADE * sr)
    laid = [ln for ln in lines if ln.start is not None]
    for ln, after in itertools.zip_longest(laid, laid[1:]):
        cut_out = ln.cut_out
        if after is not None and ln.pause is not None:
            free = (after.at - (after.start - after.cut_in)) - (ln.at + ln.cut_out - ln.start)      # on the timeline
            quiet = ln.end + ln.pause - PAD - ln.cut_out                                            # in the take
            cut_out += max(min(free + FADE, quiet + FADE), 0.0)
        piece = take[round(ln.cut_in * sr): round(cut_out * sr)].astype(float)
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


def noises(take: np.ndarray, lines: list[Line], sr: int = SAMPLE_RATE) -> list[tuple[Line, float]]:
    """(line, seconds into the take) for each kept pause with a sound in it: a cough, a page. The pause is kept whole, so
    this would be heard. A sound counts when it's over a tenth as loud as the line before it, for 50 ms or more."""
    out: list[tuple[Line, float]] = []
    step = max(round(0.01 * sr), 1)
    for ln in lines:
        if ln.start is None or ln.end is None or ln.pause is None:
            continue
        rest = take[round(ln.cut_out * sr): round((ln.end + ln.pause - PAD) * sr)].astype(float)
        said = take[round(ln.start * sr): round(ln.end * sr)].astype(float)
        n = len(rest) // step
        if not n or not len(said):
            continue
        loud = np.sqrt(np.mean(np.square(rest[: n * step]).reshape(n, step), axis=1)) > 0.1 * np.sqrt(np.mean(said ** 2))
        if loud.sum() >= 5:
            out.append((ln, ln.cut_out + int(np.argmax(loud)) * step / sr))
    return out


def captions(lines: list[Line], duration: float) -> str:
    """An SRT with the script's words at the voice's times. A caption comes up with its own first word, so a pause in
    the middle of a line doesn't show what hasn't been said yet."""
    blocks: list[tuple[float, float, str]] = []
    for ln in lines:
        if ln.start is None or ln.end is None:
            continue
        parts = caption_parts(ln.text)
        size = [len(spoken(x)) for x in parts]
        if len(ln.words) == sum(size) and all(size):
            first = [ln.words[sum(size[:i])] - ln.start for i in range(len(parts))]
        else:                                              # a lines file written by hand: share the time out by length
            chars = [len(x) for x in parts]
            first = [(ln.end - ln.start) * sum(chars[:i]) / sum(chars) for i in range(len(parts))]
        turn = [0.0, *first[1:], ln.end - ln.start]
        blocks += [(min(ln.at + a, duration), min(ln.at + b, duration), x)
                   for a, b, x in zip(turn, turn[1:], parts, strict=False)]
    return srt_text([b for b in blocks if b[1] > b[0]])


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
        if ln.dropped > 0.01:
            out.append(f"RETAKE     {where}  (read more than once: kept the last whole try, left out {ln.dropped:.1f} s)")
        if _too_many(ln.extra, len(spoken(ln.text))):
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
    take = read_audio(a.voice)
    texts = [c["label"] for c in cues if c["kind"] == "say"]
    lines = put_lines(cues, listen(take, match(texts, json.loads(words_file.read_text(encoding="utf-8")))), duration)
    if not lines:
        ap.error("that log has no say() lines")

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")           # a Windows console can't print λ otherwise
    a.out.mkdir(parents=True, exist_ok=True)
    slug = a.slug or a.log.stem
    wav, cap = a.out / f"{slug}-voice.wav", a.out / f"{slug}-voice-captions.srt"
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
