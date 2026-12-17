"""The Resolve kit: reading a render's lines, the marker EDL, the voiceover script, captions and chapters."""

from pathlib import Path

from amanim.cues import (caption_parts, breaths, chapters, marker_edl, read_log, reading, say_as, script, srt, timecode,
                         write_kit)

LOG = """\
Manim Community v0.21.0
VID-CUE {"t": 0.0, "kind": "say", "label": "Take a ring of charge.", "strength": 1.0}
VID-CUE {"t": 2.0, "kind": "section", "label": "one piece", "strength": 1.0}
VID-CUE {"t": 2.0, "kind": "say", "label": "Cut out one small piece, $dq$. It is nearly a point charge.", "strength": 1.0}
VID-CUE {"t": 5.0, "kind": "edit", "label": "punch in", "strength": 1.0}
MN-CUE {"t": 9.0, "kind": "hit", "label": "someone else's", "strength": 1.0}
VID-TONE-TRACK {"name": "field", "base_hz": 220.0, "voice": "tone"}
VID-TONE ["field", 0.0, 1.0, 0.5]
VID-TONE ["field", 1.0, 1.5, 0.5]
not a cue line
"""


def test_read_log_keeps_one_prefix_and_its_tone_track() -> None:
    meta = read_log(LOG, prefix="VID")
    assert [c["kind"] for c in meta["cues"]] == ["say", "section", "say", "edit"]
    assert meta["tones"]["field"]["base_hz"] == 220.0 and len(meta["tones"]["field"]["samples"]) == 2
    assert len(read_log(LOG)["cues"]) == 5


def test_timecodes_start_at_resolves_hour_one() -> None:
    assert timecode(0, 60) == "01:00:00:00" and timecode(61.5, 60) == "01:01:01:30"


def test_the_script_flags_a_line_the_picture_has_no_room_for() -> None:
    cues = read_log(LOG, prefix="VID")["cues"]
    md = script("Ring", cues, duration=6.0, fps=60)
    assert "## one piece" in md and "`01:00:02:00`" in md
    tight = [{"t": 0.0, "kind": "say", "label": " ".join(["word"] * 30)}, {"t": 2.0, "kind": "section", "label": "x"}]
    assert "long: needs" in script("T", tight, duration=3.0)


def test_captions_split_at_sentences_and_lose_their_tex() -> None:
    out = srt(read_log(LOG, prefix="VID")["cues"], duration=6.0)
    assert "00:00:00,000 --> 00:00:02,000" in out and "$" not in out
    assert "Cut out one small piece, dq." in out and "\n4\n" not in out   # three captions: one, then two sentences


def test_chapters_and_the_edl_name_every_section() -> None:
    cues = read_log(LOG, prefix="VID")["cues"]
    assert chapters(cues).splitlines() == ["0:00 Start", "0:02 one piece"]
    edl = marker_edl("Ring", cues, fps=60)
    assert "ResolveColorPink" in edl and "ResolveColorFuchsia" in edl and "|M:one piece" in edl


def test_write_kit_writes_the_whole_kit(tmp_path: Path) -> None:
    meta = read_log(LOG, prefix="VID") | {"duration": 6.0, "title": "Ring"}
    names = sorted(p.name for p in write_kit(meta, tmp_path, "ring", fps=60))
    assert names == ["ring-captions.srt", "ring-chapters.txt", "ring-markers.edl", "ring-read.md", "ring-script.md",
                     "ring-sfx-section.wav", "ring-tone-field.wav"]      # the log's one section cue gets a swell


def test_the_reading_script_says_symbols_as_words_one_breath_a_row() -> None:
    assert say_as("dq equals 1/3 λ₀ L³, or 2π r dr.") == "d q equals one third lambda naught L cubed, or two pi r d r." \
        .replace("two pi", "2 pi")
    assert say_as("N slivers, each like 1/N², dr², R dθ") == "N slivers, each like 1 over N squared, d r squared, R d theta"
    assert say_as("2π times (r + dr), λ₀ cos θ") == "2 pi times r plus d r, lambda naught cosine theta"
    assert say_as("Draw it, then add it. The dots did it.") == "Draw it, then add it. The dots did it."
    assert breaths("Take a ring, cut it, and look at one small piece. Why?") == [
        "Take a ring, cut it,", "and look at one small piece.", "Why?"]
    sheet = reading("Ring", [{"t": 0.0, "kind": "section", "label": "start"}, {"t": 1.0, "kind": "say", "label": "λ dl."}])
    assert "## start" in sheet and "**1.** lambda d l." in sheet


def test_no_caption_is_a_leftover_word() -> None:
    parts = caption_parts("At first it falls fast, because the full voltage pushes hard, and the charge pours out.")
    assert len(parts) == 2 and min(map(len, parts)) > 20 and parts[0].endswith(",")
