"""The render command, without rendering: arguments, the lock, the report count, PYTHONPATH, and the whole run with
a stand-in for Manim that writes what a real render would (a log, a video file, a section index)."""

import json
import os
import subprocess
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pytest

from amanim.render import (RenderLock, count_reports, default_lock, main, manim_command, pythonpath, quality_flag,
                           theme_env)


def test_quality_takes_every_spelling_and_refuses_the_rest() -> None:
    assert quality_flag("qh") == quality_flag("-qh") == quality_flag("h") == quality_flag("QH") == "-qh"
    assert quality_flag("ql") == "-ql"
    for bad in ("high", "qx", "", "q"):
        with pytest.raises(ValueError):
            quality_flag(bad)


def test_pythonpath_puts_the_brand_folders_first_with_the_platforms_separator(tmp_path: Path) -> None:
    brands = tmp_path / "Class 101 Videos"
    got = pythonpath([brands], "already/there")
    assert got.split(os.pathsep) == [str(brands.resolve()), "already/there"]
    assert pythonpath([brands], None) == str(brands.resolve())
    env = theme_env("demo_dark", [brands], base={"PYTHONPATH": "x", "PATH": "p"})
    assert env["AMANIM_BRAND"] == "demo_dark" and env["PATH"] == "p"
    assert env["PYTHONPATH"].split(os.pathsep)[0] == str(brands.resolve())
    assert "PYTHONPATH" not in theme_env("light", [], base={})       # no brand folder: leave it alone


def test_the_report_count_counts_lines_like_grep_c() -> None:
    log = """\
VID-LAYOUT [intro] text overlaps text: a x b
VID-MOTION [intro] froze a Dot that was moving
VID-CUE {"t": 1.0}
MN-LAYOUT [x] someone else's prefix
  VID-LAYOUT indented still counts
XVID-LAYOUT is another prefix, not this one
"""
    assert count_reports(log, "VID") == 3
    assert count_reports(log, None) == 5
    assert count_reports("", "VID") == 0


def test_the_default_lock_is_the_one_render_sh_uses_for_that_project(tmp_path: Path) -> None:
    assert default_lock([tmp_path]) == tmp_path.resolve() / ".render.lock"
    assert default_lock([]).name == "amanim-render.lock"


def test_the_lock_is_exclusive_and_released(tmp_path: Path) -> None:
    path = tmp_path / ".render.lock"
    first = RenderLock(path, "first", poll_s=0.01, say=lambda s: None)
    first.acquire()
    assert path.is_dir() and (path / "owner").read_text(encoding="utf-8").strip().endswith("first")
    second = RenderLock(path, "second", poll_s=0.01, say=lambda s: None)
    with pytest.raises(TimeoutError):
        second.acquire(timeout=0.1)
    first.release()
    assert not path.exists()
    with second:
        assert path.is_dir()
    assert not path.exists()


def test_a_waiting_render_gets_the_lock_when_the_first_lets_go(tmp_path: Path) -> None:
    path = tmp_path / ".render.lock"
    order: list[str] = []
    first = RenderLock(path, "first", poll_s=0.01, say=lambda s: None)
    first.acquire()

    def wait_turn() -> None:
        with RenderLock(path, "second", poll_s=0.01, say=lambda s: None):
            order.append("second")

    t = threading.Thread(target=wait_turn)
    t.start()
    time.sleep(0.1)
    order.append("first done")
    first.release()
    t.join(timeout=5)
    assert order == ["first done", "second"]


def test_a_stale_lock_is_cleared_even_with_an_owner_file_in_it(tmp_path: Path) -> None:
    # render.sh's own stale check uses rmdir, which can't remove a directory with its owner file inside; this can.
    path = tmp_path / ".render.lock"
    path.mkdir()
    (path / "owner").write_text("1234 dead.py Dead\n", encoding="utf-8")
    old = time.time() - 2 * 3600 - 60
    os.utime(path, (old, old))
    said: list[str] = []
    with RenderLock(path, "new", poll_s=0.01, say=said.append):
        assert (path / "owner").read_text(encoding="utf-8").strip().endswith("new")
    assert said and "stale" in said[0]


def test_a_live_render_sh_lock_of_forty_minutes_is_not_stolen(tmp_path: Path) -> None:
    # render.sh doesn't heartbeat, and a -qh render can hold its lock past half an hour.
    path = tmp_path / ".render.lock"
    path.mkdir()
    (path / "owner").write_text("1234 dq.py DealingWithDq\n", encoding="utf-8")
    old = time.time() - 40 * 60
    os.utime(path, (old, old))
    with pytest.raises(TimeoutError):
        RenderLock(path, "new", poll_s=0.01, say=lambda s: None).acquire(timeout=0.1)
    assert (path / "owner").exists()


def test_the_heartbeat_keeps_a_long_render_fresh(tmp_path: Path) -> None:
    path = tmp_path / ".render.lock"
    lock = RenderLock(path, "long", heartbeat_s=0.05, say=lambda s: None)
    lock.acquire()
    old = time.time() - 3600
    os.utime(path, (old, old))                    # as if the render had been running an hour
    time.sleep(0.3)
    age = lock.age()
    lock.release()
    assert age is not None and age < 5


def test_release_leaves_a_lock_that_is_no_longer_ours(tmp_path: Path) -> None:
    path = tmp_path / ".render.lock"
    lock = RenderLock(path, "mine", say=lambda s: None)
    lock.acquire()
    (path / "owner").write_text("9999 someone else\n", encoding="utf-8")   # cleared as stale and retaken
    lock.release()
    assert path.exists()


def test_the_manim_command_saves_sections_into_the_themes_media_dir(tmp_path: Path) -> None:
    cmd = manim_command(Path("scenes/dq.py"), "DealingWithDq", "qh", tmp_path / "media_demo_light", ["--x"])
    assert cmd[1:5] == ["-m", "manim", "render", "-qh"]
    assert "--save_sections" in cmd and cmd[cmd.index("--media_dir") + 1] == str(tmp_path / "media_demo_light")
    assert cmd[-3:] == [str(Path("scenes/dq.py")), "DealingWithDq", "--x"]


class FakeManim:
    """Stands in for subprocess.run: writes the log a CheckedScene would print, a video file and a section index
    where Manim would, and records each call's environment."""

    def __init__(self, fail_theme: str | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self.fail_theme = fail_theme

    def __call__(self, cmd: list[str], env: dict[str, str], stdout: Any, stderr: Any) -> subprocess.CompletedProcess:
        theme = env["AMANIM_BRAND"]
        i = cmd.index("--media_dir")
        media, scene, cls = Path(cmd[i + 1]), Path(cmd[i + 2]), cmd[i + 3]     # anything after is passthrough
        self.calls.append({"theme": theme, "pythonpath": env.get("PYTHONPATH", ""), "cmd": cmd})
        cues = [{"t": 0.0, "kind": "say", "label": "Take a ring.", "strength": 1.0},
                {"t": 1.0, "kind": "section", "label": "piece", "strength": 1.0},
                {"t": 1.5, "kind": "reveal", "label": "dq", "strength": 1.0}]
        lines = ["Manim Community v0.21.0", *(f"VID-CUE {json.dumps(c)}" for c in cues)]
        if theme == "demo_dark":
            lines.append("VID-LAYOUT [piece] text overlaps text: a x b")
        stdout.write("\n".join(lines) + "\n")
        if theme == self.fail_theme:
            return subprocess.CompletedProcess(cmd, 1)
        out = media / "videos" / scene.stem / "1080p60"
        (out / "sections").mkdir(parents=True)
        (out / f"{cls}.mp4").write_bytes(b"")
        index = []
        for i, frames in enumerate([60, 120]):
            name = f"{cls}_{i:04}_s{i}.mp4"
            (out / "sections" / name).write_bytes(b"")
            index.append({"name": f"s{i}", "type": "default.normal", "video": name, "width": 1920, "height": 1080,
                          "nb_frames": str(frames), "duration": f"{frames / 60:.6f}", "avg_frame_rate": "60/1"})
        (out / "sections" / f"{cls}.json").write_text(json.dumps(index), encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0)


def test_a_full_run_renders_each_theme_under_its_brand_and_writes_the_kit(tmp_path: Path, capsys: Any) -> None:
    project = tmp_path / "Class 101 Videos"
    project.mkdir()
    scene = tmp_path / "dq.py"
    scene.write_text("# a scene\n", encoding="utf-8")
    fake = FakeManim()
    rc = main([str(scene), "DealingWithDq", "--themes", "demo_light", "demo_dark", "--quality", "qh",
               "--out", str(tmp_path / "renders"), "--kit", str(project / "editing" / "dq"), "--slug", "dq",
               "--prefix", "VID", "--brand-path", str(project), "--", "--disable_caching"], run=fake)
    assert rc == 0
    assert [c["theme"] for c in fake.calls] == ["demo_light", "demo_dark"]
    assert all(c["pythonpath"].split(os.pathsep)[0] == str(project.resolve()) for c in fake.calls)
    assert all(c["cmd"][-1] == "--disable_caching" for c in fake.calls)
    out = capsys.readouterr().out
    assert "demo_light: exit 0, 0 LAYOUT/MOTION lines" in out
    assert "demo_dark: exit 0, 1 LAYOUT/MOTION lines" in out
    assert (tmp_path / "renders" / "demo_light-qh.log").exists() and (tmp_path / "renders" / "demo_dark-qh.log").exists()
    assert not (project / ".render.lock").exists()                 # released after each render
    kit = {p.name for p in (project / "editing" / "dq").iterdir()}
    assert {"dq-markers.edl", "dq-script.md", "dq-captions.srt", "dq-chapters.txt", "dq-sfx-section.wav",
            "dq-sfx-reveal.wav", "dq-timeline.fcpxml"} <= kit
    root = ET.parse(project / "editing" / "dq" / "dq-timeline.fcpxml").getroot()
    clips = root.findall("library/event/project/sequence/spine/asset-clip")
    assert len(clips) == 2                                          # the first theme's two sections
    srcs = [r.get("src", "") for r in root.findall("resources/asset/media-rep")]
    assert srcs[0].startswith("file:///") and "media_demo_light" in srcs[0] and "PHYS%20207" not in srcs[0]
    assert any("Class%20101%20Videos/editing/dq/dq-sfx-section.wav" in s for s in srcs)


def test_a_failed_first_theme_means_no_kit_and_a_failing_exit(tmp_path: Path, capsys: Any) -> None:
    scene = tmp_path / "dq.py"
    scene.write_text("", encoding="utf-8")
    rc = main([str(scene), "Dq", "--themes", "light", "--out", str(tmp_path / "r"), "--kit", str(tmp_path / "k"),
               "--lock", str(tmp_path / "lock")], run=FakeManim(fail_theme="light"))
    assert rc == 1
    out = capsys.readouterr().out
    assert "light: exit 1" in out and "no kit" in out
    assert not (tmp_path / "k").exists()


def test_bad_arguments_stop_before_any_render(tmp_path: Path) -> None:
    fake = FakeManim()
    scene = tmp_path / "s.py"
    scene.write_text("", encoding="utf-8")
    for argv in ([str(scene), "S", "--themes", "a", "--out", str(tmp_path), "--quality", "ultra"],
                 [str(tmp_path / "missing.py"), "S", "--themes", "a", "--out", str(tmp_path)],
                 [str(scene), "S", "--themes", "a", "--out", str(tmp_path), "--brand-path", str(tmp_path / "nope")],
                 [str(scene), "S", "--out", str(tmp_path)]):
        with pytest.raises(SystemExit):
            main(argv, run=fake)
    assert fake.calls == []
