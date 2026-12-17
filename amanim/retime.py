"""retime.py — one command from a recorded voiceover to a scene that follows it.

    python -m amanim.retime scene.py RingField --voice take.wav --log renders/ring/light-qh.log \\
        --themes light dark --out renders/ring --kit editing/ring --slug ring --prefix VID --brand-path <folder>

The picture leads while a video is being made: each ``self.line(...)`` gets an estimate of how long it takes to say.
Once the script is recorded, the voice leads:

1. **Words.** Kairos (github.com/almondshawarma/kairos) times every word, if ``take.words.json`` isn't there already
   or is older than the take. Any tool that writes the same JSON list ({"text", "start", "end"}, seconds) will do.
2. **Lines.** :func:`amanim.voice.match` finds each script line in the take. The script is the ``say`` lines in
   ``--log``, the saved output of the render the script came from. Written to ``<slug>-lines.json``.
3. **Picture.** The scene renders again with ``AMANIM_VOICE`` set to that file, so every line lasts as long as it was
   spoken, plus the speaker's own pause after it. Someone reading a script pauses on purpose, so no pause is cut: the
   long ones are listed, and ``--longest-pause`` trims them if they were only a glance at the page. What fills a line
   stretches with it; physics doesn't: it runs on ``self.clock()``, at its real rate, for longer or shorter.
4. **Voice.** Each line is laid where the new picture starts it, with captions and the whole kit.
5. **Mix.** ``<slug>-mix.wav`` has the voice, every stem the scene made and its music, which dip while someone talks,
   at -14 LUFS (``amanim.sound``; needs ``pip install amanim[sound]``). ``<slug>-preview.mp4`` is the picture with
   that under it, to watch before opening an editor. Without the extra, the preview has the voice alone.

``--lines file.json`` replaces steps 1 and 2 with a file written by hand, to time a scene to a narration that isn't
its script: one row per ``say`` line, ``{"text", "start", "end"}``, in the recording's seconds.

It prints every line that needs a person (amanim.voice's report) and every ``<PREFIX>-VOICE`` beat: a picture that
couldn't fit its line. Shorten that move, give it two lines, or accept the silence. ``--check`` stops after step 2: it
says in seconds whether a take is usable, before any rendering.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np

from amanim import render, voice
from amanim.cues import make_kit, probe, read_log, write_wav

LONG_PAUSE = 2.0           # seconds between two lines that are worth a mention: meant, or a page turning?


def find_words(take: Path) -> Path:
    """The take's words file, made with Kairos if it's missing or older than the take."""
    out = take.with_suffix(".words.json")
    if out.exists() and out.stat().st_mtime >= take.stat().st_mtime:
        return out
    kairos = shutil.which("kairos")
    if kairos is None:
        raise FileNotFoundError(f"no {out.name}, and no `kairos` command to make it (github.com/almondshawarma/kairos)")
    for cmd in (["index", str(take)], ["words", str(take), "-o", str(out)]):
        print(f"kairos {cmd[0]} {take.name}", flush=True)
        subprocess.run([kairos, *cmd], check=True, stdin=subprocess.DEVNULL)     # ffmpeg must not read our stdin
    return out


def voice_reports(log_text: str, prefix: str | None = None) -> list[str]:
    """The render's ``<PREFIX>-VOICE`` lines: beats whose picture didn't fit the voice."""
    pat = re.compile(rf"^{re.escape(prefix) if prefix else '[A-Z0-9]+'}-VOICE .*$", re.MULTILINE)
    return pat.findall(log_text)


def preview(video: Path, wav: Path, captions: Path, duration: float, out: Path) -> bool:
    """The picture with the sound under it and the captions as a track a player can turn on; its bits untouched."""
    subs = captions.stat().st_size > 0
    done = subprocess.run(["ffmpeg", "-y", "-v", "error", "-nostdin", "-i", str(video), "-i", str(wav),
                           *(["-i", str(captions)] if subs else []), "-map", "0:v", "-map", "1:a",
                           *(["-map", "2:s", "-c:s", "mov_text", "-metadata:s:s:0", "language=eng"] if subs else []),
                           "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{duration:.3f}", str(out)], check=False)
    return done.returncode == 0


def mix(log: dict[str, Any], track: np.ndarray, lines: list[voice.Line], beds: list[Path], out: Path) -> Path | None:
    """The finished sound: the laid voice, the kit's one-channel stems (`beds`), the scene's own sounds and its music.
    None, with the reason printed, if the sound extra or ffmpeg isn't there."""
    try:
        from amanim import sound
    except ImportError as e:
        print(f"no mix: {e}")
        return None
    talk = [(ln.at, ln.at + ln.end - ln.start) for ln in lines if ln.start is not None and ln.end is not None]
    music = log.get("music") or {}
    sound.reseed(0)
    x = sound.duck_mix(track, talk, sound.scene_cues(log.get("sounds") or []), music.get("spec"), music.get("db", -15.0),
                       beds=[voice.read_audio(b) for b in beds])
    try:
        return sound.master(x, out)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as e:
        print(f"no mix: {e}")
        return None


def main(argv: list[str] | None = None, run: render.Runner = subprocess.run) -> int:
    ap = argparse.ArgumentParser(prog="python -m amanim.retime",
                                 description="Re-render a scene so that it follows a recorded voiceover.")
    ap.add_argument("scene", type=Path)
    ap.add_argument("cls", help="the scene class")
    ap.add_argument("--voice", type=Path, required=True, help="the recording (any audio or video file)")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--log", type=Path, help="the saved output of the render the script came from")
    src.add_argument("--lines", type=Path, help="a lines file written by hand, instead of matching the script")
    ap.add_argument("--themes", nargs="+", required=True)
    ap.add_argument("--quality", default="qh")
    ap.add_argument("--out", type=Path, required=True, help="where the media dirs and logs go")
    ap.add_argument("--kit", type=Path, required=True, help="where the kit, the voice and the preview go")
    ap.add_argument("--slug", default=None, help="file name stem (default: the scene file's)")
    ap.add_argument("--title", default=None)
    ap.add_argument("--prefix", default=None, help="the scene's log prefix; default any")
    ap.add_argument("--brand-path", type=Path, action="append", default=[])
    ap.add_argument("--longest-pause", type=float, default=None, metavar="SECONDS",
                    help="trim pauses between lines to this (default: keep every one, and list the long ones)")
    ap.add_argument("--check", action="store_true", help="only find the lines in the take and report: no render")
    ap.add_argument("--rendered", action="store_true",
                    help="the render is already in --out (made on another computer with amanim.render, from the lines file "
                         "--check wrote): only lay the voice, the sound and the captions on it")
    a = ap.parse_args(argv)
    slug = a.slug or a.scene.stem
    for p in (a.voice, a.log or a.lines, a.scene):
        if not p.exists():
            ap.error(f"no such file: {p}")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")           # a Windows console can't print λ otherwise
    a.kit.mkdir(parents=True, exist_ok=True)

    if a.lines:
        lines_file, spans = a.lines, voice.read_lines(a.lines)
    else:
        words = json.loads(find_words(a.voice).read_text(encoding="utf-8"))
        cues = read_log(a.log.read_text(encoding="utf-8", errors="replace"), a.prefix)["cues"]
        texts = [c["label"] for c in cues if c["kind"] == "say"]
        if not texts:
            ap.error(f"{a.log} has no say() lines")
        spans = voice.listen(voice.read_audio(a.voice), voice.match(texts, words))
        lines_file = a.kit / f"{slug}-lines.json"
        voice.write_lines(lines_file, spans, a.voice.name)
        before = cues[-1]["t"] + 60
        for row in voice.report(voice.put_lines(cues, spans, before), 60):
            if not row.startswith(("LATE", "TOO LONG")):   # about the old picture, which is about to change
                print(row)
    for s in spans:
        if s.pause is not None and s.pause > LONG_PAUSE:
            kept = s.pause if a.longest_pause is None else min(s.pause, a.longest_pause)
            print(f"PAUSE      {s.pause:.1f} s after: {s.text[-50:]}  (kept {kept:.1f} s)")
    print(f"{sum(s.start is not None for s in spans)} of {len(spans)} lines found in {a.voice.name}", flush=True)
    if not any(s.start is not None for s in spans):
        return 1
    if a.check:
        return 0

    if not a.rendered:
        was = {k: os.environ.get(k) for k in ("AMANIM_VOICE", "AMANIM_LONGEST_PAUSE")}
        os.environ["AMANIM_VOICE"] = str(lines_file.resolve())       # render passes its environment on to manim
        if a.longest_pause is not None:
            os.environ["AMANIM_LONGEST_PAUSE"] = str(a.longest_pause)
        try:
            args = [str(a.scene), a.cls, "--themes", *a.themes, "--quality", a.quality, "--out", str(a.out)]
            args += ["--prefix", a.prefix] if a.prefix else []
            for p in a.brand_path:
                args += ["--brand-path", str(p)]
            status = render.main(args, run)
        finally:
            for k, v in was.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        if status:
            return status

    q = render.quality_flag(a.quality).lstrip("-")
    log_file = a.out / f"{a.themes[0]}-{q}.log"
    if not log_file.exists():
        ap.error(f"no render to finish: {log_file} isn't there")
    log = log_file.read_text(encoding="utf-8", errors="replace")
    video = render.find_video(a.out / f"media_{a.themes[0]}", a.scene, a.cls)
    got = probe(video) if video else None
    if video is None or got is None:
        print("no video to lay the voice on")
        return 1
    duration, fps = got
    meta = read_log(log, a.prefix)
    lines = voice.put_lines(meta["cues"], spans, duration)
    take = voice.read_audio(a.voice)
    wav, cap = a.kit / f"{slug}-voice.wav", a.kit / f"{slug}-voice-captions.srt"
    track = voice.lay(take, lines, duration)
    write_wav(wav, track)
    cap.write_text(voice.captions(lines, duration), encoding="utf-8")
    kit = make_kit(log, a.kit, slug, video=video, title=a.title, prefix=a.prefix, fcpxml=True,
                   extra_stems=[("voice", wav, len(track))])
    print(*kit, wav, cap, sep="\n")
    beds = [p for p in kit if p.name.startswith((f"{slug}-tone-", f"{slug}-sfx-"))]
    mixed = mix(meta, track, lines, beds, a.kit / f"{slug}-mix.wav")
    if mixed:
        print(mixed)
    show = a.kit / f"{slug}-preview.mp4"
    if preview(video, mixed or wav, cap, duration, show):
        print(show)
    for row in voice.report(lines, fps):
        print(row)
    for ln in voice.loud_cuts(take, lines):
        print(f"CHECK CUT  {ln.text[:60]}  (sound at the cut: a word may be clipped)")
    for ln, t in voice.noises(take, lines):
        print(f"NOISE      {t:.1f} s into the take, in the pause after: {ln.text[-50:]}")
    for row in voice_reports(log, a.prefix):
        print(row)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
