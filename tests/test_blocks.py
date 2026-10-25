"""The three channel blocks (2026-10-25): magnetostatics, spectral, particles. Each is checked against something its
own code doesn't use: closed forms, conservation laws, invariance theorems."""

import numpy as np
import pytest

from amanim.magnetostatics import MU0, biot_savart, helmholtz, loop, loop_axis_field
from amanim.particles import boris, penning_E, penning_frequencies, penning_modes
from amanim.spectral import fourier_coefficients, hann, inner, partial_sum, peak_frequencies, square_wave

# ---- magnetostatics ----


def test_one_loop_on_axis_matches_the_textbook():
    R, z = 0.1, np.linspace(-0.3, 0.3, 13)
    pts = np.stack([np.zeros_like(z), np.zeros_like(z), z], axis=-1)
    b = biot_savart(pts, [loop(R, n=400)], current=2.0)
    assert np.allclose(b[:, 2], loop_axis_field(R, z, current=2.0), rtol=1e-4)
    assert np.allclose(b[:, :2], 0, atol=1e-12)


def test_biot_savart_converges_at_second_order():
    # the midpoint rule: doubling the pieces should cut the error about four times
    R = 1.0
    exact = loop_axis_field(R, 0.3)
    errs = [abs(biot_savart((0, 0, 0.3), [loop(R, n=n)])[2] - exact) for n in (16, 32, 64)]
    assert 3.5 < errs[0] / errs[1] < 4.5 and 3.5 < errs[1] / errs[2] < 4.5


def test_helmholtz_centre_field_is_the_textbook_value():
    R, N, current = 0.15, 50, 1.2
    b = biot_savart((0, 0, 0), helmholtz(R, n=512), current=current, turns=N)
    assert b[2] == pytest.approx((4 / 5) ** 1.5 * MU0 * N * current / R, rel=1e-4)


def test_helmholtz_spacing_is_the_flattest():
    # at spacing = R the second derivative on axis vanishes, so |B| changes only at fourth order near the centre
    R, z = 1.0, 0.1

    def droop(spacing):
        coils = helmholtz(R, spacing=spacing, n=512)
        return abs(biot_savart((0, 0, z), coils)[2] / biot_savart((0, 0, 0), coils)[2] - 1)

    # the on-axis expansion of a Helmholtz pair: B(z)/B(0) = 1 − (144/125)(z/R)⁴ + O(z⁶)
    assert droop(R) == pytest.approx(144 / 125 * z**4, rel=0.03)
    assert droop(R) < droop(0.8 * R) / 10 and droop(R) < droop(1.2 * R) / 10


def test_the_field_has_no_divergence():
    coils = helmholtz(1.0, n=512)
    p, h = np.array([0.3, -0.2, 0.25]), 1e-4
    terms = [(biot_savart(p + h * e, coils)[i] - biot_savart(p - h * e, coils)[i]) / (2 * h)
             for i, e in enumerate(np.eye(3))]
    assert abs(sum(terms)) < 1e-5 * max(abs(x) for x in terms)    # the three terms cancel: no magnetic monopoles


# ---- spectral ----


def test_sines_of_different_frequency_are_orthogonal():
    x = np.linspace(0, 2 * np.pi, 4001)
    assert inner(np.sin(2 * x), np.sin(3 * x), x) == pytest.approx(0, abs=1e-9)
    assert inner(np.sin(3 * x), np.sin(3 * x), x) == pytest.approx(np.pi, rel=1e-6)


def test_square_wave_coefficients_are_4_over_pi_k_for_odd_k():
    a0, a, b = fourier_coefficients(square_wave, 9, samples=20001)
    k = np.arange(1, 10)
    want = np.where(k % 2 == 1, 4 / (np.pi * k), 0.0)
    assert a0 == pytest.approx(0, abs=1e-3) and np.allclose(a, 0, atol=1e-3)
    assert np.allclose(b, want, atol=2e-3)


def test_parseval_the_energy_is_in_the_coefficients():
    f = lambda x: np.exp(np.sin(x)) - 1.2                       # smooth, so a few terms hold nearly all of it
    a0, a, b = fourier_coefficients(f, 20)
    x = np.linspace(0, 2 * np.pi, 20001)
    mean_square = inner(f(x) ** 2, np.ones_like(x), x) / (2 * np.pi)
    assert mean_square == pytest.approx(a0**2 / 4 + 0.5 * np.sum(a**2 + b**2), rel=1e-6)


def test_gibbs_overshoot_tends_to_nine_percent_of_the_jump():
    a0, a, b = fourier_coefficients(square_wave, 199, samples=200001)
    x = np.linspace(0.0005, 0.3, 6000)
    peak = partial_sum(a0, a, b, x).max()
    assert (peak - 1) / 2 == pytest.approx(0.0895, abs=0.002)  # the Wilbraham–Gibbs constant: (Si(π)/π − 1/2)


def test_hann_is_zero_at_both_ends_and_one_in_the_middle():
    w = hann(101)
    assert w[0] == pytest.approx(0) and w[-1] == pytest.approx(0) and w[50] == pytest.approx(1)


def test_peaks_are_found_between_bins():
    dt, n = 0.01, 3000
    t = np.arange(n) * dt
    s = np.sin(7.3 * t) + 0.5 * np.sin(19.1 * t + 0.4)
    assert np.allclose(peak_frequencies(s, dt, 2), [7.3, 19.1], atol=0.02)


# ---- particles ----


def test_boris_keeps_speed_exactly_in_a_magnetic_field_even_with_a_big_step():
    rs, vs = boris(1.0, None, (0, 0, 1.0), (1, 0, 0), (0, 1, 0), dt=0.5, steps=2000)
    speeds = np.linalg.norm(vs[1:], axis=1)
    assert np.ptp(speeds) < 1e-12 * 1e3


def test_boris_gyrates_at_the_cyclotron_frequency_and_the_right_way():
    q_m, B = 2.0, 1.5
    rs, _ = boris(q_m, None, (0, 0, B), (0, 0, 0), (1, 0, 0), dt=0.001, steps=20000)
    wc = peak_frequencies(rs[:, 0], 0.001, 1)[0]
    assert wc == pytest.approx(q_m * B, rel=2e-3)
    # positive charge, B up: clockwise seen from +z, so starting along +x it curves toward −y
    assert rs[200, 1] < 0


def test_penning_frequencies_obey_the_invariance_theorem():
    f = penning_frequencies(1.0, 10.0, 8.0, 1.0)
    assert f["plus"] + f["minus"] == pytest.approx(f["c"])
    assert f["plus"] * f["minus"] == pytest.approx(f["z"] ** 2 / 2)
    assert f["plus"] ** 2 + f["minus"] ** 2 + f["z"] ** 2 == pytest.approx(f["c"] ** 2)   # Brown–Gabrielse
    assert f["plus"] > f["z"] > f["minus"]
    with pytest.raises(ValueError):
        penning_frequencies(1.0, 1.0, 8.0, 1.0)                 # too little B: not a trap


def test_a_boris_trajectory_in_a_penning_trap_holds_its_three_frequencies():
    q_m, B, V0, d = 1.0, 10.0, 8.0, 1.0
    f = penning_frequencies(q_m, B, V0, d)
    dt = 0.002
    rs, _ = boris(q_m, penning_E(V0, d), (0, 0, B), (0.3, 0.0, 0.2), (0.0, 0.4, 0.0), dt=dt, steps=60000)
    radial = peak_frequencies(rs[:, 0], dt, 2, min_separation=0.5)
    axial = peak_frequencies(rs[:, 2], dt, 1)
    assert radial == pytest.approx([f["minus"], f["plus"]], rel=5e-3)
    assert axial[0] == pytest.approx(f["z"], rel=5e-3)


def test_the_three_eigenmotions_add_up_to_the_true_motion():
    q_m, B, V0, d = 1.0, 10.0, 8.0, 1.0
    f = penning_frequencies(q_m, B, V0, d)
    dt, steps = 0.0005, 8000
    t = np.arange(steps + 1) * dt
    m = penning_modes(q_m, B, V0, d, rho_plus=0.1, rho_minus=0.4, z0=0.25, t=t)
    r_sum = m["plus"] + m["minus"] + m["z"]
    # the sum's starting velocity, from the modes' own derivatives (both circles turn clockwise for q, B > 0)
    v0 = np.array([0.0, -(0.1 * f["plus"] + 0.4 * f["minus"]), 0.0])
    rs, _ = boris(q_m, penning_E(V0, d), (0, 0, B), r_sum[0], v0, dt=dt, steps=steps)
    assert np.max(np.linalg.norm(rs - r_sum, axis=1)) < 5e-3
