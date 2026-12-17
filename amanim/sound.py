"""sound.py — sound effects, music and a finished mix, synthesized from scratch, so there is nothing to license.

Needs the ``sound`` extra (``pip install amanim[sound]``: scipy and soundfile); the rest of amanim doesn't.

    from amanim.sound import Events, duck_mix, master
    ev = Events(seed=1)
    ev.add(2.0, "whoosh", -14)
    ev.rain(loss_times, db=-24, pitches=(880, 1174, 1318))     # one small sound per particle lost, when it's lost
    to_video_time = ev.clock(lambda t: sim_time(t), 3.0, 9.0)  # a tick each time simulated time doubles
    master(duck_mix(voice, lines, ev.q, music), "mix.wav")     # music and effects dip under the voice; -14 LUFS

In a scene, ``self.sound(...)``, ``self.rain(...)`` and ``self.music(...)`` (amanim.scene) ask for the same things on the
scene's clock, the kit writes them as stems, and ``python -m amanim.retime`` mixes them under the recorded voice.

**What makes it computed.** An effect placed by ear says "something happened". ``rain`` and ``clock`` place one sound
per event of the simulation, so the rhythm the viewer hears is data: a loss rate, a half-life, a slowing clock.

Four layers, each usable alone:

- **Effects** (``SOUNDS``): each returns a mono array with peak 1. All have defaults; the arguments retune them.
- **Music**: ``score(spec, seconds)`` from ``{"bpm", "chords", "arp", "layers": {name: [(time, level), ...]}}``, or
  ``{"style": "ambient", "chords", "chord_s", "layers": {"pad", "drone", "air", "pulse"}}``: held chords kept low, below
  the effects' register, so they sit behind the voice. Chords are MIDI notes, the bass first.
- **Placing**: ``put`` (time, gain, pan), ``curve`` (a level over time), ``reverb``.
- **The mix**: ``duck_mix`` and ``master``.

**Randomness.** Noise comes from one generator, ``RNG``, so a sound depends on what was made before it. ``reseed(n)``
before a mix makes the mix repeatable to the sample. (``Events`` has its own generator: its choices don't move the noise.)

Levels are dB against the voice's RMS while it's talking, so a cue keeps its place whatever the voice's level.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

import numpy as np

try:
    import soundfile as sf
    from scipy.signal import butter, fftconvolve, istft, resample_poly, sosfilt, stft
except ImportError as e:
    raise ImportError("amanim.sound needs scipy and soundfile: pip install amanim[sound]") from e

SR = 48000
RNG = np.random.default_rng(0)
PENTATONIC = (0, 2, 4, 7, 9, 12, 14, 16, 19)       # semitones: any few of these sound right together
VOICE_RMS = 10 ** (-20 / 20)                       # the voice level assumed when there's no voice yet (the stems)
BEAT_BALANCE = {"pad": .8, "arp": .9, "bass": .55, "drums": .6}        # the layers' levels, each at equal RMS first
AMBIENT_BALANCE = {"pad": .8, "drone": .5, "air": .22, "pulse": .45}

Array = np.ndarray
Cue = tuple[Any, ...]                              # (time, sound, dB) or (time, sound, dB, {options, "pan"})


def reseed(seed: int) -> None:
    """Start the noise again from `seed`, in place, so everything already holding RNG follows."""
    RNG.bit_generator.state = np.random.default_rng(seed).bit_generator.state


# ---------------------------------------------------------------- building blocks

def times(d: float) -> Array:
    """The time of every sample of a sound `d` seconds long."""
    return np.arange(int(d * SR)) / SR


def hz(midi: float) -> float:
    return 440 * 2 ** ((midi - 69) / 12)


def unit(x: Array) -> Array:
    """Scaled to peak 1."""
    return x / max(np.abs(x).max(), 1e-9)


def phase(f: Array) -> Array:
    """The phase of a tone whose frequency changes: the running sum of it, so a glide never clicks."""
    return 2 * np.pi * np.cumsum(f) / SR


def band(x: Array, lo: float | None = None, hi: float | None = None, order: int = 2) -> Array:
    """Only what's between `lo` and `hi` Hz (Butterworth)."""
    if lo:
        x = sosfilt(butter(order, lo, "high", fs=SR, output="sos"), x, axis=0)
    if hi:
        x = sosfilt(butter(order, hi, "low", fs=SR, output="sos"), x, axis=0)
    return x


def air(d: float, f0: float, f1: float, width: float = .7, peak: float = .5, g: np.random.Generator | None = None) -> Array:
    """Noise whose pitch centre glides f0 -> f1, `width` octaves wide; loudest at `peak` of the way through."""
    n = int(d * SR)
    f, t, z = stft((g or RNG).normal(size=n + 4096), SR, nperseg=1024)
    u = np.clip(t / d, 0, 1)
    fc = f0 * (f1 / f0) ** u
    z = z * np.exp(-.5 * (np.log2(np.maximum(f, 20)[:, None] / fc) / width) ** 2)
    x = istft(z, SR, nperseg=1024)[1][:n]
    u = times(d) / d
    return unit(x * np.where(u < peak, (u / peak) ** 2, ((1 - u) / (1 - peak)) ** 2))


# ---------------------------------------------------------------- effects: each a mono sound with peak 1

def whoosh(d: float = .55, f0: float = 350, f1: float = 2600, peak: float = .55) -> Array:
    """Something large passes."""
    return air(d, f0, f1, .8, peak)


def swipe(d: float = .28) -> Array:
    """Something small passes, quickly."""
    return air(d, 1200, 6000, .6, .7)


def hiss(d: float = 2.0) -> Array:
    """Gas, or sand."""
    return unit(air(d, 5000, 4000, 1.0, .3))


def riser(d: float = 1.0, f0: float = 200, f1: float = 1600) -> Array:
    """Building to something: end it on the event."""
    u = times(d) / d
    return unit((air(d, f0 * 2, f1 * 3, .8, .95) * .7 + np.sin(phase(f0 * (f1 / f0) ** (u ** 1.5))) * .5) * u ** 2)


def faller(d: float = .9, f0: float = 900, f1: float = 90) -> Array:
    """Losing energy, or a wrong answer."""
    u = times(d) / d
    return unit(np.tanh(2 * np.sin(phase(f0 * (f1 / f0) ** u))) * (1 - u) ** 1.5 * np.minimum(1, u * 40))


def pop(f: float = 600, d: float = .11) -> Array:
    """A thing appears."""
    t = times(d)
    return unit(np.sin(phase(f * (1 + .9 * np.exp(-t / .012)))) * np.exp(-t / .025) * np.minimum(1, t / .0015))


def bubble(f: float = 420, d: float = .14) -> Array:
    """A softer, rising pop."""
    t = times(d)
    return unit(np.sin(phase(f * (.8 + 1.1 * t / d))) * np.exp(-t / .04) * np.minimum(1, t / .004))


def tick(f: float = 2300, d: float = .03) -> Array:
    """A count goes up by one."""
    t = times(d)
    return unit((np.sin(2 * np.pi * f * t) + .5 * np.sin(2 * np.pi * f * 2.7 * t)) * np.exp(-t / .005))


def tock(f: float = 1500) -> Array:
    """A lower, longer tick."""
    return tick(f, .05)


def bell(f: float = 880, d: float = 1.4) -> Array:
    """An answer lands. The partials aren't whole multiples: that's what makes it metal."""
    t = times(d)
    parts = ((1, 1, 3), (2.0, .5, 5), (2.76, .35, 7), (5.4, .18, 12))
    return unit(sum(a * np.sin(2 * np.pi * f * r * t) * np.exp(-t * k) for r, a, k in parts) * np.minimum(1, t / .002))


def plink(f: float = 1200, d: float = .4) -> Array:
    """One small event: what ``rain`` is made of."""
    t = times(d)
    return unit((np.sin(2 * np.pi * f * t) + .25 * np.sin(2 * np.pi * 3 * f * t) * np.exp(-t / .03)) * np.exp(-t / .09)
                * np.minimum(1, t / .002))


def pew(f: float = 1500, d: float = .22) -> Array:
    """A particle is emitted."""
    t = times(d)
    return unit(np.sin(phase(f * np.exp(-t * 7) + 300)) * np.exp(-t / .06))


def clank(f: float = 520, d: float = .35) -> Array:
    """Metal on metal."""
    t = times(d)
    parts = ((1, 1, 14), (1.59, .8, 16), (2.31, .7, 22), (3.87, .5, 30))
    return unit(sum(np.sin(2 * np.pi * f * r * t) * np.exp(-t * k) * a for r, a, k in parts))


def thud(d: float = .5, f: float = 85) -> Array:
    """Something heavy lands. A phone plays nothing below about 180 Hz, so its harmonics carry it."""
    t = times(d)
    return unit(band(np.tanh(6 * np.sin(phase(f + 260 * np.exp(-t / .04)))), 110, 1400) * np.exp(-t / .12)
                + .6 * band(RNG.normal(size=len(t)), 250, 2500) * np.exp(-t / .03))


def boom(d: float = 1.6) -> Array:
    """The big one. Once per video."""
    t = times(d)
    return unit(band(np.tanh(8 * np.sin(phase(62 + 260 * np.exp(-t / .07)))), 90, 1200) * np.exp(-t / .4)
                + .7 * band(RNG.normal(size=len(t)), 180, 2200) * np.exp(-t / .2))


def stamp(d: float = .4) -> Array:
    """A number or a word is put down."""
    t = times(d)
    return unit(thud(d, 80) + .9 * band(RNG.normal(size=len(t)), 700, 6000) * np.exp(-t / .018))


def buzz(d: float = .45, f: float = 165) -> Array:
    """Wrong."""
    t = times(d)
    return unit(band(np.sign(np.sin(2 * np.pi * f * t)) + np.sign(np.sin(2 * np.pi * f * 1.06 * t)), 150, 2600)
                * np.minimum(1, t / .01) * np.minimum(1, (d - t) / .05) * ((t < .17) | (t > .22)))


def correct(f: float = 784) -> Array:
    """Right: three bells up."""
    x = np.zeros(int(1.6 * SR))
    for i, r in enumerate((1, 1.335, 2)):
        b = bell(f * r, 1.3)
        k = int(.085 * i * SR)
        x[k:k + len(b)] += b[:len(x) - k]
    return unit(x)


def zap(d: float = .16) -> Array:
    """A spark."""
    t = times(d)
    return unit(band(np.sin(phase(500 + 2200 * RNG.random(len(t)).round())) * np.exp(-t / .045), 500, 7000))


def scan(d: float = 1.3) -> Array:
    """A beam crosses something."""
    t = times(d)
    u = t / d
    return unit((np.sin(phase(240 + 900 * u)) * (.6 + .4 * np.sign(np.sin(2 * np.pi * 26 * t))) * .5
                 + air(d, 600, 3500, .5, .5)) * np.sin(np.pi * u) ** .4)


def shimmer(d: float = 2.0, f: float = 1046) -> Array:
    """Many small bright things at once."""
    x = np.zeros(int((d + 1.5) * SR))
    for _ in range(int(d * 14)):
        b = bell(f * RNG.choice([1, 1.125, 1.25, 1.5, 1.6875, 2, 2.5]), .8) * RNG.uniform(.2, 1)
        k = int(RNG.uniform(0, d) * SR)
        x[k:k + len(b)] += b[:len(x) - k]
    return unit(x)


def scratch(d: float = .35) -> Array:
    """A line is drawn, or struck out."""
    return unit(air(d, 2500, 4500, .5, .4) * (.5 + .5 * np.abs(np.sin(2 * np.pi * 17 * times(d)))))


def whir(d: float = 3.0, f: float = 270, rate: float = 3.0) -> Array:
    """A machine turns, `rate` times a second."""
    t = times(d)
    x = band(RNG.normal(size=len(t)), f * 2, f * 6) + .5 * np.sin(phase(f * (1 + .02 * np.sin(2 * np.pi * rate * t))))
    return unit(x * (.45 + .55 * np.sin(np.pi * rate * t) ** 2) * np.minimum(1, t / .3) * np.minimum(1, (d - t) / .4))


def hum(d: float = 3.0, f: float = 147) -> Array:
    """Current flows."""
    t = times(d)
    parts = ((1, .6), (2, 1), (3, .6), (4, .3), (6, .15))
    return unit(sum(np.sin(2 * np.pi * f * k * t + k) * a for k, a in parts) * (.85 + .15 * np.sin(2 * np.pi * .7 * t))
                * np.minimum(1, t / .5) * np.clip((d - t) / .5, 0, 1))


def rumble(d: float = 2.0) -> Array:
    """Something huge, far off."""
    return unit(band(RNG.normal(size=int(d * SR)), 70, 320) * np.sin(np.pi * times(d) / d) ** .7)


def twist(d: float = 2.0) -> Array:
    """Strain builds: three tones wind upward."""
    t = times(d)
    u = t / d
    tones = sum(np.sin(phase(f * (1 + .8 * u ** 2) * (1 + .012 * np.sin(2 * np.pi * 9 * t)))) for f in (196, 294, 392))
    return unit(band(tones, 150, 3000) * np.sin(np.pi * u) ** .6 + .25 * air(d, 400, 2200, .6, .8))


def stem(path: str | Path, d: float | None = None) -> Array:
    """A sound made elsewhere (one of amanim.cues' computed tones, say): mono, at the mix's rate, peak 1."""
    x, sr = sf.read(path)
    x = x.mean(1) if x.ndim > 1 else x
    x = resample_poly(x, SR, sr) if sr != SR else x
    return unit(x[:int(d * SR)] if d else x)


SOUNDS: dict[str, Callable[..., Array]] = {f.__name__: f for f in (
    stem, whoosh, swipe, hiss, riser, faller, pop, bubble, tick, tock, bell, plink, pew, clank, thud, boom, stamp, buzz,
    correct, zap, scan, shimmer, scratch, whir, hum, rumble, twist)}


class Events:
    """Collects the moments that want a sound, as ``q``, the list ``duck_mix`` takes."""

    def __init__(self, seed: int = 1) -> None:
        self.q: list[Cue] = []
        self.g = np.random.default_rng(seed)

    def add(self, at: float, name: str, db: float, **options: Any) -> None:
        """One sound at `at` seconds, `db` against the voice. Options are the sound's own, plus ``pan`` (-1 to 1)."""
        self.q.append((float(at), name, db, options))

    def rain(self, when: Array, db: float, pitches: Sequence[float], every: int = 1, name: str = "plink",
             d: float = .35) -> None:
        """One small sound per event, at the moment it happens on screen. `when` may hold nan for "never"; `every`
        keeps one event in that many when there are too many to hear. Pitch, level and pan vary a little, so a burst
        sounds like many things and not one thing repeated."""
        g = self.g
        for x in np.sort(when[np.isfinite(when)])[::every]:
            self.add(x, name, db + g.uniform(-3, 1), f=float(g.choice(pitches)) * float(g.uniform(.995, 1.005)), d=d,
                     pan=float(g.uniform(-.7, .7)))

    def clock(self, reading: Callable[[Array], Array], t0: float, t1: float, db: float = -17,
              lo: float = 1e-7) -> Callable[[Array], Array]:
        """Tick each time ``reading(video time)`` doubles: a clock running through many scales is heard as a steady
        beat. Returns the way back, from a reading to its video time, which is what ``rain`` needs."""
        t = np.linspace(t0, t1, 4000)
        v = np.maximum(reading(t), lo)
        n = np.floor(np.log2(v / lo))
        for x in t[1:][np.diff(n) > 0]:
            self.add(x, "tick", db, f=1500)
        return lambda y: np.interp(y, v, t, left=np.nan, right=np.nan)


# ---------------------------------------------------------------- placing

def put(buf: Array, at: float, x: Array, gain: float = 1.0, pan: float = 0.0) -> None:
    """Add `x` to the stereo `buf` at `at` seconds, at equal power wherever it's panned."""
    i = int(at * SR)
    if i >= len(buf) or i + len(x) <= 0:
        return
    if i < 0:
        x, i = x[-i:], 0
    x = x[:len(buf) - i]
    if x.ndim == 1:
        a = (pan + 1) * np.pi / 4
        x = np.stack([x * np.cos(a), x * np.sin(a)], 1) * 1.414
    buf[i:i + len(x)] += gain * x


def curve(points: Iterable[tuple[float, float]], n: int) -> Array:
    """A level at every sample, straight between (time, level) points."""
    pts = sorted(points)
    return np.interp(np.arange(n) / SR, [p[0] for p in pts], [p[1] for p in pts])


def reverb(x: Array, wet: float = .15, d: float = 1.1, tail: float = .22) -> Array:
    """The stereo `x` in a room: convolved with decaying noise, different in each ear (its own fixed seed)."""
    g = np.random.default_rng(3)
    t = times(d)
    ir = np.stack([band(g.normal(size=len(t)), 250, 5000) * np.exp(-t / tail) for _ in (0, 1)], 1)
    ir /= np.sqrt((ir ** 2).sum(0))
    return x + wet * np.stack([fftconvolve(x[:, j], ir[:, j])[:len(x)] for j in (0, 1)], 1)


# ---------------------------------------------------------------- music

def note_pad(m: float, d: float) -> Array:
    """A bright held note, stereo."""
    t = times(d + .8)
    env = np.minimum(1, t / .5) * np.minimum(1, (d + .8 - t) / .8)
    out = []
    for side in (-1, 1):
        x: Any = 0
        for cents in (-6, 5):
            f = hz(m) * 2 ** ((cents + 2 * side) / 1200)
            x = x + sum(np.sin(2 * np.pi * f * k * t + k * side + cents) / k ** 1.7 for k in range(1, 8) if f * k < 5000)
        out.append(x * env)
    return np.stack(out, 1)


def note_warm(m: float, d: float, att: float = 2.0, rel: float = 2.5, bright: float = .35) -> Array:
    """A soft held note: a few detuned sines with weak overtones, slow in and slow out."""
    t = times(d)
    env = np.minimum(1, t / att) ** 2 * np.minimum(1, np.maximum(0, d - t) / rel) ** 2
    out = []
    for side in (-1, 1):
        x: Any = 0
        for cents in (-7, 0, 6):
            f = hz(m) * 2 ** ((cents + 3 * side) / 1200)
            ph = RNG.uniform(0, 2 * np.pi)
            x = x + np.sin(2 * np.pi * f * t + ph) + bright * np.sin(4 * np.pi * f * t + 2 * ph) \
                + bright ** 2 * .5 * np.sin(6 * np.pi * f * t + ph)
        out.append(x * env)
    return np.stack(out, 1)


def note_pluck(m: float, kind: str) -> Array:
    """A short note: ``kalimba``, ``glass``, or anything else for a filtered synth pulse."""
    f = hz(m)
    if kind == "kalimba":
        t = times(.7)
        x = (np.sin(2 * np.pi * f * t) + .3 * np.sin(2 * np.pi * 5.4 * f * t) * np.exp(-t / .03)) * np.exp(-t / .18)
    elif kind == "glass":
        t = times(1.6)
        x = (np.sin(2 * np.pi * f * t) + .4 * np.sin(2 * np.pi * 2.01 * f * t)
             + .15 * np.sin(2 * np.pi * 4.1 * f * t)) * np.exp(-t / .5)
    else:
        t = times(.35)
        x = sum(np.sin(2 * np.pi * f * k * t) / k * np.exp(-t * (6 + 5 * k)) for k in range(1, 9) if f * k < 9000)
    return x * np.minimum(1, t / .003)


def score(spec: dict[str, Any], total: float) -> Array:
    """The music, stereo, `total` seconds long: see the module docstring for `spec`. ``balance`` in it replaces the
    layers' levels."""
    if spec.get("style") == "ambient":
        return ambient(spec, total)
    n = round(total * SR)
    beat = 60 / spec["bpm"]
    bar = 4 * beat
    lay = {k: np.zeros((n, 2)) for k in ("pad", "arp", "bass", "drums")}
    pattern = spec.get("pattern", [0, 1, 2, 3, 2, 1, 3, 2])
    step = bar / len(pattern)
    for b in range(int(total / bar) + 1):
        ch = spec["chords"][b % len(spec["chords"])]
        for m in ch[1:]:
            put(lay["pad"], b * bar, note_pad(m, bar), .25)
        for i, k in enumerate(pattern):
            if k is None:
                continue
            up = sorted(ch[1:]) + [x + 12 for x in sorted(ch[1:])]
            put(lay["arp"], b * bar + i * step, note_pluck(up[k % len(up)] + 12, spec.get("arp", "pulse")),
                .5 + .2 * (i % 4 == 0), .45 * np.sin(1.7 * (b * len(pattern) + i)))
        for i in range(4):
            t = times(beat * .9)
            f = hz(ch[0])
            if spec.get("bass", (0, 2)) and i in spec.get("bass", (0, 2)):
                put(lay["bass"], b * bar + i * beat, np.tanh(1.6 * (np.sin(2 * np.pi * f * t) + .5 * np.sin(4 * np.pi * f * t)))
                    * np.exp(-t / .35) * np.minimum(1, t / .008), .6)
            k = times(.22)
            if i in spec.get("kick", (0, 2)):
                put(lay["drums"], b * bar + i * beat, np.sin(phase(48 + 120 * np.exp(-k / .025))) * np.exp(-k / .08), .8)
            if i in spec.get("snap", (1, 3)):
                put(lay["drums"], b * bar + i * beat, band(RNG.normal(size=len(k)), 1200, 6000) * np.exp(-k / .03), .25)
            for h in (0, .5):
                put(lay["drums"], b * bar + (i + h) * beat, band(RNG.normal(size=2400), 6000) * np.exp(-times(.05) / .012),
                    .22 if h else .12, .3)
    out = _balanced(lay, spec, BEAT_BALANCE, n)
    out = reverb(out, .16)
    return out * curve([(0, 0), (.4, 1), (total - 1.1, 1), (total - .05, 0)], n)[:, None]


def ambient(spec: dict[str, Any], total: float) -> Array:
    """Held chords in the low-middle, a drone under them, a band of wind, and an optional slow heartbeat (``pulse``,
    beats a minute). No plucks and no hats: above ~1.5 kHz is left to the effects and the voice."""
    n = round(total * SR)
    t_all = np.arange(n) / SR
    chord_s = spec.get("chord_s", 6.0)
    lay = {k: np.zeros((n, 2)) for k in ("pad", "drone", "air", "pulse")}
    for j in range(int(total / chord_s) + 1):
        ch = spec["chords"][j % len(spec["chords"])]
        at = j * chord_s - 1.5
        for m in ch[1:]:
            while m > 64:                                          # keep the chord low: under the effects
                m -= 12
            while m < 48:
                m += 12
            put(lay["pad"], at, note_warm(m, chord_s + 3.5, 2.2, 2.6, spec.get("bright", .3)), .3)
        r = ch[0]
        while r > 43:
            r -= 12
        while r < 31:
            r += 12
        put(lay["drone"], at, note_warm(r, chord_s + 3.5, 2.5, 3.0, .15), .5)
    for k in (0, 1):                                               # wind: a slowly moving band of noise
        g = np.random.default_rng(40 + k)
        lay["air"][:, k] = band(g.normal(size=n), 220, 900) * (.6 + .4 * np.sin(2 * np.pi * t_all / 9.0 + 2 * k)) \
            * (.7 + .3 * np.sin(2 * np.pi * t_all / 3.7 + k))
    if spec.get("pulse"):                                          # a soft low heartbeat, felt more than heard
        beat = 60 / spec["pulse"]
        k = times(.5)
        thump = band(np.sin(phase(42 + 30 * np.exp(-k / .05))) * np.exp(-k / .16), hi=180)
        for i, t0 in enumerate(np.arange(0, total, beat)):
            put(lay["pulse"], t0, thump, 1 if i % 2 == 0 else .6)
    sway = 1 + .18 * np.sin(2 * np.pi * t_all / spec.get("sway_s", 7.0))       # the chords breathe
    lay["pad"] = band(lay["pad"], hi=spec.get("cutoff", 1400)) * sway[:, None]
    out = _balanced(lay, spec, AMBIENT_BALANCE, n)
    out = reverb(out, .45, 3.5, .9)
    return out * curve([(0, 0), (.6, 1), (total - 1.6, 1), (total - .05, 0)], n)[:, None]


def _balanced(lay: dict[str, Array], spec: dict[str, Any], balance: dict[str, float], n: int) -> Array:
    """The layers at equal RMS, times their balance, times each one's own level curve (silent if it has none)."""
    balance = {**balance, **spec.get("balance", {})}
    out = np.zeros((n, 2))
    for k, x in lay.items():
        r = np.sqrt((x ** 2).mean()) + 1e-9
        out += x / r * balance[k] * curve(spec["layers"].get(k, [(0, 0)]), n)[:, None]
    return out


# ---------------------------------------------------------------- the mix

def effects(cues: Iterable[Cue], n: int, ref: float = VOICE_RMS, wet: float = .10) -> Array:
    """Every cue's sound placed on a stereo track of `n` samples, in one room."""
    fx = np.zeros((n, 2))
    for t, name, db, *opt in cues:
        o = dict(opt[0]) if opt else {}
        pan = o.pop("pan", 0)
        put(fx, t, SOUNDS[name](**o), ref * 10 ** (db / 20), pan)
    return reverb(fx, wet)


def scene_cues(rows: Iterable[dict[str, Any]], seed: int = 1) -> list[Cue]:
    """The ``<PREFIX>-SOUND`` rows a scene logged (``self.sound``, ``self.rain``), as cues."""
    ev = Events(seed)
    for r in rows:
        if "rain" in r:
            ev.rain(np.array(r["rain"], dtype=float), r["db"], r["pitches"], r.get("every", 1), r.get("name", "plink"))
        else:
            ev.add(r["t"], r["name"], r["db"], **r.get("options", {}))
    return ev.q


def scene_stems(rows: Sequence[dict[str, Any]], music: dict[str, Any] | None, duration: float,
                seed: int = 0) -> dict[str, Array]:
    """``{"fx", "music"}``: a scene's own sounds as stereo stems `duration` long, at their levels against a voice at
    VOICE_RMS. Not ducked: that's the mix's job, and it needs to know when someone's talking."""
    reseed(seed)
    n = round(duration * SR)
    out: dict[str, Array] = {}
    if rows:
        out["fx"] = effects(scene_cues(rows), n)
    if music:
        m = score(music["spec"], duration)
        out["music"] = m / max(np.sqrt((m ** 2).mean()), 1e-9) * VOICE_RMS * 10 ** (music["db"] / 20)
    return out


def talking(lines: Iterable[tuple[float, float]], n: int) -> Array:
    """1 while someone's talking, 0 while nobody is."""
    talk = np.zeros(n)
    for start, end in lines:
        talk[int(start * SR):int(end * SR)] = 1
    return talk


def duck_mix(voice: Array, lines: Iterable[tuple[float, float]], cues: Iterable[Cue] = (),
             music: dict[str, Any] | None = None, music_db: float = -15.0, duck_db: float = -7.0,
             fx_duck_db: float = -6.0, beds: Sequence[Array] = ()) -> Array:
    """The voice (mono, at SR) with effects and music under it, stereo. `lines` are the (start, end) seconds someone
    is talking. `music_db` is the music against the voice, and `duck_db` how much further it dips while they talk;
    it goes down over about 0.2 s and comes up again, so it never pumps between words. `beds` are stems made already
    (amanim.cues' tones and cue stems, mono or stereo), which dip like the effects."""
    v = voice
    n = len(v)
    talk = talking(lines, n)
    ref = np.sqrt((v[talk > 0] ** 2).mean()) if talk.any() else VOICE_RMS
    k = np.arange(0, n, 480)
    soft = np.interp(np.arange(n), k, np.convolve(np.pad(talk[k], 15, "edge"), np.hanning(31) / np.hanning(31).sum(),
                                                  "valid")[:len(k)])
    fx = effects(cues, n, ref)
    out = np.stack([v, v], 1) + fx * (10 ** (fx_duck_db * soft / 20))[:, None]
    for x in beds:
        x = x[:n] if x.ndim == 2 else np.stack([x[:n]] * 2, 1)
        out[:len(x)] += x * (ref / VOICE_RMS) * (10 ** (fx_duck_db * soft[:len(x)] / 20))[:, None]
    if music:
        m = score(music, n / SR)
        loud = np.sqrt((m ** 2).mean())
        out += m / loud * ref * (10 ** ((music_db + duck_db * soft) / 20))[:, None]
    return out


def master(x: Array, path: str | Path, lufs: float = -14.0, premix: str | Path | None = None) -> Path:
    """Write `x` at `lufs` (-14: what YouTube, TikTok and Instagram play at). One fixed gain, then a limiter for the
    few peaks, so nothing pumps. `premix` is where the untouched mix goes, if you want to keep it. Needs ffmpeg."""
    path = Path(path)
    pre = Path(premix) if premix else path.with_suffix(".premix.wav")
    sf.write(pre, x / max(1, np.abs(x).max()), SR, subtype="FLOAT")
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(pre), "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True, check=False)
    found = re.findall(r"I:\s+(-[\d.]+) LUFS", r.stderr)
    if not found:
        raise RuntimeError(f"ffmpeg couldn't measure {pre}:\n{r.stderr[-500:]}")
    gain = lufs - float(found[-1]) + .4
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-i", str(pre), "-af",
                    f"volume={gain:.2f}dB,alimiter=limit=0.82:attack=3:release=60:level=false", "-ar", str(SR),
                    str(path)], check=True)
    if premix is None:
        pre.unlink()
    return path
