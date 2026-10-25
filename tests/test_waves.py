"""Waves tied to what they touch: pinned ends, packets that flow into and out of a point, and the reveal's timing."""

import numpy as np
import pytest
from manim import Circle, ValueTracker, VGroup

from amanim import diagram, photon, pulse, sine_path, wave_packet
from amanim.waves import node_taper


def test_a_pinned_end_stays_on_the_axis_whatever_the_phase():
    for phase in (0.0, 0.7, 2.1, 4.0):
        w = sine_path((0, 0), (3, 0), wavelength=0.5, amp=0.2, phase=phase, snap=False, pin=(True, True))
        pts = w.points
        assert abs(pts[0][1]) < 1e-9 and abs(pts[-1][1]) < 1e-9          # tied to both walls
        assert np.abs(pts[:, 1]).max() > 0.15                            # and still a full wave in between
    free = sine_path((0, 0), (3, 0), wavelength=0.5, amp=0.2, phase=1.0, snap=False)
    assert abs(free.points[0][1]) > 0.1                                   # unpinned, the end flaps


def test_the_taper_reaches_full_height_half_a_wavelength_from_the_node():
    x = np.array([0.0, 0.1, 0.25, 0.5])
    assert node_taper(x, 0.0, 0.25).tolist() == pytest.approx([0.0, 0.352, 1.0, 1.0])


def test_a_packet_flows_into_a_point_and_out_of_one():
    wall = (1.0, 0.0)
    into = wave_packet((0.6, 0), (1, 0), wavelength=0.3, length=2.4, amp=0.2, absorb_at=wall).points
    assert into[:, 0].max() == pytest.approx(1.0) and abs(into[-1][1]) < 1e-9   # nothing past the wall; a node at it
    out = wave_packet((1.4, 0), (1, 0), wavelength=0.3, length=2.4, amp=0.2, emit_from=wall).points
    assert out[:, 0].min() == pytest.approx(1.0) and abs(out[0][1]) < 1e-9
    gone = wave_packet((-3, 0), (1, 0), length=2.4, emit_from=wall)
    assert len(gone.points) == 0                                          # not out yet: nothing to draw
    far = wave_packet((-3, 0), (1, 0), length=2.4, absorb_at=wall).points
    assert far[:, 0].max() == pytest.approx(-1.8)                         # not there yet: no line out to the wall


def test_a_diagram_pins_its_photons_only_at_vertices():
    tag = lambda t, c, s: Circle(radius=0.1)
    d = diagram({"a": (0, 0)}, [((-2, 1), "a", "photon", "g"), ((-2, -1), "a", "fermion", "e")], tex=tag,
                halos={"fermion": {"max_op": 0.2}})
    g, e = d.edges
    assert g.pins == (False, True)
    assert e.halo is not None and g.halo is None
    assert np.allclose(g.line.points[-1], g.end, atol=1e-9)                # ends exactly on its vertex
    assert photon((0, 0), (2, 0)).points[0][1] == pytest.approx(0, abs=1e-9)


def test_reveal_flashes_a_vertex_only_when_a_line_arrives():
    tag = lambda t, c, s: Circle(radius=0.1)
    d = diagram({"a": (0, 0), "b": (2, 0)}, [((-2, 1), "a", "fermion", "e"), ("a", "b", "fermion"),
                                              ("b", (4, 1), "fermion", "e")], tex=tag)
    r = d.reveal(line_time=1.0)
    assert r.run_time > 1.0                                               # lines follow one another


def test_pulse_keeps_each_layer_s_share():
    clock = ValueTracker(0.0)
    g = VGroup(Circle().set_fill(opacity=0.4), Circle().set_fill(opacity=0.1))
    upd = pulse(g, clock, rate=1.0, depth=0.5)
    upd(g)
    a, b = g[0].get_fill_opacity(), g[1].get_fill_opacity()
    assert a / b == pytest.approx(4.0)
    clock.set_value(0.75)                                                 # sin at its minimum: the dimmest moment
    upd(g)
    assert g[0].get_fill_opacity() == pytest.approx(0.4 * 0.5)


def test_pulse_survives_a_fade_in():
    # FadeIn starts a mobject at opacity 0; a pulse that read its opacities then would keep it invisible forever
    clock = ValueTracker(0.25)                                            # sin at its peak: full brightness
    g = VGroup(Circle().set_fill(opacity=0.4))
    upd = pulse(g, clock, depth=0.5)
    g.set_fill(opacity=0.0)                                               # what FadeIn does first
    upd(g)
    assert g[0].get_fill_opacity() == pytest.approx(0.4)


def test_a_pulse_fades_through_its_gain_and_keeps_pulsing():
    # the way to bring a pulsing, moving mobject in without FadeIn (which would freeze its updaters)
    clock, appear = ValueTracker(0.25), ValueTracker(0.0)
    g = VGroup(Circle().set_fill(opacity=0.4))
    upd = pulse(g, clock, depth=0.5, gain=appear.get_value)
    upd(g)
    assert g[0].get_fill_opacity() == pytest.approx(0.0)
    appear.set_value(0.5)
    upd(g)
    assert g[0].get_fill_opacity() == pytest.approx(0.2)
    clock.set_value(0.75)                                                 # dimmest moment, still half faded
    upd(g)
    assert g[0].get_fill_opacity() == pytest.approx(0.4 * 0.5 * 0.5)


def test_a_fader_scales_a_redrawn_mobject_without_stopping_it():
    from manim import always_redraw
    from amanim import fader
    pos, show = ValueTracker(0.0), ValueTracker(0.0)
    m = always_redraw(lambda: Circle().set_stroke(opacity=0.8).move_to((pos.get_value(), 0, 0)))
    m.add_updater(fader(m, show.get_value))
    pos.set_value(2.0), show.set_value(0.5)
    m.update()
    assert m.get_center()[0] == pytest.approx(2.0)          # it kept moving
    assert m.get_stroke_opacity() == pytest.approx(0.4)     # at half its own opacity


def test_pulse_factor_spans_its_depth():
    from amanim import pulse_factor
    ks = [pulse_factor(t, rate=2.0, depth=0.3) for t in np.linspace(0, 1, 401)]
    assert max(ks) == pytest.approx(1.0) and min(ks) == pytest.approx(0.7)
