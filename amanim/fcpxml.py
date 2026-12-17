"""fcpxml.py — one file Resolve imports as a whole timeline: a render's section clips end to end, the kit's stems
under them, and its cues as markers.

Without it, starting an edit is four manual steps (import the video, make a timeline at 01:00:00:00, import the
marker EDL, drag every stem to the start). With it, it's one: File > Import > Timeline, pick ``<slug>-timeline.fcpxml``.

Why FCPXML: it's Final Cut Pro's interchange format, and Resolve reads it (version 1.9 and later) with clips, connected
audio, and markers intact. The older formats each lose something: an EDL holds one video track and no audio files,
and Premiere's XML (xmeml) has no markers Resolve keeps.

How the file is laid out (the parts you'd look for when debugging an import):

- ``<resources>``: one ``<format>`` (the frame size and rate: 1080p60 is ``frameDuration="100/6000s"``) and one
  ``<asset>`` per media file. Since FCPXML 1.9 an asset names its file in a ``<media-rep src="file:///...">`` child,
  a URL, so a space is ``%20`` and a Windows drive is ``file:///C:/...``. A bare path there is the classic reason an
  import comes in as "media offline".
- ``<sequence tcStart=...>``: the timeline. Its clock starts at 01:00:00:00 (3600 s, so at 60 fps
  ``tcStart="21600000/6000s"``), Resolve's convention and the one the marker EDL and the voiceover script already use, so
  every timecode in the kit means the same moment.
- ``<spine>``: the primary storyline, the section clips in order. Each clip's ``offset`` is where it sits on the
  timeline (in timeline time, so the first one is at tcStart), ``duration`` how long it runs.
- Connected clips under the first section clip, on ``lane="-1"``, ``"-2"``...: the stems. A negative lane is below
  the video, so Resolve puts each one on its own audio track, starting at the timeline's first frame.
- ``<marker>`` inside a section clip: a cue, timed from that clip's own start. Markers ride on the clips (FCPXML has
  no free-standing timeline markers), which is what you want when you trim a section: the "reveal" marker stays on
  the frame that reveals. The marker EDL still works for timeline markers if you'd rather have those.

Every time is a rational number of seconds counted in frames, never a decimal: 1.5 s at 60 fps is ``9000/6000s``.
Decimals drift (0.1 s is not a whole number of anything), and an edit that lands between frames is the kind of
thing that imports with a one-frame gap.

The standard library only: ``xml.etree`` writes the XML, so names with ``&`` or quotes are escaped for us.
"""

from __future__ import annotations

import bisect
import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from amanim.cues import SAMPLE_RATE, marker_name

FCPXML_VERSION = "1.9"          # the oldest version Resolve imports with media-rep; newer Resolves read it too


@dataclass(frozen=True)
class Clip:
    """One video file on the timeline: where it is, what to call it, and how many frames it runs at what rate."""

    path: Path
    name: str
    frames: int
    fps: int
    width: int = 1920
    height: int = 1080


@dataclass(frozen=True)
class Stem:
    """One audio file to lay under the picture from the first frame: a tone stem or a cue stem."""

    path: Path
    name: str
    samples: int
    rate: int = SAMPLE_RATE
    channels: int = 1


def read_sections(index: Path) -> list[Clip]:
    """The section clips Manim wrote with ``--save_sections``, in order, from its index
    (``media/videos/<file>/<quality>/sections/<Scene>.json``). Each entry names its video relative to the index and
    carries ffprobe-style metadata; ``nb_frames`` is the exact count, so it wins over ``duration`` (a float that
    rounds). A section Manim skipped has no video and isn't in the index, so the clips are always playable."""
    entries: list[dict[str, Any]] = json.loads(index.read_text(encoding="utf-8"))
    clips: list[Clip] = []
    for s in entries:
        num, _, den = str(s.get("avg_frame_rate", "60/1")).partition("/")
        try:                                   # "60/1"; a broken probe can say "0/0"
            fps = round(int(num) / int(den or 1)) or 60
        except (ValueError, ZeroDivisionError):
            fps = 60
        nb = str(s.get("nb_frames", ""))
        frames = int(nb) if nb.isdigit() else round(float(s.get("duration", 0)) * fps)
        clips.append(Clip(path=(index.parent / str(s["video"])).resolve(), name=str(s.get("name") or s["video"]),
                          frames=frames, fps=fps, width=int(s.get("width", 1920)), height=int(s.get("height", 1080))))
    return clips


def file_url(path: Path) -> str:
    """An absolute ``file://`` URL. ``Path.as_uri`` does the percent-encoding (a space becomes %20) and writes a
    Windows drive as ``file:///C:/...``, the form Resolve and Final Cut both read."""
    return Path(path).resolve().as_uri()


def _t(frames: int, fps: int) -> str:
    """A time FCPXML's way: frames over the frame rate, scaled by 100 the way Final Cut writes it (one frame at 60 fps
    is ``100/6000s``). Zero is plain ``0s``."""
    return "0s" if frames == 0 else f"{frames * 100}/{fps * 100}s"


def timeline(title: str, clips: list[Clip], cues: list[dict[str, Any]] | None = None,
             stems: list[Stem] | None = None, start_hours: int = 1) -> str:
    """The FCPXML document: `clips` end to end from ``start_hours``:00:00:00, `stems` on audio tracks from the
    first frame, `cues` as markers on the clip each falls in. All clips must share one frame rate (a timeline has
    one); the timeline takes the first clip's size and rate."""
    if not clips:
        raise ValueError("a timeline needs at least one clip")
    fps = clips[0].fps
    if any(c.fps != fps for c in clips):
        raise ValueError(f"mixed frame rates {sorted({c.fps for c in clips})}: render every section at one quality")
    width, height = clips[0].width, clips[0].height

    root = ET.Element("fcpxml", version=FCPXML_VERSION)
    res = ET.SubElement(root, "resources")
    fmt = ET.SubElement(res, "format", id="r1", frameDuration=_t(1, fps), width=str(width), height=str(height))
    if (width, height) in ((1280, 720), (1920, 1080), (3840, 2160)):
        fmt.set("name", f"FFVideoFormat{height}p{fps}")     # Final Cut's own name for it; a -ql 854x480 has none
    next_id = iter(range(2, 1_000_000))

    video_ids: dict[Path, str] = {}            # one asset per file, even if a timeline used a file twice
    for c in clips:
        if c.path in video_ids:
            continue
        rid = f"r{next(next_id)}"
        video_ids[c.path] = rid
        a = ET.SubElement(res, "asset", id=rid, name=c.path.stem, start="0s", duration=_t(c.frames, fps),
                          hasVideo="1", videoSources="1", hasAudio="0", format="r1")
        ET.SubElement(a, "media-rep", kind="original-media", src=file_url(c.path))
    stem_ids: list[str] = []
    for s in stems or []:
        rid = f"r{next(next_id)}"
        stem_ids.append(rid)
        a = ET.SubElement(res, "asset", id=rid, name=s.name, start="0s", duration=f"{s.samples}/{s.rate}s",
                          hasAudio="1", audioSources="1", audioChannels=str(s.channels), audioRate=str(s.rate))
        ET.SubElement(a, "media-rep", kind="original-media", src=file_url(s.path))

    total = sum(c.frames for c in clips)
    tc0 = start_hours * 3600 * fps                         # 01:00:00:00, in frames
    event = ET.SubElement(ET.SubElement(root, "library"), "event", name=title)
    project = ET.SubElement(event, "project", name=title)
    seq = ET.SubElement(project, "sequence", format="r1", duration=_t(total, fps), tcStart=_t(tc0, fps),
                        tcFormat="NDF", audioLayout="stereo", audioRate="48k")
    spine = ET.SubElement(seq, "spine")

    starts: list[int] = []                                 # each clip's first frame, counted from the timeline start
    elements: list[ET.Element] = []
    at = 0
    for c in clips:
        starts.append(at)
        elements.append(ET.SubElement(spine, "asset-clip", ref=video_ids[c.path], offset=_t(tc0 + at, fps),
                                      name=c.name, start="0s", duration=_t(c.frames, fps), format="r1",
                                      tcFormat="NDF"))
        at += c.frames

    # The stems hang off the first clip. A connected clip's offset is in its parent's time, and the parent starts at
    # 0s, so offset 0s is the timeline's first frame. Their length is whole frames (FCPXML wants edits on frames),
    # rounded down so a clip never asks for audio past the end of its file. The DTD wants connected clips before
    # markers inside a clip, so they go in first.
    for lane, (s, rid) in enumerate(zip(stems or [], stem_ids), start=1):
        ET.SubElement(elements[0], "asset-clip", ref=rid, lane=str(-lane), offset="0s", name=s.name, start="0s",
                      duration=_t(s.samples * fps // s.rate, fps), audioRole="effects")

    # Each cue goes on the clip that holds its frame (a section cue fires on its section's first frame, so it lands
    # at that clip's 0s), timed from that clip's start. A cue past the end sits on the last frame.
    for cue in sorted(cues or [], key=lambda c: c["t"]):
        f = min(max(round(float(cue["t"]) * fps), 0), total - 1)
        i = bisect.bisect_right(starts, f) - 1
        ET.SubElement(elements[i], "marker", start=_t(f - starts[i], fps), duration=_t(1, fps),
                      value=marker_name(cue), note=str(cue.get("kind", "hit")))

    ET.indent(root, space="  ")
    body = ET.tostring(root, encoding="unicode")
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n{body}\n'
