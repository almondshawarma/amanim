"""CheckedScene on its own (mnemosyne's scenes/tests cover the checks in depth through MnScene): the look's prefix,
narration and editor marks, and the 3D and zoom bases."""

from collections.abc import Iterator

import pytest
from manim import RIGHT, Circle, ThreeDCamera, ThreeDScene, tempconfig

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
