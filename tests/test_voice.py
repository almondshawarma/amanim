"""Laying a recorded voiceover on its markers: finding each line, cutting only in pauses, and the real captions."""

import numpy as np
import pytest

from amanim.voice import PAD, captions, find_lines, lay, loud_cuts, report, spoken

SR = 1000     # enough to place things to the millisecond, and quick


def say(t: float, text: str) -> dict:
    return {"t": t, "kind": "say", "label": text}


def take(*phrases: tuple[float, str]) -> list[dict]:
    """Words 0.3 s long, 0.1 s apart, each phrase from its own time."""
    return [{"text": w, "start": t + 0.4 * i, "end": t + 0.4 * i + 0.3}
            for t, phrase in phrases for i, w in enumerate(phrase.split())]


CUES = [say(0.5, "Take a ring of charge."), say(5.0, "One piece, λ₀ y² dy, is a point charge."),
        say(10.0, "Add up every piece.")]
WORDS = take((2.0, "Take a ring of charge."), (5.0, "One piece, landon not why squared d why, is a point charge."),
             (12.0, "Add up every piece."))


def test_symbols_are_matched_as_they_are_said() -> None:
    assert spoken("λ₀ y², Gauss’s $d\\theta$") == ["lambda", "naught", "y", "squared", "gauss's", "d", "theta"]


def test_each_line_lands_on_its_marker() -> None:
    lines = find_lines(CUES, WORDS, 15.0)
    assert [ln.start for ln in lines] == [2.0, 5.0, 12.0]
    assert [ln.at for ln in lines] == [0.5, 5.0, 10.0]
    assert report(lines, 60) == []


def test_misheard_words_at_the_edge_of_a_line_stay_with_it() -> None:
    cues = [say(0, "Cut the ring into pieces."), say(5, "λ dl is one piece of charge.")]
    words = take((1.0, "Cut the ring into peace is."), (6.0, "Lamb the deal is one piece of charge."))
    lines = find_lines(cues, words, 12.0)
    assert lines[0].end == pytest.approx(1.0 + 5 * 0.4 + 0.3)
    assert lines[1].start == 6.0


def test_talk_before_and_after_the_script_is_left_out() -> None:
    words = take((0.2, "Okay take two."), (3.0, "Take a ring of charge."), (9.0, "Cool that was good."))
    line = find_lines(CUES[:1], words, 15.0)[0]
    assert (line.start, line.end) == (3.0, pytest.approx(4.9))


def test_an_um_that_opens_the_take_is_kept() -> None:
    line = find_lines(CUES[:1], take((1.0, "Um take a ring of charge.")), 15.0)[0]
    assert line.start == 1.0


def test_no_sound_of_any_line_is_lost() -> None:
    sound = np.zeros(20 * SR)
    for w in WORDS:
        sound[round((w["start"] - 0.09) * SR): round((w["end"] + 0.09) * SR)] = 0.5      # longer than its times say
    out = lay(sound, find_lines(CUES, WORDS, 15.0), 15.0, SR)
    assert len(out) == 15 * SR
    assert np.sum(out > 0.4) == np.sum(sound > 0.4)
    for at in (0.5, 5.0, 10.0):
        assert np.flatnonzero(out > 0.4)[np.flatnonzero(out > 0.4) >= (at - 0.1) * SR][0] == round((at - 0.09) * SR)


def test_a_cut_that_lands_on_sound_is_caught() -> None:
    sound = np.zeros(20 * SR)
    for w in WORDS:
        sound[round(w["start"] * SR): round(w["end"] * SR)] = 0.5
    lines = find_lines(CUES, WORDS, 15.0)
    assert loud_cuts(sound, lines, SR) == []
    sound[round(4.5 * SR): 5 * SR] = 0.5                     # the second line really starts half a second sooner
    assert loud_cuts(sound, lines, SR) == [lines[1]]


def test_a_cut_never_passes_the_middle_of_a_pause() -> None:
    words = take((1.0, "Take a ring of charge."), (3.0, "Add up every piece."))     # 0.1 s apart
    a, b = find_lines([CUES[0], CUES[2]], words, 15.0)
    assert a.cut_out == pytest.approx(2.95) and b.cut_in == pytest.approx(2.95)
    assert a.start - a.cut_in == pytest.approx(PAD)


def test_a_long_line_pushes_the_next_one_instead_of_talking_over_it() -> None:
    cues = [say(0.0, "Take a ring of charge."), say(1.0, "Add up every piece.")]
    lines = find_lines(cues, take((1.0, "Take a ring of charge."), (5.0, "Add up every piece.")), 10.0)
    assert lines[1].at > lines[0].at + lines[0].end - lines[0].start
    rows = report(lines, 60)
    assert rows[0].startswith("TOO LONG") and rows[1].startswith("LATE")


def test_a_voice_that_outlasts_the_video_is_not_cut_off() -> None:
    lines = find_lines([say(1.0, "Take a ring of charge.")], take((1.0, "Take a ring of charge.")), 2.0)
    assert len(lay(np.ones(5 * SR), lines, 2.0, SR)) > 2.8 * SR


def test_a_skipped_line_is_reported_and_the_rest_still_land() -> None:
    lines = find_lines(CUES, [w for w in WORDS if not 5 <= w["start"] < 12], 15.0)
    assert [ln.start for ln in lines] == [2.0, None, 12.0]
    assert "NOT HEARD  01:00:05:00" in report(lines, 60)[0]


def test_a_failed_first_try_is_dropped() -> None:
    words = take((1.0, "Add up add up every"), (5.0, "Add up every piece."))
    assert find_lines(CUES[2:], words, 15.0)[0].start == 5.0


def test_a_restart_between_lines_is_reported() -> None:
    words = take((1.0, "Take a ring of charge."), (4.0, "Add up every no wait sorry again"),
                 (8.0, "Add up every piece."))
    assert any(row.startswith("EXTRA") for row in report(find_lines([CUES[0], CUES[2]], words, 15.0), 60))


def test_captions_keep_the_scripts_spelling_at_the_voices_times() -> None:
    srt = captions(find_lines(CUES, WORDS, 15.0), 15.0)
    assert "00:00:05,000 --> 00:00:09,700\nOne piece, λ₀ y² dy, is a point charge." in srt


def test_nothing_heard_at_all() -> None:
    lines = find_lines(CUES, [], 15.0)
    assert all(ln.start is None for ln in lines) and len(report(lines, 60)) == 3
    assert captions(lines, 15.0) == "" and not lay(np.ones(SR), lines, 1.0, SR).any()
