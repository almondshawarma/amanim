"""The FCPXML timeline: it parses, its clips add up, its markers land on the cues, and its file URLs survive spaces."""

import json
import wave
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname

import pytest

from amanim.cues import make_kit
from amanim.fcpxml import Clip, Stem, file_url, read_sections, timeline

CUES = [
    {"t": 0.0, "kind": "title", "label": "Dealing with dq", "strength": 1.0},
    {"t": 1.25, "kind": "reveal", "label": "the ring", "strength": 1.0},
    {"t": 2.0, "kind": "section", "label": "one piece", "strength": 1.0},     # exactly on the second clip's start
    {"t": 3.5, "kind": "hit", "label": "dq", "strength": 0.4},
    {"t": 5.9, "kind": "say", "label": "Add them all up.", "strength": 1.0},
]


def secs(t: str) -> Fraction:
    """An FCPXML time ("9000/6000s", "0s") as an exact number of seconds."""
    return Fraction(t.removesuffix("s"))


def sections_index(folder: Path, frames: list[int], fps: int = 60) -> Path:
    """A section index the way Manim's --save_sections writes it, with real (empty) files beside it."""
    folder.mkdir(parents=True, exist_ok=True)
    entries = []
    for i, n in enumerate(frames):
        name = f"Ring_{i:04}_part {i}.mp4"
        (folder / name).write_bytes(b"")
        entries.append({"name": f"part {i}", "type": "default.normal", "video": name, "width": 1920, "height": 1080,
                        "nb_frames": str(n), "duration": f"{n / fps:.6f}", "avg_frame_rate": f"{fps}/1",
                        "codec_name": "h264", "pix_fmt": "yuv420p"})
    index = folder / "Ring.json"
    index.write_text(json.dumps(entries), encoding="utf-8")
    return index


def test_sections_are_read_in_order_with_exact_frame_counts(tmp_path: Path) -> None:
    clips = read_sections(sections_index(tmp_path / "sections", [120, 180, 61]))
    assert [c.frames for c in clips] == [120, 180, 61]
    assert [c.name for c in clips] == ["part 0", "part 1", "part 2"]
    assert all(c.fps == 60 and c.path.is_absolute() and c.path.exists() for c in clips)


def test_the_timeline_adds_up_and_its_markers_land_on_the_cues(tmp_path: Path) -> None:
    clips = read_sections(sections_index(tmp_path / "Class 101 Videos" / "sections", [120, 180, 61]))
    stem = Stem(path=tmp_path / "Class 101 Videos" / "ring-tone-field.wav", name="tone-field", samples=6 * 48000)
    root = ET.fromstring(timeline("Ring", clips, CUES, [stem]))

    assert root.tag == "fcpxml" and float(root.get("version", "0")) >= 1.9
    fmt = root.find("resources/format")
    assert fmt is not None and secs(fmt.get("frameDuration", "")) == Fraction(1, 60)
    assert (fmt.get("width"), fmt.get("height")) == ("1920", "1080")

    seq = root.find("library/event/project/sequence")
    assert seq is not None
    tc0 = secs(seq.get("tcStart", ""))
    assert tc0 == 3600                                            # 01:00:00:00
    spine = seq.findall("spine/asset-clip")
    assert len(spine) == 3
    # End to end: each clip starts where the last ended, and the whole is the sum of the sections at 60 fps.
    at = tc0
    for el, clip in zip(spine, clips):
        assert secs(el.get("offset", "")) == at
        assert secs(el.get("duration", "")) == Fraction(clip.frames, 60)
        at += secs(el.get("duration", ""))
    assert secs(seq.get("duration", "")) == at - tc0 == Fraction(120 + 180 + 61, 60)

    # Every cue is one marker, at its own time on the timeline (to the frame).
    found = []
    for el in spine:
        for m in el.findall("marker"):
            found.append(secs(el.get("offset", "")) + secs(m.get("start", "")) - secs(el.get("start", "")) - tc0)
    assert sorted(found) == [Fraction(round(c["t"] * 60), 60) for c in CUES]
    assert spine[1].find("marker") is not None and spine[1].find("marker").get("note") == "section"  # type: ignore[union-attr]

    # The stem hangs under the first clip from the timeline's first frame, on an audio lane.
    audio = spine[0].find("asset-clip")
    assert audio is not None and int(audio.get("lane", "0")) < 0 and secs(audio.get("offset", "")) == 0
    # Connected clips come before markers inside a clip (the DTD's order).
    tags = [child.tag for child in spine[0]]
    assert tags.index("asset-clip") < tags.index("marker")


def test_every_file_reference_is_an_absolute_file_url_that_survives_spaces(tmp_path: Path) -> None:
    folder = tmp_path / "OneDrive" / "Class 101 Videos" / "sections"
    clips = read_sections(sections_index(folder, [60, 60]))
    wav = folder / "a b.wav"
    root = ET.fromstring(timeline("Ring", clips, CUES[:2], [Stem(path=wav, name="ab", samples=48000)]))
    urls = [rep.get("src", "") for rep in root.findall("resources/asset/media-rep")]
    assert len(urls) == 3
    for url in urls:
        assert url.startswith("file:///") and " " not in url and "%20" in url   # a space is %20, never raw
    # Each URL turns back into exactly the file it names (url2pathname undoes Windows' /C:/ form too).
    back = [Path(url2pathname(urlparse(u).path)) for u in urls]
    assert back == [c.path.resolve() for c in clips] + [wav.resolve()]
    assert all(p.is_absolute() for p in back)
    assert file_url(clips[0].path) == clips[0].path.resolve().as_uri()


def test_mixed_frame_rates_are_refused() -> None:
    with pytest.raises(ValueError, match="frame rates"):
        timeline("x", [Clip(Path("a.mp4"), "a", 60, 60), Clip(Path("b.mp4"), "b", 15, 15)])


def test_make_kit_writes_a_timeline_from_the_sections_beside_the_video(tmp_path: Path) -> None:
    video_dir = tmp_path / "media" / "videos" / "ring" / "1080p60"
    sections_index(video_dir / "sections", [120, 240])
    video = video_dir / "Ring.mp4"         # never rendered here, so there's nothing to probe: the sections give length
    log = "\n".join(f"VID-CUE {json.dumps(c)}" for c in CUES)
    written = make_kit(log, tmp_path / "editing dir", "ring", video=video, prefix="VID", fcpxml=True)
    names = {p.name for p in written}
    assert {"ring-timeline.fcpxml", "ring-sfx-reveal.wav", "ring-sfx-section.wav", "ring-sfx-hit.wav"} <= names
    root = ET.parse(tmp_path / "editing dir" / "ring-timeline.fcpxml").getroot()
    lanes = root.findall("library/event/project/sequence/spine/asset-clip/asset-clip")
    assert len(lanes) == 3                                       # one track per sfx stem
    with wave.open(str(tmp_path / "editing dir" / "ring-sfx-hit.wav")) as w:
        assert w.getnframes() == 6 * 48000                          # 360 frames at 60 fps = 6 s, from the sections
