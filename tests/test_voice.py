"""Laying a recorded voiceover on its markers: finding each line, cutting only in pauses, and the real captions."""

import numpy as np
import pytest

from amanim.voice import (Span, PAD, captions, find_lines, lay, listen, loud_cuts, match, noises, read_lines, report,
                          spoken, write_lines)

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


def test_cosine_is_heard_as_a_word() -> None:
    assert spoken("λ₀ cos θ") == spoken("Lambda naught cosine theta.")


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


def test_two_lines_in_one_breath_are_cut_in_the_quiet_between_them() -> None:
    """The word times meet at 3.0, but the second line is already sounding by then: the quiet is 2.91 to 2.97."""
    x = np.zeros(8 * SR)
    x[round(1.0 * SR): round(2.91 * SR)] = 0.3
    x[round(2.97 * SR): round(5.0 * SR)] = 0.3
    was = [Span("Take a ring of charge.", start=1.0, end=3.0, cut_in=0.75, cut_out=3.0, pause=0.0),
           Span("Cut it into small pieces.", start=3.0, end=5.0, cut_in=3.0, cut_out=5.25)]
    a, b = listen(x, was, SR)
    assert a.cut_out == b.cut_in == a.end == b.start == pytest.approx(2.94, abs=0.011)
    assert a.pause == 0.0


def test_no_sound_of_any_line_is_lost() -> None:
    sound = np.zeros(20 * SR)
    for w in WORDS:
        sound[round((w["start"] - 0.09) * SR): round((w["end"] + 0.09) * SR)] = 0.5      # longer than its times say
    out = lay(sound, find_lines(CUES, WORDS, 15.0), 15.0, SR)
    assert len(out) == 15 * SR
    assert np.sum(out > 0.4) == np.sum(sound > 0.4)
    for at in (0.5, 5.0, 10.0):
        assert np.flatnonzero(out > 0.4)[np.flatnonzero(out > 0.4) >= (at - 0.1) * SR][0] == round((at - 0.09) * SR)


def test_a_long_pause_keeps_the_sound_of_the_room() -> None:
    words = take((1.0, "Take a ring of charge."), (6.0, "Add up every piece."))
    cues = [say(0.5, "Take a ring of charge."), say(5.5, "Add up every piece.")]
    out = lay(np.full(10 * SR, 0.01), find_lines(cues, words, 8.0), 8.0, SR)       # a take that's all room tone
    assert out[round(0.5 * SR): round(6.0 * SR)].min() > 0.0099                    # and no hole between the lines


def test_a_cough_in_a_pause_is_reported() -> None:
    words = take((1.0, "Take a ring of charge."), (6.0, "Add up every piece."))
    lines = find_lines([say(0.5, "Take a ring of charge."), say(5.5, "Add up every piece.")], words, 8.0)
    sound = np.full(10 * SR, 0.001)
    for w in words:
        sound[round(w["start"] * SR): round(w["end"] * SR)] = 0.5
    assert noises(sound, lines, SR) == []
    sound[round(4.5 * SR): round(4.7 * SR)] = 0.3
    (line, at), = noises(sound, lines, SR)
    assert line is lines[0] and at == pytest.approx(4.5, abs=0.02)


def test_a_cut_that_lands_on_sound_is_caught() -> None:
    sound = np.zeros(20 * SR)
    for w in WORDS:
        sound[round(w["start"] * SR): round(w["end"] * SR)] = 0.5
    lines = find_lines(CUES, WORDS, 15.0)
    assert loud_cuts(sound, lines, SR) == []
    sound[round(4.5 * SR): 5 * SR] = 0.5                     # the second line really starts half a second sooner
    assert loud_cuts(sound, lines, SR) == [lines[1]]


def test_a_word_placed_after_the_pause_is_still_kept() -> None:
    # Really: "watch E z" until 3.6 s, then a pause, then "before the tube" from 6 s. The words file puts "z" at 6 s.
    x = np.random.default_rng(0).normal(size=10 * SR) * 0.001                  # a quiet room
    t = np.arange(len(x)) / SR
    x += 0.2 * np.sin(2 * np.pi * 90 * t) * (((t > 1) & (t < 3.6)) | ((t > 6) & (t < 8)))
    words = [{"text": w, "start": a, "end": a + 0.4} for w, a in
             (("let's", 1.0), ("move", 1.5), ("p", 2.0), ("and", 2.3), ("watch", 2.7), ("z", 6.0), ("the", 6.5),
              ("tube", 7.0), ("all", 7.5))]
    was = match(["Let's move P and watch z.", "Before the tube, all."], words)
    assert was[0].end == pytest.approx(3.1) and was[0].cut_out < 3.5           # the words alone would clip it
    now = listen(x, was, SR)
    assert now[0].end == pytest.approx(3.6, abs=0.03) and now[0].cut_out > 3.6
    assert now[1].start == pytest.approx(6.0, abs=0.03) and now[1].cut_in >= now[0].cut_out


def test_listening_changes_nothing_when_the_words_were_right_and_stops_in_noise() -> None:
    t = np.arange(16 * SR) / SR
    x = np.zeros(len(t))
    for w in WORDS:
        x[(t >= w["start"]) & (t < w["end"])] = 0.2
    was = match([c["label"] for c in CUES], WORDS)
    for a, b in zip(was, listen(x, was, SR), strict=True):
        assert (b.start, b.end, b.cut_in, b.cut_out) == pytest.approx((a.start, a.end, a.cut_in, a.cut_out), abs=0.011)
    for a, b in zip(was, listen(np.full(len(t), 0.2), was, SR), strict=True):     # no quiet anywhere: the words decide
        assert b.start <= a.start and b.end >= a.end and b.end - a.end <= 1.5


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


def test_a_line_read_twice_keeps_the_last_whole_try_and_says_so() -> None:
    words = take((1.0, "Take a ring of charge."), (4.0, "Add up every no wait sorry again"),
                 (8.0, "Add up every piece."))
    lines = find_lines([CUES[0], CUES[2]], words, 15.0)
    assert [ln.start for ln in lines] == [1.0, 8.0]
    assert any(row.startswith("RETAKE") for row in report(lines, 60))


def test_a_failed_try_never_ends_up_on_the_line_before() -> None:
    words = take((1.0, "Take a ring of charge."), (4.0, "Add up every every single uh hang on"),
                 (8.0, "Add up every piece."))
    first = find_lines([CUES[0], CUES[2]], words, 15.0)[0]
    assert first.end == pytest.approx(1.0 + 1.9)


def test_a_misheard_phrase_is_not_mistaken_for_a_failed_try() -> None:
    """The worst failure is cutting a real word. "λ₀ y² dy" comes back as nonsense, with more words than the script."""
    words = take((1.0, "One piece"), (2.0, "lamb done ought why squared the why oh"), (6.0, "is a point charge."))
    line = find_lines([CUES[1]], words, 15.0)[0]
    assert (line.start, line.end) == (1.0, pytest.approx(7.5))


def test_the_lines_file_round_trips_and_can_be_written_by_hand(tmp_path) -> None:
    spans = match([c["label"] for c in CUES], WORDS)
    write_lines(tmp_path / "a.json", spans, "take.wav")
    assert read_lines(tmp_path / "a.json") == spans
    (tmp_path / "b.json").write_text('{"lines": [{"text": "Hi.", "start": 1.0, "end": 2.5}, {"text": "Not said."}]}')
    hi, no = read_lines(tmp_path / "b.json")
    assert (hi.cut_in, hi.cut_out, no.start) == (1.0, 2.5, None)


def test_captions_keep_the_scripts_spelling_at_the_voices_times() -> None:
    srt = captions(find_lines(CUES, WORDS, 15.0), 15.0)
    assert "00:00:05,000 --> 00:00:09,700\nOne piece, λ₀ y² dy, is a point charge." in srt


def test_a_pause_inside_a_line_holds_back_the_caption_after_it() -> None:
    words = take((1.0, "Listen."), (5.0, "Every sound is one atom."))            # one line, with 3 s of silence in it
    srt = captions(find_lines([say(0.0, "Listen. Every sound is one atom.")], words, 8.0), 8.0)
    assert "00:00:04,000 --> " in srt.split("Listen.")[1]


def test_nothing_heard_at_all() -> None:
    lines = find_lines(CUES, [], 15.0)
    assert all(ln.start is None for ln in lines) and len(report(lines, 60)) == 3
    assert captions(lines, 15.0) == "" and not lay(np.ones(SR), lines, 1.0, SR).any()
