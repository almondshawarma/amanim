"""The cue stems: the same every time, never louder than the ceiling, and each sound starting on its cue."""

from pathlib import Path

import numpy as np

from amanim.cues import write_wav
from amanim.sfx import CEILING_DBFS, KNEE, cue_stems, dbfs, hit, limit

SR = 48000
CUES = [
    {"t": 0.5, "kind": "reveal", "label": "a", "strength": 1.0},
    {"t": 1.0, "kind": "section", "label": "two", "strength": 1.0},
    {"t": 2.0, "kind": "hit", "label": "small", "strength": 0.2},
    {"t": 3.0, "kind": "absorb", "label": "big", "strength": 1.0},
    {"t": 3.02, "kind": "hit", "label": "pile-up", "strength": 1.0},     # stacked on the last: the limiter's job
    {"t": 4.0, "kind": "say", "label": "no sound for words", "strength": 1.0},
    {"t": 99.0, "kind": "reveal", "label": "past the end", "strength": 1.0},
]


def onsets(x: np.ndarray, floor: float = 1e-6) -> list[int]:
    """The first sample of each burst of sound: nonzero after at least 50 ms of silence."""
    loud = np.abs(x) > floor
    starts, quiet = [], 10**9
    for i, on in enumerate(loud):
        if on and quiet >= int(0.05 * SR):
            starts.append(i)
        quiet = 0 if on else quiet + 1
    return starts


def test_the_stems_are_deterministic_to_the_byte(tmp_path: Path) -> None:
    a, b = cue_stems(CUES, 6.0), cue_stems(CUES, 6.0)
    assert a.keys() == b.keys() == {"reveal", "section", "hit"}
    for k in a:
        write_wav(tmp_path / f"a-{k}.wav", a[k])
        write_wav(tmp_path / f"b-{k}.wav", b[k])
        assert (tmp_path / f"a-{k}.wav").read_bytes() == (tmp_path / f"b-{k}.wav").read_bytes()


def test_nothing_passes_the_ceiling_even_when_cues_stack() -> None:
    ceiling = dbfs(CEILING_DBFS)
    stems = cue_stems(CUES, 6.0)
    for x in stems.values():
        assert len(x) == 6 * SR
        assert float(np.max(np.abs(x))) < ceiling
    # The stacked hits really did need limiting: unlimited, they'd add past the ceiling.
    assert float(np.max(np.abs(hit(1.0)))) * 1.5 > ceiling
    # And a single cue is left alone: below the knee the limiter is the identity.
    small = hit(0.2)
    assert float(np.max(np.abs(small))) < KNEE * ceiling
    assert np.array_equal(limit(small), small)


def test_each_sound_starts_on_its_cue() -> None:
    stems = cue_stems(CUES, 6.0)
    tolerance = int(0.001 * SR)            # within a millisecond: the envelopes start at exactly zero
    assert all(abs(a - b) <= tolerance for a, b in zip(onsets(stems["reveal"]), [round(0.5 * SR)], strict=True))
    assert all(abs(a - b) <= tolerance for a, b in zip(onsets(stems["section"]), [round(1.0 * SR)], strict=True))
    # The two stacked hits at 3.0 and 3.02 s read as one burst; the small one at 2.0 s is its own.
    hits = onsets(stems["hit"])
    assert len(hits) == 2 and abs(hits[0] - 2 * SR) <= tolerance and abs(hits[1] - 3 * SR) <= tolerance
    # Silent before its first cue.
    assert not np.any(stems["hit"][: 2 * SR])


def test_strength_sizes_a_hit_in_loudness_and_length() -> None:
    soft, hard = hit(0.1), hit(1.0)
    assert np.max(np.abs(hard)) > 3 * np.max(np.abs(soft))
    assert len(hard) > 2 * len(soft)
