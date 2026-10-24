"""The computed parts are physics, so they're tested against the physics."""

import numpy as np
import pytest

from amanim import fermion, lorentz_path, photon, sine_path


def test_lorentz_in_E_alone_is_the_textbook_parabola():
    # q/m = 2, E = 3 ŷ, v0 = 4 x̂: y(t) = ½(q/m)E t², x(t) = 4t
    rs, _vs, ts = lorentz_path(2.0, E=(0, 3, 0), v0=(4, 0, 0), dt=0.001, steps=500)
    assert np.allclose(rs[:, 1], 0.5 * 2 * 3 * ts ** 2, atol=1e-9)
    assert np.allclose(rs[:, 0], 4 * ts, atol=1e-9)


def test_crossed_fields_pass_only_the_speed_E_over_B():
    E, B = (0, 2.0, 0), (0, 0, 0.5)          # E/B = 4
    for speed, straight in ((4.0, True), (3.0, False), (5.0, False)):
        rs, _, _ = lorentz_path(-1.0, E=E, B=B, v0=(speed, 0, 0), dt=0.001, steps=1000)
        assert (abs(rs[-1, 1]) < 1e-6) == straight


def test_a_uniform_B_gives_a_circle_of_the_cyclotron_radius():
    # r = v / (|q/m| B) = 2 / (1 · 0.5) = 4; after a half turn the particle is 2r away
    rs, vs, _ts = lorentz_path(1.0, B=(0, 0, 0.5), v0=(2, 0, 0), dt=0.001, steps=int(np.pi / 0.5 / 0.001))
    assert np.isclose(np.linalg.norm(rs[-1] - rs[0]), 8.0, atol=1e-2)
    assert np.allclose(np.linalg.norm(vs, axis=1), 2.0, atol=1e-6)   # B does no work


def test_fields_may_depend_on_position_and_time_and_stop_ends_the_path():
    rs, _, _ = lorentz_path(1.0, E=lambda r: np.array([0, 1.0 if r[0] < 1 else 0.0, 0]), v0=(1, 0, 0),
                            dt=0.01, steps=1000, stop=lambda r, v, t: r[0] > 3)
    assert rs[-1, 0] > 3 and len(rs) < 1000
    bent = rs[rs[:, 0] > 1.2]
    assert np.allclose(np.diff(bent[:, 1]) / np.diff(bent[:, 0]), (bent[1, 1] - bent[0, 1]) / (bent[1, 0] - bent[0, 0]),
                       atol=1e-6)                                   # straight once out of the field


def test_a_wave_keeps_its_wavelength_unless_snapped():
    exact = sine_path((0, 0), (3.3, 0), wavelength=1.0, amp=0.2, snap=False)
    snapped = sine_path((0, 0), (3.3, 0), wavelength=1.0, amp=0.2, snap=True)
    assert np.isclose(exact.get_end()[1], 0.2 * np.sin(2 * np.pi * 3.3), atol=1e-3)
    assert np.isclose(snapped.get_end()[1], 0.0, atol=1e-6)        # 3.5 half-cycle count → on the axis
    with pytest.raises(ValueError):
        sine_path((0, 0), (1, 0))


def test_fermion_arrow_sits_mid_line_and_flips_for_antiparticles():
    _line, head = fermion((0, 0), (2, 0))
    assert np.isclose(head.get_center()[0], 1.0, atol=0.05)
    tip = max(head.get_vertices(), key=lambda p: p[0])
    _, back = fermion((0, 0), (2, 0), antiparticle=True)
    assert tip[0] > 1.0 and min(back.get_vertices(), key=lambda p: p[0])[0] < 1.0
    p = photon((0, 0), (2, 0))
    assert np.allclose(p.get_start(), (0, 0, 0), atol=1e-6) and np.allclose(p.get_end(), (2, 0, 0), atol=1e-6)
