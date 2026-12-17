"""The retime command with a stand-in for Manim: from a take's words to a scene that follows them, and its kit."""

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from amanim import retime, voice
from amanim.cues import read_log, write_wav

OLD = """VID-CUE {"t": 0.0, "kind": "section", "label": "start", "strength": 1.0}
VID-CUE {"t": 1.0, "kind": "say", "label": "Take a ring of charge.", "strength": 1.0}
VID-CUE {"t": 4.0, "kind": "say", "label": "Cut it into small pieces.", "strength": 1.0}
"""


def words(*lines: tuple[str, float, float]) -> list[dict[str, Any]]:
    """Each line's words spread evenly over its time."""
    out = []
    for text, a, b in lines:
        w = text.split()
        for i, x in enumerate(w):
            out.append({"text": x, "start": a + i * (b - a) / len(w), "end": a + (i + 0.9) * (b - a) / len(w),
                        "confidence": 1.0, "speaker": None})
    return out


@pytest.fixture
def take(tmp_path: Path) -> Path:
    sr = 48000
    t = np.arange(12 * sr) / sr
    wav = tmp_path / "take.wav"
    write_wav(wav, 0.2 * np.sin(2 * np.pi * 220 * t) * (((t > 2) & (t < 5)) | ((t > 6) & (t < 11))))
    wav.with_suffix(".words.json").write_text(json.dumps(words(
        ("Take a ring of charge.", 2.0, 5.0), ("Cut it into small pieces.", 6.0, 11.0))), encoding="utf-8")
    (tmp_path / "old.log").write_text(OLD, encoding="utf-8")
    (tmp_path / "scene.py").write_text("", encoding="utf-8")
    return wav


def args(tmp_path: Path, take: Path, *more: str) -> list[str]:
    return [str(tmp_path / "scene.py"), "Ring", "--voice", str(take), "--themes", "light", "--quality", "ql", "--out",
            str(tmp_path / "out"), "--kit", str(tmp_path / "kit"), "--slug", "ring", "--prefix", "VID", *more]


class Manim:
    """Stands in for ``python -m manim``: reads AMANIM_VOICE as a scene would, and writes a log and a small video."""

    def __init__(self, tmp_path: Path) -> None:
        self.out, self.lines = tmp_path / "out", []

    def __call__(self, cmd: Any, **kw: Any) -> Any:
        if "manim" not in [str(c) for c in cmd]:
            return subprocess.run(cmd, **{"check": False, **kw})          # noqa: PLW1510
        spans = voice.read_lines(Path(kw["env"]["AMANIM_VOICE"]))
        self.lines = spans
        t, log = 1.0, ['VID-CUE {"t": 0.0, "kind": "section", "label": "start", "strength": 1.0}']
        for s in spans:
            log.append("VID-CUE " + json.dumps({"t": t, "kind": "say", "label": s.text, "strength": 1.0}))
            t += s.end - s.start + 0.5
        log.append("VID-VOICE [start] the picture runs 1.2 s past the voice (3.0 s): Take a ring")
        media = next(Path(str(c)) for c in cmd if Path(str(c)).name.startswith("media_l"))
        video = media / "videos" / "scene" / "480p15" / "Ring.mp4"
        video.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-nostdin", "-f", "lavfi", "-i",
                        f"color=black:s=64x36:r=15:d={t}", str(video)], check=True)
        text = "\n".join(log) + "\n"
        if hasattr(kw.get("stdout"), "write"):
            try:
                kw["stdout"].write(text)
            except TypeError:
                kw["stdout"].write(text.encode())
        return subprocess.CompletedProcess(cmd, 0, text, "")


def test_check_finds_the_lines_and_renders_nothing(tmp_path: Path, take: Path, capsys: pytest.CaptureFixture) -> None:
    def never(*_: Any, **__: Any) -> Any:
        raise AssertionError("--check must not render")
    assert retime.main(args(tmp_path, take, "--log", str(tmp_path / "old.log"), "--check"), never) == 0
    assert "2 of 2 lines found" in capsys.readouterr().out
    spans = voice.read_lines(tmp_path / "kit" / "ring-lines.json")
    assert [round(s.start, 1) for s in spans] == [2.0, 6.0]


def test_the_scene_gets_the_recordings_times_and_the_kit_gets_the_voice(tmp_path: Path, take: Path,
                                                                        capsys: pytest.CaptureFixture) -> None:
    fake = Manim(tmp_path)
    assert retime.main(args(tmp_path, take, "--log", str(tmp_path / "old.log")), fake) == 0
    out, kit = capsys.readouterr().out, tmp_path / "kit"
    assert fake.lines[1].end - fake.lines[1].start > 4.5          # the second line is said slowly, and the scene knows
    assert "AMANIM_VOICE" not in os.environ                       # and nothing is left behind for the next render
    assert "VID-VOICE [start] the picture runs 1.2 s past" in out
    sound = voice.read_audio(kit / "ring-voice.wav")
    sr = 48000
    log = read_log((tmp_path / "out" / "light-ql.log").read_text(encoding="utf-8"), "VID")
    second = [c["t"] for c in log["cues"] if c["kind"] == "say"][1]
    loud = np.abs(sound) > 0.05
    assert loud[int((second + 0.1) * sr):int((second + 4) * sr)].mean() > 0.5      # the voice is under its picture
    assert "voice" in (kit / "ring-timeline.fcpxml").read_text(encoding="utf-8")
    assert (kit / "ring-preview.mp4").stat().st_size > 1000


def test_a_render_made_elsewhere_gets_the_voice_without_rendering_again(tmp_path: Path, take: Path) -> None:
    """--check here, the render on another computer, --rendered here: the same kit as doing it all in one place."""
    manim = Manim(tmp_path)
    log = ["--log", str(tmp_path / "old.log")]
    assert retime.main(args(tmp_path, take, *log, "--check"), manim) == 0
    assert (tmp_path / "kit" / "ring-lines.json").exists()      # what the other computer needs
    with pytest.raises(SystemExit):                             # nothing has come back yet, and it says so
        retime.main(args(tmp_path, take, *log, "--rendered"), manim)
    assert retime.main(args(tmp_path, take, *log), manim) == 0
    for f in (tmp_path / "kit").glob("*-voice*"):
        f.unlink()
    manim.lines = []
    assert retime.main(args(tmp_path, take, *log, "--rendered"), manim) == 0
    assert manim.lines == []
    assert (tmp_path / "kit" / "ring-voice.wav").exists()


def test_a_take_of_something_else_stops_before_rendering(tmp_path: Path, take: Path) -> None:
    take.with_suffix(".words.json").write_text(json.dumps(words(("Completely unrelated chatter here", 1, 3))), "utf-8")
    os.utime(take, (1, 1))

    def never(*_: Any, **__: Any) -> Any:
        raise AssertionError("nothing to time the scene to")
    assert retime.main(args(tmp_path, take, "--log", str(tmp_path / "old.log")), never) == 1


def test_without_words_or_kairos_it_says_what_is_missing(tmp_path: Path, take: Path,
                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    take.with_suffix(".words.json").unlink()
    monkeypatch.setattr(retime.shutil, "which", lambda _: None)
    with pytest.raises(FileNotFoundError, match="kairos"):
        retime.find_words(take)
