"""Plots that compute something are tested as the mathematics they compute."""

import numpy as np
import pytest
from manim import ValueTracker

from amanim import live_graph, mathieu_stable, mathieu_trace, phase_portrait, plot_axes, rk4


def test_rk4_closes_a_harmonic_orbit_after_one_period():
    ts, xs = rk4(lambda x, t: (x[1], -x[0]), (1.0, 0.0), 2 * np.pi, dt=0.01)
    assert ts[-1] == pytest.approx(2 * np.pi)
    assert xs[-1] == pytest.approx([1.0, 0.0], abs=1e-8)
    assert np.allclose(xs[:, 0] ** 2 + xs[:, 1] ** 2, 1.0, atol=1e-8)       # energy conserved along the way


def test_rk4_decays_at_the_damping_rate():
    # x'' + 2 gamma x' + x = 0 with x(0) = 1, x'(0) = gamma has x(t) = e^{-gamma t} (cos wd t + (2 gamma / wd) sin wd t),
    # wd = sqrt(1 - gamma^2): the constants come from x(0) = C and x'(0) = -gamma C + wd D.
    gamma = 0.2
    ts, xs = rk4(lambda x, t: (x[1], -x[0] - 2 * gamma * x[1]), (1.0, gamma), 10.0, dt=0.01)
    wd = np.sqrt(1 - gamma ** 2)
    exact = np.exp(-gamma * ts) * (np.cos(wd * ts) + (2 * gamma / wd) * np.sin(wd * ts))
    assert xs[:, 0] == pytest.approx(exact, abs=1e-7)


@pytest.mark.parametrize("q, a, stable", [
    (0.90, 0.0, True), (0.915, 0.0, False),          # the edge on the q axis: beta = 1 at q = 0.908046
    (0.5, -0.10, True), (0.5, -0.15, False),         # lower edge a0(q) = -q^2/2 + 7q^4/128 ~ -0.1216 at q = 0.5
    (0.5, 0.40, True), (0.5, 0.55, False),           # upper edge b1(q) = 1 - q - q^2/8 + q^3/64 ~ 0.4707
    (0.0, 0.5, True), (0.0, -0.1, False),            # no drive: bounded exactly when a > 0
])
def test_mathieu_stability_matches_the_series_for_its_edges(q, a, stable):
    assert mathieu_stable(a, q) is stable


def test_mathieu_trace_with_no_drive_is_two_cos_pi_root_a():
    for a in (0.25, 0.81, 2.0):
        assert mathieu_trace(a, 0.0) == pytest.approx(2 * np.cos(np.pi * np.sqrt(a)), abs=1e-6)


def test_phase_portrait_stops_where_a_trajectory_leaves_the_axes():
    ax = plot_axes((-2, 2, 1), (-2, 2, 1))
    group = phase_portrait(ax, lambda x, t: (x[0], x[1]), [(0.5, 0.5)], t_end=5.0)   # straight out, exponentially
    _, xs = group.paths[0]
    assert np.all(np.abs(xs) <= 2.0 + 1e-9) and len(xs) < 500


def test_live_graph_follows_its_tracker():
    ax = plot_axes((0, 1, 0.5), (0, 3, 1))
    k = ValueTracker(1.0)
    g = live_graph(ax, lambda x, k: k * x, k)
    before = g.get_end().copy()
    k.set_value(2.0)
    g.update()
    after = g.get_end()
    assert after[1] - ax.c2p(1, 0)[1] == pytest.approx(2 * (before[1] - ax.c2p(1, 0)[1]), rel=1e-6)


def test_mathieu_trace_on_a_grid_matches_point_by_point():
    a = np.array([[-0.1, 0.0], [0.4, 0.55]])
    q = np.array([[0.5, 0.9], [0.5, 0.5]])
    grid = mathieu_trace(a, q)
    assert grid.shape == (2, 2)
    for i in range(2):
        for j in range(2):
            assert grid[i, j] == pytest.approx(mathieu_trace(float(a[i, j]), float(q[i, j])))
