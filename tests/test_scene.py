"""CheckedScene on its own (mnemosyne's scenes/tests cover the checks in depth through MnScene): the look's prefix,
narration and editor marks, and the 3D and zoom bases."""

from collections.abc import Iterator

import pytest
from manim import RIGHT, Circle, Create, Dot, FadeIn, ThreeDCamera, ThreeDScene, linear, tempconfig

from amanim.scene import CheckedScene, CheckedScene3D, CheckedZoomScene, Look


@pytest.fixture(autouse=True)
def small_dry_run() -> Iterator[None]:
    with tempconfig({"dry_run": True, "pixel_width": 320, "pixel_height": 180, "frame_rate": 5, "verbosity": "ERROR",
                     "progress_bar": "none"}):
        yield


def test_reports_carry_the_looks_prefix(capsys: pytest.CaptureFixture[str]) -> None:
    class S(CheckedScene):
        look = Look(log_prefix="VID")

        def construct(self) -> None:
            self.add(self.words("off the edge").shift(9 * RIGHT))

    S().render()
    out = capsys.readouterr().out
    assert "VID-LAYOUT [start] off the frame" in out and "MN-" not in out


def test_say_and_mark_are_cues(capsys: pytest.CaptureFixture[str]) -> None:
    class S(CheckedScene):
        def construct(self) -> None:
            self.say("Take a ring of charge.")
            self.play(self.place("P", (0, 0, 0)).animate.shift(RIGHT), run_time=0.4)
            self.mark("punch in")

    S().render()
    out = capsys.readouterr().out
    assert '"kind": "say"' in out and '"kind": "edit"' in out


def test_the_3d_base_has_a_3d_camera_and_the_zoom_base_reports_zoomed_text(capsys) -> None:
    assert CheckedScene3D.__mro__.index(CheckedScene) < CheckedScene3D.__mro__.index(ThreeDScene)
    assert isinstance(CheckedScene3D().renderer.camera, ThreeDCamera)

    class Z(CheckedZoomScene):
        def construct(self) -> None:
            self.add(Circle(), self.words("small", size=36))
            self.camera.frame.scale(2.0)    # zoomed out: the 36 is drawn at 18

    Z().render()
    assert "below the SMALL floor" in capsys.readouterr().out


# ---------------------------------------------------------------- the voice leads

FIRST, SECOND = "Take a ring of charge.", "One piece of it is dq."


class Voiced(CheckedScene):
    """Two lines: one filled by a move, one left to hold. `at` keeps when each began."""

    def construct(self) -> None:
        self.at = []
        for text, anim in ((FIRST, Create(Circle())), (SECOND, None)):
            self.line(text)
            self.at.append(self.renderer.time)
            if anim is not None:
                self.play(anim, run_time=self.room())
        self.next_section("after")
        self.at.append(self.renderer.time)
        self.play(FadeIn(Dot()), run_time=0.4)


def recorded(monkeypatch, tmp_path, *lines: tuple) -> None:
    import json
    rows = [dict(zip(("text", "start", "end", "pause"), ln, strict=False)) for ln in lines]
    (tmp_path / "lines.json").write_text(json.dumps({"lines": rows}))
    monkeypatch.setenv("AMANIM_VOICE", str(tmp_path / "lines.json"))


def test_lines_are_timed_by_estimate_until_there_is_a_recording() -> None:
    s = Voiced()
    s.render()
    assert s.at == pytest.approx([0, 5 / 2.6 + 0.3, 11 / 2.6 + 0.6], abs=0.41)     # 5 fps: two frames


def test_a_recording_sets_when_each_line_starts(monkeypatch, tmp_path) -> None:
    recorded(monkeypatch, tmp_path, (FIRST, 10.0, 14.0, 0.6), (SECOND, 14.6, 20.0, None))
    s = Voiced()
    s.render()
    assert s.at == pytest.approx([0, 4.6, 4.6 + 5.4 + 0.9], abs=0.41)


def test_a_long_silence_is_trimmed_only_when_asked(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("AMANIM_LONGEST_PAUSE", "0.9")
    recorded(monkeypatch, tmp_path, (FIRST, 10.0, 12.0, 9.0), (SECOND, 21.0, 23.0, 0.0))
    s = Voiced()
    s.render()
    assert s.at == pytest.approx([0, 2.9, 2.9 + 2.25], abs=0.41)


def test_a_line_missing_from_the_recording_is_estimated_and_the_next_still_found(monkeypatch, tmp_path, capsys) -> None:
    recorded(monkeypatch, tmp_path, (SECOND, 3.0, 8.0, None))
    s = Voiced()
    s.render()
    assert s.at[2] - s.at[1] == pytest.approx(5.9, abs=0.41)
    assert f"-VOICE [start] not in the recording, timed by estimate: {FIRST}" in capsys.readouterr().out


def test_a_picture_that_cannot_fit_its_line_is_reported(monkeypatch, tmp_path, capsys) -> None:
    class Slow(CheckedScene):
        def construct(self) -> None:
            self.line(FIRST)
            self.play(Create(Circle()), run_time=5)
            self.line(SECOND)

    recorded(monkeypatch, tmp_path, (FIRST, 0.0, 2.0, 0.5), (SECOND, 2.5, 4.0, None))
    Slow().render()
    out = capsys.readouterr().out
    assert "the picture runs 2.5 s past the voice (2.5 s): Take a ring" in out and out.count("-VOICE") == 1


def test_stretching_leaves_physics_alone(monkeypatch, tmp_path) -> None:
    """Twice as slow a reader: an eased move grows (to the 1.6 limit), a linear one keeps its rate."""
    times: list[float] = []

    class S(CheckedScene):
        voice_stretch = True

        def construct(self) -> None:
            self.line(FIRST)
            for kw in ({}, {"rate_func": linear}):
                t0 = self.renderer.time
                self.play(Create(Circle()), run_time=1.0, **kw)
                times.append(self.renderer.time - t0)
            t0 = self.renderer.time
            self.play(Circle().animate(run_time=1.0).shift(RIGHT))
            times.append(self.renderer.time - t0)

    recorded(monkeypatch, tmp_path, (FIRST, 0.0, 9.0, 0.5))
    S().render()
    assert times == pytest.approx([1.6, 1.0, 1.6], abs=0.01)


def test_a_whole_script_line_reaches_the_kit(capsys) -> None:
    text = "word " * 60

    class S(CheckedScene):
        def construct(self) -> None:
            self.line(text)

    S().render()
    assert text in capsys.readouterr().out


def test_a_pause_held_after_the_line_is_not_an_overrun_and_beats_tighten_to_a_quick_reading(monkeypatch, tmp_path,
                                                                                            capsys) -> None:
    class Quick(CheckedScene):
        def construct(self) -> None:
            self.line(FIRST)
            self.beats(([Create(Circle())], 2.0), ([Create(Circle(radius=2))], 1.0))
            self.ended = self.renderer.time
            self.finish_line()
            self.wait(2)                                       # on purpose: let it sink in
            self.line(SECOND)

    recorded(monkeypatch, tmp_path, (FIRST, 0.0, 2.0, 0.4), (SECOND, 2.5, 4.0, None))
    s = Quick()
    s.render()
    assert s.ended == pytest.approx(2.4, abs=0.15)             # 3 s of moves in a 2.4 s line
    assert "-VOICE" not in capsys.readouterr().out


def test_the_speakers_pauses_are_kept(monkeypatch, tmp_path) -> None:
    class Two(CheckedScene):
        def construct(self) -> None:
            self.line(FIRST)
            self.line(SECOND)
            self.second = self.renderer.time

    recorded(monkeypatch, tmp_path, (FIRST, 0.0, 2.0, 2.4), (SECOND, 4.4, 6.0, None))
    for longest, at in (("", 4.4), ("0.9", 2.9)):          # kept whole, unless someone asks for it trimmed
        monkeypatch.setenv("AMANIM_LONGEST_PAUSE", longest)
        s = Two()
        s.render()
        assert s.second == pytest.approx(at, abs=0.1)
