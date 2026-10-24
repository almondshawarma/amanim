"""Cold-plasma waves along B and Faraday rotation, each checked against something the code didn't use to get it."""

import numpy as np
import pytest
from scipy import constants as k

from amanim import lorentz_path
from amanim.plasma import (
    C_RM, accumulated_phase, circular_parts, cutoffs, cyclotron_frequency, faraday_angle, faraday_angle_hf,
    linear_from_circular, linear_from_phases,
    n_rl, n_squared_rl, plasma_frequency, rotation,
)


def test_practical_formulas_match_the_textbook_anchors():
    # f_pe ≈ 8.98 √n_e Hz and f_ce ≈ 28.0 GHz/T (Aman's anchor cards)
    assert plasma_frequency(1e18) / (2 * np.pi) == pytest.approx(8.98 * np.sqrt(1e18), rel=1e-3)
    assert cyclotron_frequency(1.0) / (2 * np.pi) == pytest.approx(28.0e9, rel=2e-3)


def test_the_rotation_measure_constant_is_the_textbook_2_63e_13():
    assert C_RM == pytest.approx(2.63e-13, rel=3e-3)


def test_no_plasma_is_vacuum_and_far_above_everything_too():
    r, l = n_rl(5.0, 0.0, 1.0)
    assert (r, l) == (pytest.approx(1.0), pytest.approx(1.0))
    r, l = n_rl(1e6, 1.0, 1.0)
    assert r == pytest.approx(1.0, abs=1e-9) and l == pytest.approx(1.0, abs=1e-9)


def test_cutoffs_are_where_the_index_goes_through_zero():
    wp, wc = 1.3, 0.8
    w_r, w_l = cutoffs(wp, wc)
    r2, _ = n_squared_rl(w_r, wp, wc)
    _, l2 = n_squared_rl(w_l, wp, wc)
    assert r2 == pytest.approx(0, abs=1e-12) and l2 == pytest.approx(0, abs=1e-12)
    assert w_r > w_l                                     # the R cutoff is the higher one


def test_the_r_wave_resonates_at_the_cyclotron_frequency():
    r2_low, _ = n_squared_rl(0.999, 0.5, 1.0)            # just below omega_c
    assert r2_low > 100


def test_above_the_cyclotron_frequency_the_l_wave_is_slower():
    r, l = n_rl(3.0, 1.0, 1.0)
    assert l > r                                         # so the plane turns the way the R wave (and electrons) turn


def test_the_exact_angle_tends_to_the_lambda_squared_law_at_high_frequency():
    wp, wc, length = 1.0, 0.5, 10.0
    for w, tol in ((20.0, 0.02), (100.0, 1e-3)):
        assert faraday_angle(w, wp, wc, length, c=1.0) == pytest.approx(faraday_angle_hf(w, wp, wc, length, c=1.0),
                                                                        rel=tol)
    # and in SI the high-frequency form is exactly C_RM λ² n_e B L
    n_e, B, L, lam = 1e20, 0.5, 2.0, 118.8e-6
    w = 2 * np.pi * k.c / lam
    assert faraday_angle_hf(w, plasma_frequency(n_e), cyclotron_frequency(B), L) == pytest.approx(
        rotation(lam, n_e, B, L), rel=1e-12)


def test_a_far_infrared_beam_through_a_tokamak_turns_about_20_degrees():
    # n_e = 1e20 m^-3, B_par = 0.5 T over 2 m, at 118.8 um: psi ≈ 0.37 rad; the exact angle agrees to 0.1%
    lam, n_e, B, L = 118.8e-6, 1e20, 0.5, 2.0
    psi = rotation(lam, n_e, B, L)
    assert psi == pytest.approx(0.371, rel=0.01)
    w = 2 * np.pi * k.c / lam
    assert faraday_angle(w, plasma_frequency(n_e), cyclotron_frequency(B), L) == pytest.approx(psi, rel=1e-3)


def test_half_r_plus_half_l_is_a_line_turned_by_half_the_phase_slip():
    k_r, k_l, w = 2.0, 2.6, 3.0
    for z in (0.0, 0.7, 3.1):
        psi = (k_l - k_r) * z / 2
        for t in np.linspace(0, 2, 9):
            e = linear_from_circular(t, z, k_r, k_l, w)
            along = np.array([np.cos(psi), np.sin(psi)])
            assert abs(e[0] * along[1] - e[1] * along[0]) < 1e-12        # always on the line at angle psi
            r, lv = circular_parts(t, z, k_r, k_l, w)
            assert np.allclose(r + lv, e)


def test_through_vacuum_plasma_vacuum_the_plane_turns_only_inside():
    x = np.linspace(-3, 6, 9001)
    inside = (x > 0) & (x < 3)
    k_r = accumulated_phase(x, lambda xx: np.where((xx > 0) & (xx < 3), 3.6, 4.0))
    k_l = accumulated_phase(x, lambda xx: np.where((xx > 0) & (xx < 3), 3.9, 4.0))
    psi = (k_l - k_r) / 2
    assert np.allclose(psi[x <= 0], 0, atol=1e-3)                      # nothing before the plasma
    assert psi[x >= 3] == pytest.approx(0.3 * 3 / 2, abs=2e-3)          # (Δk/2)·L after it, and constant
    assert np.all(np.diff(psi[inside]) >= 0)
    e = linear_from_phases(0.4, k_r, k_l)
    along = np.stack([np.cos(psi), np.sin(psi)], axis=-1)
    assert np.allclose(e[:, 0] * along[:, 1] - e[:, 1] * along[:, 0], 0, atol=1e-12)


def test_the_r_wave_turns_the_way_the_electrons_gyrate():
    # an electron (q/m < 0) in B along +z: its angular momentum about z is positive (counter-clockwise)
    pos, vel, _ = lorentz_path(-1.0, B=(0, 0, 1.0), v0=(1.0, 0, 0), dt=0.01, steps=200)
    lz = np.cross(pos[50] - pos[:, :].mean(axis=0), vel[50])[2]
    assert lz > 0
    # the R half at fixed z: its angle increases with t (counter-clockwise)
    r0, _ = circular_parts(0.0, 0.0, 1.0, 1.0, 1.0)
    r1, _ = circular_parts(0.1, 0.0, 1.0, 1.0, 1.0)
    assert np.cross(np.append(r0, 0), np.append(r1, 0))[2] > 0
