"""render.py — render one scene in every theme, one render at a time on this machine, then write its Resolve kit.

    uv run --with manim==0.21.0 --with-editable <amanim> python -m amanim.render scene.py RingField \\
        --themes light dark --quality qh --out renders/ring --kit editing/ring --slug ring --prefix VID \\
        --brand-path <folder holding brand_light.py, brand_dark.py>

For each theme, in order:

1. Wait for the render lock (below), then run ``python -m manim render -q<q> --save_sections`` with that theme
   in ``AMANIM_BRAND`` and the brand folder at the front of ``PYTHONPATH``, into its own media dir
   (``<out>/media_<theme>``), all output saved to ``<out>/<theme>-q<q>.log``. Separate media dirs because two
   themes share a scene name, and the second render would overwrite the first's video.
2. Print ``<theme>: exit <code>, <n> LAYOUT/MOTION lines, log <path>``. Done means 0 in every theme. A failed render
   prints the log's last 15 lines.

Then, if the first theme rendered, the kit from its log and video into ``--kit`` (``amanim.cues.make_kit``): markers,
script, captions, chapters, tone and cue stems, and the FCPXML timeline. Only one theme's kit, because the kit is
about time (when things happen), and every theme has the same timing; the edit then swaps in the other theme's
clips if needed.

**The lock.** On Windows, MiKTeX can fail partway through installing or reading a package when two LaTeX runs
overlap, so renders on one machine take turns. The lock is a directory: creating a directory either succeeds or
fails in one step (it's atomic), so two processes can't both think they made it, which a "check, then create a file"
can't promise. Whoever makes it owns it, writes an ``owner`` file saying who, and deletes it when done. A lock
untouched for two hours is treated as left behind by a crashed render and cleared (STALE_S says why so long). While rendering, the owner
touches the directory every minute (a heartbeat), so a long ``-qh`` render is never mistaken for a dead one.

The lock's default place is ``<first --brand-path>/.render.lock``, so a project's renders queue behind each other
(and behind any older script that makes the same directory), or ``amanim-render.lock``
in the system temp folder when there's no brand folder. ``--lock`` names another.

Manim runs in this same Python (``sys.executable``), so whatever environment runs this command (the ``uv run`` above)
is the one that renders.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

# A lock nobody has touched in this long was left by a render that died. Ours heartbeat every minute, so this only
# ever judges a lock that doesn't (a crashed render, or a project's older render script, whose own -qh
# renders can run past half an hour). Too short steals a live render's lock and runs two LaTeX jobs at once, the
# very thing the lock exists to prevent; too long only makes a crashed lock wait. So: long.
STALE_S = 2 * 3600
POLL_S = 15.0              # how often a waiting render checks the lock again
HEARTBEAT_S = 60.0         # how often the owner touches the lock; well under STALE_S
QUALITIES = "lmhpk"        # Manim's -ql 480p15, -qm 720p30, -qh 1080p60, -qp 1440p60, -qk 2160p60


def quality_flag(q: str) -> str:
    """Manim's quality flag from any of ``qh``, ``-qh``, ``h``: ``-qh``."""
    s = q.strip().lstrip("-").lower()
    s = s[1:] if len(s) == 2 and s[0] == "q" else s
    if len(s) != 1 or s not in QUALITIES:
        raise ValueError(f"quality {q!r}: use one of ql, qm, qh, qp, qk")
    return f"-q{s}"


def pythonpath(brand_paths: Sequence[Path | str], current: str | None = None) -> str:
    """PYTHONPATH with the brand folders first (so a brand module there wins over any of the same name further
    along), then whatever was already set. Joined with the platform's separator: ``;`` on Windows, ``:`` elsewhere,
    the mistake that makes a bash script's PYTHONPATH silently do nothing on Windows Python."""
    parts = [str(Path(p).resolve()) for p in brand_paths]
    if current:
        parts.append(current)
    return os.pathsep.join(parts)


def theme_env(theme: str, brand_paths: Sequence[Path | str], base: dict[str, str] | None = None) -> dict[str, str]:
    """The environment for one theme's render: the caller's, plus the brand, the path, and UTF-8 output (Windows'
    default console encoding can't write every character Manim prints, and a crash in a print is a failed render)."""
    env = dict(os.environ if base is None else base)
    env["AMANIM_BRAND"] = theme
    if brand_paths:
        env["PYTHONPATH"] = pythonpath(brand_paths, env.get("PYTHONPATH"))
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def count_reports(text: str, prefix: str | None = None) -> int:
    """How many lines carry a ``<PREFIX>-LAYOUT`` or ``<PREFIX>-MOTION`` report (any prefix when None): the number
    that must be 0 for the render to be done. Counts lines, as ``grep -c`` does."""
    p = re.escape(prefix) if prefix else r"[A-Z0-9]+"
    pat = re.compile(rf"(?<![A-Za-z0-9]){p}-(?:LAYOUT|MOTION)\b")
    return sum(1 for line in text.splitlines() if pat.search(line))


def default_lock(brand_paths: Sequence[Path | str]) -> Path:
    """``<first brand folder>/.render.lock``, or one in the system temp folder: see the module's docstring."""
    if brand_paths:
        return Path(brand_paths[0]).resolve() / ".render.lock"
    return Path(tempfile.gettempdir()) / "amanim-render.lock"


def _say(text: str) -> None:
    print(text, flush=True)            # at once, even into a file: a long wait that prints nothing looks like a hang


class RenderLock:
    """A machine-wide lock on a directory: ``with RenderLock(path, "who"): render()``. See the module docstring."""

    def __init__(self, path: Path, owner: str = "", stale_s: float = STALE_S, poll_s: float = POLL_S,
                 heartbeat_s: float = HEARTBEAT_S, say: Callable[[str], None] = _say) -> None:
        self.path, self.stale_s, self.poll_s, self.heartbeat_s, self.say = Path(path), stale_s, poll_s, heartbeat_s, say
        self.token = f"{os.getpid()} {owner}".strip()
        self._stop = threading.Event()
        self._beat: threading.Thread | None = None

    def age(self) -> float | None:
        """Seconds since the lock was last touched; None if there's no lock."""
        try:
            return time.time() - self.path.stat().st_mtime
        except FileNotFoundError:
            return None

    def acquire(self, timeout: float | None = None) -> None:
        """Wait until the lock is ours. Raises TimeoutError after `timeout` seconds (None waits for ever)."""
        start = time.monotonic()
        told = False
        while True:
            try:
                self.path.mkdir(parents=False)      # the atomic step: exactly one process gets past this
                break
            except FileExistsError:
                age = self.age()
                if age is not None and age > self.stale_s:
                    self.say(f"clearing a stale render lock ({age / 60:.0f} min untouched): {self.path}")
                    shutil.rmtree(self.path, ignore_errors=True)
                    continue
                if timeout is not None and time.monotonic() - start > timeout:
                    raise TimeoutError(f"render lock still held after {timeout:.0f} s: {self.path}") from None
                if not told:
                    self.say(f"waiting for the render lock ({self._holder() or 'unknown owner'}): {self.path}\n"
                             f"  (this can take as long as that render; a crashed one's lock clears itself)")
                    told = True
                time.sleep(self.poll_s)
        (self.path / "owner").write_text(self.token + "\n", encoding="utf-8")
        self._stop.clear()
        self._beat = threading.Thread(target=self._heartbeat, daemon=True)
        self._beat.start()

    def _holder(self) -> str:
        try:
            return (self.path / "owner").read_text(encoding="utf-8").strip()
        except OSError:
            return ""

    def _heartbeat(self) -> None:
        while not self._stop.wait(self.heartbeat_s):
            try:
                os.utime(self.path)                  # mtime = now: "still rendering"
            except OSError:
                return

    def release(self) -> None:
        """Stop the heartbeat and remove the lock, if it's still ours (if it was cleared as stale and taken by
        another render meanwhile, removing it would let a third one in on top of that render)."""
        self._stop.set()
        if self._beat is not None:
            self._beat.join(timeout=5)
            self._beat = None
        if self._holder() == self.token:
            shutil.rmtree(self.path, ignore_errors=True)

    def __enter__(self) -> RenderLock:   # noqa: PYI034 (typing.Self needs 3.11; amanim supports 3.10)
        self.acquire()
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()


def manim_command(scene: Path, cls: str, quality: str, media_dir: Path, extra: Sequence[str] = ()) -> list[str]:
    """The render command for one theme, in this Python."""
    return [sys.executable, "-m", "manim", "render", quality_flag(quality), "--save_sections", "--media_dir",
            str(media_dir), str(scene), cls, *extra]


def find_video(media_dir: Path, scene: Path, cls: str) -> Path | None:
    """The scene's final video, wherever Manim put it (``<media>/videos/<scene file stem>/<quality dir>/<cls>.mp4``):
    the newest, if more than one quality has been rendered into the same media dir."""
    found = sorted((media_dir / "videos" / scene.stem).glob(f"*/{cls}.mp4"), key=lambda p: p.stat().st_mtime)
    return found[-1] if found else None


Runner = Callable[..., Any]       # subprocess.run's shape: (cmd, env=, stdout=, stderr=) -> object with .returncode


def render_theme(scene: Path, cls: str, theme: str, quality: str, out: Path, brand_paths: Sequence[Path],
                 lock: Path, extra: Sequence[str] = (), run: Runner = subprocess.run) -> tuple[int, Path]:
    """One theme's render under the lock, its output into its log. Returns (exit code, log path)."""
    q = quality_flag(quality)
    log = out / f"{theme}-{q.lstrip('-')}.log"
    with RenderLock(lock, f"{scene.name} {cls} {theme}"), log.open("w", encoding="utf-8") as f:
        result = run(manim_command(scene, cls, quality, out / f"media_{theme}", extra),
                     env=theme_env(theme, brand_paths), stdout=f, stderr=subprocess.STDOUT)
    return int(result.returncode), log


def main(argv: list[str] | None = None, run: Runner = subprocess.run) -> int:
    ap = argparse.ArgumentParser(prog="python -m amanim.render",
                                 description="Render a scene in every theme, one render at a time, then its Resolve kit.")
    ap.add_argument("scene", type=Path, help="the scene file")
    ap.add_argument("cls", help="the scene class")
    ap.add_argument("--themes", nargs="+", required=True, help="brand names, in order; the first one's render makes the kit")
    ap.add_argument("--quality", default="qh", help="ql, qm, qh (default), qp, qk")
    ap.add_argument("--out", type=Path, required=True, help="where the media dirs and logs go")
    ap.add_argument("--kit", type=Path, default=None, help="where the Resolve kit goes (default: no kit)")
    ap.add_argument("--slug", default=None, help="the kit's file name stem (default: the scene file's)")
    ap.add_argument("--title", default=None, help="the kit's title (default: the slug)")
    ap.add_argument("--prefix", default=None, help="the scene's log prefix (VID, say); default any")
    ap.add_argument("--brand-path", type=Path, action="append", default=[],
                    help="a folder holding brand modules; put first on PYTHONPATH (repeatable)")
    ap.add_argument("--lock", type=Path, default=None, help="the lock directory (default: <brand path>/.render.lock)")
    ap.add_argument("--no-fcpxml", dest="fcpxml", action="store_false", help="skip the FCPXML timeline")
    ap.add_argument("--no-sfx", dest="sfx", action="store_false", help="skip the cue stems")
    ap.epilog = "Anything after a bare -- goes to manim as it is (e.g. -- --disable_caching)."
    # Split at "--" by hand: argparse's REMAINDER, given a chance, also swallows this command's own options.
    args = list(sys.argv[1:] if argv is None else argv)
    extra = args[args.index("--") + 1:] if "--" in args else []
    a = ap.parse_args(args[:args.index("--")] if "--" in args else args)
    try:
        quality_flag(a.quality)
    except ValueError as e:
        ap.error(str(e))
    if not a.scene.exists():
        ap.error(f"no scene file: {a.scene}")
    for p in a.brand_path:
        if not p.is_dir():
            ap.error(f"--brand-path is not a folder: {p}")
    lock = a.lock or default_lock(a.brand_path)
    a.out.mkdir(parents=True, exist_ok=True)

    status = 0
    results: list[tuple[str, int, Path]] = []
    for theme in a.themes:
        rc, log = render_theme(a.scene, a.cls, theme, a.quality, a.out, a.brand_path, lock, extra, run)
        text = log.read_text(encoding="utf-8", errors="replace")
        print(f"{theme}: exit {rc}, {count_reports(text, a.prefix)} LAYOUT/MOTION lines, log {log}", flush=True)
        if rc != 0:
            status = 1
            print("\n".join(text.splitlines()[-15:]), flush=True)
        results.append((theme, rc, log))

    if a.kit is not None:
        theme, rc, log = results[0]
        video = find_video(a.out / f"media_{theme}", a.scene, a.cls)
        if rc != 0 or video is None:
            print(f"no kit: {theme}'s render {'failed' if rc else 'left no video'}", flush=True)
            return 1
        from amanim.cues import make_kit

        slug = a.slug or a.scene.stem
        for p in make_kit(log.read_text(encoding="utf-8", errors="replace"), a.kit, slug, video=video,
                          title=a.title, prefix=a.prefix, fcpxml=a.fcpxml, sfx=a.sfx):
            print(p)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
