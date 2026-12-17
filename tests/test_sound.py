"""The sound engine: every effect is a clean sound, a mix repeats to the sample, and it gets out of the voice's way."""

import inspect
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("scipy")
pytest.importorskip("soundfile")

from amanim import sound
from amanim.cues import read_log, write_kit

BEAT = {"bpm": 120, "chords": [[38, 62, 66, 69], [43, 62, 67, 71]],
        "layers": {"pad": [(0, 1)], "arp": [(0, 1)], "bass": [(0, 1)], "drums": [(0, 1)]}}
AMBIENT = {"style": "ambient", "chords": [[38, 62, 66, 69]], "pulse": 50, "layers": {"pad": [(0, 1)], "air": [(0, 1)]}}


def rms(x: np.ndarray) -> float:
    return float(np.sqrt((x ** 2).mean()))


@pytest.mark.parametrize("name", [n for n in sound.SOUNDS if n != "stem"])
def test_every_effect_is_finite_mono_and_peaks_at_one(name: str) -> None:
    sound.reseed(0)
    x = sound.SOUNDS[name]()
    assert x.ndim == 1 and np.isfinite(x).all()
    assert np.abs(x).max() == pytest.approx(1.0)
    assert inspect.getdoc(sound.SOUNDS[name])                     # the palette explains itself


@pytest.mark.parametrize("spec", [BEAT, AMBIENT])
def test_a_score_repeats_to_the_sample_from_one_seed_and_fades_at_both_ends(spec: dict) -> None:
    sound.reseed(4)
    a = sound.score(spec, 6.0)
    sound.reseed(4)
    b = sound.score(spec, 6.0)
    assert np.array_equal(a, b) and a.shape == (6 * sound.SR, 2)
    assert np.abs(a[0]).max() < 1e-9 and np.abs(a[-1]).max() < 1e-3 and rms(a[2 * sound.SR:4 * sound.SR]) > 0.01


def test_a_layer_with_no_levels_is_silent_and_an_unknown_effect_is_an_error() -> None:
    assert rms(sound.score({**BEAT, "layers": {}}, 2.0)) == 0
    with pytest.raises(KeyError):
        sound.effects([(0.0, "kazoo", -10)], 1000)


def test_rain_lands_one_sound_per_event_and_the_clock_ticks_once_per_doubling() -> None:
    ev = sound.Events(seed=2)
    ev.rain(np.array([3.0, np.nan, 1.0, 2.0]), -20, (880, 1320))
    assert [q[0] for q in ev.q] == [1.0, 2.0, 3.0]                # nan is "never happened"
    ticks = sound.Events()
    back = ticks.clock(lambda t: 2.0 ** t, 0.5, 5.5, lo=1.0)      # 1, 2, 4, ...: it doubles once a second
    assert [q[0] for q in ticks.q] == pytest.approx([1, 2, 3, 4, 5], abs=0.01)
    assert back(8.0) == pytest.approx(3.0, abs=0.01) and np.isnan(back(1e9))


def test_music_and_effects_dip_while_someone_talks_and_the_voice_is_untouched() -> None:
    n = 12 * sound.SR
    t = np.arange(n) / sound.SR
    voice = np.where((t > 4) & (t < 8), 0.2 * np.sin(2 * np.pi * 200 * t), 0.0)
    bed = 0.02 * np.sin(2 * np.pi * 900 * t)
    sound.reseed(0)
    under = sound.duck_mix(voice, [(4, 8)], beds=[bed]) - np.stack([voice, voice], 1)
    quiet, loud = rms(under[5 * sound.SR:7 * sound.SR]), rms(under[1 * sound.SR:3 * sound.SR])
    assert 20 * np.log10(loud / quiet) == pytest.approx(6.0, abs=0.1)
    sound.reseed(0)
    with_music = sound.duck_mix(voice, [(4, 8)], music=AMBIENT) - np.stack([voice, voice], 1)
    ref = rms(voice[(t > 4) & (t < 8)])
    assert 20 * np.log10(rms(with_music) / ref) == pytest.approx(-17, abs=3)        # -15 against the voice, less the dip


def test_put_keeps_what_overlaps_the_track_and_drops_the_rest() -> None:
    buf = np.zeros((100, 2))
    x = np.ones(50)
    sound.put(buf, -25 / sound.SR, x)
    sound.put(buf, 80 / sound.SR, x)
    sound.put(buf, 5.0, x)
    assert (buf[:25, 0] > 0).all() and (buf[25:80] == 0).all() and (buf[80:, 1] > 0).all()


def test_a_scenes_sounds_become_stereo_stems_in_the_kit(tmp_path: Path) -> None:
    log = """VID-CUE {"t": 0.5, "kind": "section", "label": "start", "strength": 1.0}
VID-SOUND {"t": 1.0, "name": "bell", "db": -12.0, "options": {"pan": 0.5}}
VID-SOUND {"rain": [1.5, 2.0], "name": "plink", "db": -20.0, "pitches": [880.0], "every": 1}
VID-MUSIC {"spec": {"style": "ambient", "chords": [[38, 62, 69]], "layers": {"pad": [[0, 1]]}}, "db": -15.0}
"""
    names = {p.name: p for p in write_kit(read_log(log, "VID") | {"duration": 4.0}, tmp_path, "x", sfx=False)}
    assert {"x-fx.wav", "x-music.wav"} <= names.keys()
    import soundfile as sf
    fx, sr = sf.read(names["x-fx.wav"])
    music, _ = sf.read(names["x-music.wav"])
    assert sr == sound.SR and fx.shape == (4 * sr, 2) == music.shape
    assert np.abs(fx[:int(0.99 * sr)]).max() < 1e-6 and np.abs(fx[sr:]).max() > 0.01       # nothing before its moment
    assert 20 * np.log10(rms(music) / sound.VOICE_RMS) == pytest.approx(-15, abs=0.5)
