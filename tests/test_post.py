"""The look pass (amanim.post) on synthetic frames whose answers are known."""

import numpy as np
import pytest

from amanim.post import ETHEREAL, NONE, Look, aberration, bloom, bright, finish, vignette


def dot(h: int = 90, w: int = 160, at: tuple[int, int] = (45, 80), value: float = 1.0) -> np.ndarray:
    f = np.zeros((h, w, 3), np.float32)
    f[at[0] - 1:at[0] + 2, at[1] - 1:at[1] + 2] = value
    return f


def test_a_bright_dot_spills_light_into_the_dark_around_it():
    f = dot()
    out = bloom(f, Look(levels=5))
    assert out[45, 80].min() == pytest.approx(1.0)            # the core stays white
    assert out[45, 90].mean() > 0.01                          # 10 px away it's lit
    assert out[45, 90].mean() > out[45, 110].mean() > 0.0     # and fading with distance
    assert out[0, 0].mean() < out[45, 95].mean()


def test_dim_content_does_not_bloom_and_black_stays_black():
    dim = dot(value=0.3)
    assert np.allclose(bloom(dim, ETHEREAL), dim, atol=1e-6)    # under the threshold and its knee
    black = np.zeros((90, 160, 3), np.float32)
    assert bloom(black, ETHEREAL).max() == 0.0


def test_the_threshold_keeps_colour_and_eases_in():
    cyan = np.zeros((1, 1, 3), np.float32) + np.array([0.0, 0.9, 1.0], np.float32)
    b = bright(cyan, threshold=0.55, knee=0.25)[0, 0]
    assert b[0] == 0.0 and b[1] / b[2] == pytest.approx(0.9)  # same hue
    just_under = bright(np.full((1, 1, 3), 0.5, np.float32), 0.55, 0.25)[0, 0, 0]
    assert 0 < just_under < 0.05                               # the knee: a little, not a snap


def test_aberration_pushes_red_out_and_blue_in_at_the_edge():
    f = dot(at=(45, 150))                                      # a white dot near the right edge
    out = aberration(f, 0.03)
    xs = np.arange(160)
    red_x = (out[..., 0].sum(axis=0) * xs).sum() / out[..., 0].sum()
    blue_x = (out[..., 2].sum(axis=0) * xs).sum() / out[..., 2].sum()
    assert red_x > 150 > blue_x
    centre = dot(at=(45, 80))
    assert np.allclose(aberration(centre, 0.03)[44:47, 79:82], centre[44:47, 79:82])   # the centre doesn't fringe


def test_vignette_darkens_the_corners_not_the_centre():
    out = vignette(np.ones((91, 161, 3), np.float32), 0.35)
    assert out[45, 80, 0] == pytest.approx(1.0)
    assert out[0, 0, 0] == pytest.approx(0.65, abs=0.01)


def test_finish_keeps_shape_and_type_and_none_changes_nothing():
    frame = (np.random.default_rng(1).random((72, 128, 3)) * 255).astype(np.uint8)
    out = finish(frame, ETHEREAL)
    assert out.shape == frame.shape and out.dtype == np.uint8
    assert np.array_equal(finish(frame, NONE), frame)
