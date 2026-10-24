"""
post.py — the look, as a pass over finished frames: bloom, chromatic aberration, vignette, grain.

Manim CE draws with Cairo, which has no additive blending, so in-scene glow can only
be faked with translucent layers (`glow`, `halo`). The ethereal look in the work Aman
admires (Arithmetes: custom ManimGL shaders; Knowable) comes from light that *adds*: a
white-hot core with a coloured halo that spills past the stroke. That's a post pass,
done here on the rendered frames, so any scene gets it without changing its code.

Every function takes and returns float32 RGB in 0-1 (H×W×3) and is pure numpy, so it
runs anywhere the render does and is tested on synthetic frames.

    from amanim.post import ETHEREAL, finish
    out = finish(frame_uint8, ETHEREAL)                 # one frame
    python -m amanim.post in.mp4 out.mp4 --look ethereal   # a whole render

Bloom is multi-scale, the way game engines do it: the bright parts (above `threshold`,
with a soft knee) are halved in size a few times, each level blurred a little, and the
levels added back up. Wide halos cost almost nothing because they're blurred small.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

import numpy as np

Frame = np.ndarray   # H x W x 3, float32, 0-1


@dataclass(frozen=True)
class Look:
    """How strongly each pass applies. Zero switches a pass off."""
    threshold: float = 0.55     # bloom starts at this brightness (max of r, g, b)
    knee: float = 0.25          # ... easing in over this much below it, so it doesn't snap on
    bloom: float = 0.9          # how much of the blurred light is added back
    gain: float = 3.0           # how much brighter than white the bright parts count as (a shader's HDR, faked):
                                # a thin stroke has little light to spread, so without this its glow barely shows
    levels: int = 6             # pyramid levels: each doubles the halo's reach
    aberration: float = 0.0012  # red pushed out and blue pulled in, as a fraction of the half-diagonal
    vignette: float = 0.35      # how much darker the corners get than the centre
    grain: float = 0.012        # standard deviation of the noise added
    lift: tuple[float, float, float] = (0.0, 0.0, 0.0)   # added to the blacks (a cool lift reads as space)


# Tuned on mnemosyne's Compton clip: at a lower threshold or more gain, small text (a SMALL readout) smears into
# its own glow. These keep glyphs crisp while lines and points of light still bloom.
ETHEREAL = Look(threshold=0.68, knee=0.2, bloom=0.75, gain=2.2, lift=(0.006, 0.010, 0.022))
SOFT = Look(bloom=0.5, levels=5, aberration=0.0, vignette=0.2, grain=0.006)
NONE = Look(bloom=0.0, aberration=0.0, vignette=0.0, grain=0.0)
LOOKS = {"ethereal": ETHEREAL, "soft": SOFT, "none": NONE}


def bright(img: Frame, threshold: float, knee: float) -> Frame:
    """The light that blooms: each pixel scaled by how far its brightest channel is over `threshold`, with a
    quadratic knee below it (the standard soft threshold), so colour is kept and the onset is smooth."""
    m = img.max(axis=2, keepdims=True)
    k = max(knee, 1e-6)
    soft = np.clip(m - threshold + k, 0.0, 2 * k) ** 2 / (4 * k)
    over = np.maximum(soft, m - threshold)
    return (img * (over / np.maximum(m, 1e-6))).astype(np.float32)


def _down(img: Frame) -> Frame:
    h, w = img.shape[0] // 2 * 2, img.shape[1] // 2 * 2
    x = img[:h, :w]
    return (x[0::2, 0::2] + x[1::2, 0::2] + x[0::2, 1::2] + x[1::2, 1::2]) * 0.25


def _max_down(img: Frame) -> Frame:
    """Half size by the brightest of each 2x2 block, so a one-pixel stroke keeps its full brightness (an average
    would halve it and drop it under the threshold)."""
    h, w = img.shape[0] // 2 * 2, img.shape[1] // 2 * 2
    x = img[:h, :w]
    return np.maximum(np.maximum(x[0::2, 0::2], x[1::2, 0::2]), np.maximum(x[0::2, 1::2], x[1::2, 1::2]))


def _blur(img: Frame) -> Frame:
    """A 5-tap binomial blur (1 4 6 4 1)/16 on both axes, edges clamped (slices of a padded copy: no gathers)."""
    h, w = img.shape[:2]
    p = np.pad(img, ((2, 2), (0, 0), (0, 0)), mode="edge")
    v = (p[0:h] + p[4:h + 4] + 4 * (p[1:h + 1] + p[3:h + 3]) + 6 * p[2:h + 2]) * (1 / 16)
    p = np.pad(v, ((0, 0), (2, 2), (0, 0)), mode="edge")
    return ((p[:, 0:w] + p[:, 4:w + 4] + 4 * (p[:, 1:w + 1] + p[:, 3:w + 3]) + 6 * p[:, 2:w + 2])
            * (1 / 16)).astype(np.float32)


def _fit(big: Frame, shape: tuple[int, ...]) -> Frame:
    h, w = shape[0], shape[1]
    if big.shape[0] < h or big.shape[1] < w:
        big = np.pad(big, ((0, max(0, h - big.shape[0])), (0, max(0, w - big.shape[1])), (0, 0)), mode="edge")
    return big[:h, :w]


def _up(img: Frame, shape: tuple[int, ...], smooth: bool = True) -> Frame:
    """Upsample 2x to `shape` (H, W): repeat, then (unless it's already smooth enough) the small blur on the blocks."""
    big = np.repeat(np.repeat(img, 2, axis=0), 2, axis=1)
    return _fit(_blur(big) if smooth else big, shape)


def bloom(img: Frame, look: Look = ETHEREAL) -> Frame:
    """`img` plus its bright parts blurred at `look.levels` scales and added back (`look.bloom`), clipped to 1. The
    pyramid starts at half size: a halo is soft, so the last step up to full size is a plain repeat."""
    if look.bloom <= 0:
        return img
    half = bright(_max_down(img), look.threshold, look.knee) * look.gain
    pyramid = [half]
    for _ in range(look.levels - 1):
        if min(pyramid[-1].shape[:2]) < 8:
            break
        pyramid.append(_blur(_down(pyramid[-1])))
    acc = pyramid[-1]
    for level in reversed(pyramid[:-1]):       # summed, not averaged: each level adds a wider, fainter ring
        acc = _up(acc, level.shape) + level
    halo = _up(_blur(acc), img.shape, smooth=False)
    out = img + look.bloom * halo
    np.clip(out, 0.0, 1.0, out=out)
    return out.astype(np.float32, copy=False)


@lru_cache(maxsize=4)
def _radial(h: int, w: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    cy, cx = (h - 1) / 2, (w - 1) / 2
    r = np.hypot(ys - cy, xs - cx) / np.hypot(cy, cx)
    return ys - cy, xs - cx, r


def aberration(img: Frame, amount: float) -> Frame:
    """Lateral chromatic aberration: red sampled from slightly nearer the centre (so it lands further out) and blue
    from slightly further, growing with distance from the centre, the way a real lens fringes bright edges."""
    if amount <= 0:
        return img
    out = img.copy()
    for ch, flat in _aberration_maps(*img.shape[:2], amount):
        out[..., ch] = img[..., ch].ravel()[flat]
    return out


@lru_cache(maxsize=4)
def _aberration_maps(h: int, w: int, amount: float) -> tuple[tuple[int, np.ndarray], ...]:
    dy, dx, _ = _radial(h, w)
    cy, cx = (h - 1) / 2, (w - 1) / 2
    maps = []
    for ch, s in ((0, 1 - amount), (2, 1 + amount)):
        sy = np.clip(np.rint(cy + dy * s), 0, h - 1).astype(np.intp)
        sx = np.clip(np.rint(cx + dx * s), 0, w - 1).astype(np.intp)
        maps.append((ch, sy * w + sx))
    return tuple(maps)


def vignette(img: Frame, strength: float) -> Frame:
    """Darken toward the corners: 1 at the centre, 1 - strength at the corners, on a smooth (r^2.2) falloff."""
    if strength <= 0:
        return img
    return (img * _falloff(*img.shape[:2], strength)).astype(np.float32, copy=False)


@lru_cache(maxsize=4)
def _falloff(h: int, w: int, strength: float) -> np.ndarray:
    _, _, r = _radial(h, w)
    return (1 - strength * np.clip(r, 0, 1) ** 2.2)[..., None].astype(np.float32)


def grain(img: Frame, amount: float, seed: int = 0) -> Frame:
    """Film grain: one of a few cached noise fields per size (by `seed`), so it moves every frame and costs nothing."""
    if amount <= 0:
        return img
    out = img + amount * _noise(*img.shape[:2], seed % 6)
    np.clip(out, 0.0, 1.0, out=out)
    return out


@lru_cache(maxsize=12)
def _noise(h: int, w: int, k: int) -> np.ndarray:
    return np.random.default_rng(k).standard_normal((h, w, 1), dtype=np.float32)


def finish(frame: np.ndarray, look: Look = ETHEREAL, seed: int = 0) -> np.ndarray:
    """One frame through the whole look, in the order a camera would: lift the blacks, bloom, fringe, vignette,
    grain. Takes and returns uint8 RGB (or float 0-1 in, float out)."""
    as_bytes = frame.dtype == np.uint8
    img = frame.astype(np.float32) * (1 / 255) if as_bytes else frame.astype(np.float32)
    if any(look.lift):
        img += np.asarray(look.lift, dtype=np.float32)
    img = bloom(img, look)
    img = aberration(img, look.aberration)
    if look.vignette > 0:
        img *= _falloff(*img.shape[:2], look.vignette)
    if look.grain > 0:
        img += look.grain * _noise(*img.shape[:2], seed % 6)
    np.clip(img, 0.0, 1.0, out=img)
    if not as_bytes:
        return img
    img *= 255
    img += 0.5
    return img.astype(np.uint8)


def finish_video(src: str | Path, dst: str | Path, look: Look = ETHEREAL, crf: int = 18) -> int:
    """A whole render through `finish`, frame by frame (PyAV, which Manim already depends on). Grain changes every
    frame, as film's does. Returns the number of frames."""
    import av

    n = 0
    with av.open(str(src)) as box, av.open(str(dst), "w") as out:
        vin = box.streams.video[0]
        vout = out.add_stream("libx264", rate=vin.average_rate)
        vout.width, vout.height, vout.pix_fmt = vin.codec_context.width, vin.codec_context.height, "yuv420p"
        vout.options = {"crf": str(crf), "preset": "medium"}
        for frame in box.decode(vin):
            img = finish(frame.to_ndarray(format="rgb24"), look, seed=n)
            for packet in vout.encode(av.VideoFrame.from_ndarray(img, format="rgb24")):
                out.mux(packet)
            n += 1
        for packet in vout.encode():
            out.mux(packet)
    return n


def finish_image(src: str | Path, dst: str | Path, look: Look = ETHEREAL) -> None:
    from PIL import Image

    with Image.open(src) as im:
        Image.fromarray(finish(np.asarray(im.convert("RGB")), look)).save(dst)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m amanim.post", description="Put a render through a look.")
    ap.add_argument("src", type=Path, help="a video (.mp4, .mov) or an image (.png, .jpg)")
    ap.add_argument("dst", type=Path)
    ap.add_argument("--look", choices=sorted(LOOKS), default="ethereal")
    ap.add_argument("--bloom", type=float, help="override the look's bloom strength")
    a = ap.parse_args(argv)
    look = LOOKS[a.look] if a.bloom is None else replace(LOOKS[a.look], bloom=a.bloom)
    if a.src.suffix.lower() in (".png", ".jpg", ".jpeg"):
        finish_image(a.src, a.dst, look)
    else:
        print(f"{finish_video(a.src, a.dst, look)} frames -> {a.dst}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
