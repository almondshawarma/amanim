"""Feynman diagrams: line geometry, the layout builder, time order, and the motion's direction."""

import numpy as np
import pytest
from manim import Square, ValueTracker

from amanim import diagram, gluon, label_spot, ride, scalar, settle
from amanim.feynman import Line


def tag(text, color, size):          # a stand-in for MathTex, so the tests don't need LaTeX
    return Square(side_length=0.3)


S_CHANNEL = ({"a": (-1, 0), "b": (1, 0)}, [
    ((-3, 1.6), "a", "fermion", "e-"), ((-3, -1.6), "a", "antifermion", "e+"),
    ("a", "b", "photon", "gamma"),
    ("b", (3, 1.6), "fermion", "mu-"), ("b", (3, -1.6), "antifermion", "mu+"),
])


def test_a_gluon_starts_and_ends_on_its_vertices_and_loops_on_one_side():
    for phase in (0.0, 1.3):
        g = gluon((0, 0), (3, 0), loop=0.25, radius=0.13, phase=phase)
        pts = g.points
        assert np.allclose(pts[0], (0, 0, 0), atol=1e-9) and np.allclose(pts[-1], (3, 0, 0), atol=1e-9)
    pts = gluon((0, 0), (3, 0), loop=0.25, radius=0.13).points
    assert pts[:, 1].min() >= -1e-6 and pts[:, 1].max() == pytest.approx(0.26, abs=0.01)   # one side, 2r high
    assert np.any(np.diff(pts[:, 0]) < 0)          # it runs backwards in places: real loops, not a wave


def test_a_scalar_is_dashed_between_its_ends():
    s = scalar((0, 0), (2, 0), dash=0.2)
    assert len(s.submobjects) >= 5
    assert s.get_left()[0] == pytest.approx(0, abs=0.05) and s.get_right()[0] == pytest.approx(2, abs=0.05)


def test_labels_sit_outside_the_diagram_and_clear_their_lines():
    d = diagram(*S_CHANNEL, tex=tag)
    e_minus, e_plus, gamma = d.edges[0], d.edges[1], d.edges[2]
    # external legs: past the free end, along the leg (e- comes in from the upper left, e+ from the lower left)
    assert e_minus.label.get_x() < -3 and e_minus.label.get_y() > 1.6
    assert e_plus.label.get_x() < -3 and e_plus.label.get_y() < -1.6
    assert gamma.label.get_y() != pytest.approx(0, abs=0.2)               # off the photon line, not on it
    spot = label_spot(np.array([0.0, 0, 0]), np.array([2.0, 0, 0]), np.array([1.0, -1, 0]), Square(0.4), 0.2)
    assert spot[1] == pytest.approx(0.4)                                   # away from the centre, box clears by buff


def test_edges_come_in_time_order():
    d = diagram(*S_CHANNEL, tex=tag)
    kinds = [e.kind for e in d.in_time_order()]
    assert kinds[:2] == ["fermion", "antifermion"] and kinds[2] == "photon"
    assert d.reveal() is not None


def test_antiparticles_still_flow_forward_in_time():
    d = diagram(*S_CHANNEL, tex=tag)
    clock = ValueTracker(0)
    sparks = d.flow(clock, spacing=10)          # one spark per fermion line
    before = [s[0].get_x() for s in sparks]
    clock.set_value(0.5)
    sparks.update()
    after = [s[0].get_x() for s in sparks]
    assert all(b > a for a, b in zip(before, after, strict=True))       # every spark moved right, e+ and mu+ too


def test_ride_moves_sparks_at_their_speed():
    clock = ValueTracker(0)
    sparks = ride(Line((0, 0, 0), (4, 0, 0)), clock, speed=1.0, n=2)
    x0 = sparks[0].get_x()
    clock.set_value(0.5)
    sparks.update()
    assert sparks[0].get_x() - x0 == pytest.approx(0.5, abs=0.02)


def test_settle_is_fast_out_and_ends_exactly():
    assert settle(0) == 0 and settle(1) == pytest.approx(1)
    assert settle(0.5) > 0.9 and settle(0.1) > 0.4         # most of the way at once, the rest drifts in
