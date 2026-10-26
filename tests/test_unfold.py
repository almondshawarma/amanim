"""Diagram.unfold draws a process along its time axis on the clock: lines into a vertex arrive together, a vertex
appears and flashes when "now" reaches it, Compton's u-channel emits before it absorbs, and waves travel from the
first frame (so nothing snaps when flow() starts)."""

import numpy as np
import pytest
from manim import ValueTracker

from amanim import diagram


def compton(which: str):
    """The two tree-level Compton diagrams as mnemosyne's compton-light lays them out (time runs left to right)."""
    if which == "s":   # absorb at a, then emit at b
        return diagram({"a": (-1.0, 0.0), "b": (1.0, 0.0)}, [
            ((-2.3, -1.5), "a", "fermion", r"e^-"), ((-2.3, 1.5), "a", "photon", r"\gamma"),
            ("a", "b", "fermion"),
            ("b", (2.3, -1.5), "fermion", r"e^-"), ("b", (2.3, 1.5), "photon", r"\gamma'")])
    return diagram({"a": (-1.0, 0.0), "b": (1.0, 0.0)}, [     # emit gamma' at a, then absorb gamma at b
        ((-2.3, -1.5), "a", "fermion", r"e^-"), ((-2.3, 1.5), "b", "photon", r"\gamma"),
        ("a", "b", "fermion"),
        ("b", (2.3, -1.5), "fermion", r"e^-"), ("a", (2.3, 1.5), "photon", r"\gamma'")])


def drawn(edge) -> float:
    """How much of an edge is drawn, from its path's length now against its full length (0 when invisible)."""
    path = edge.line[0] if len(edge.line.submobjects) else edge.line
    if path.get_stroke_opacity() == 0:
        return 0.0
    pts = path.points[:, :2]
    length = float(np.sum(np.linalg.norm(np.diff(pts, axis=0), axis=1)))
    return length


def step(group, clock: ValueTracker, t: float) -> None:
    clock.set_value(t)
    for m in group.get_family():
        m.update(0)


def test_lines_into_a_vertex_arrive_together_and_lines_out_leave_together():
    d = compton("s")
    clock = ValueTracker(0.0)
    g = d.unfold(clock, start=0.0, speed=1.0)
    e_in, g_in, internal, e_out, g_out = d.edges
    step(g, clock, 0.65)                                   # halfway to a (1.3 units of time from the legs' ends)
    assert drawn(e_in) > 0 and drawn(g_in) > 0
    assert drawn(internal) == 0 and drawn(e_out) == 0 and drawn(g_out) == 0
    step(g, clock, 1.3 + 2.0 + 0.5)                        # past b: both outgoing lines are on their way, together
    assert drawn(e_out) > 0 and drawn(g_out) > 0
    full = compton("s")
    assert drawn(e_out) / drawn(full.edges[3]) == pytest.approx(0.5 / 1.3, abs=0.03)


def test_a_vertex_appears_and_flashes_only_when_now_reaches_it():
    d = compton("s")
    clock = ValueTracker(0.0)
    g = d.unfold(clock, start=0.0, speed=1.0)
    flashes = g[1]
    step(g, clock, 1.2)                                    # a is at time 1.3
    assert d.dots["a"].get_fill_opacity() == 0
    assert all(m.get_fill_opacity() == 0 for m in flashes[0])
    step(g, clock, 1.45)
    assert d.dots["a"].get_fill_opacity() > 0.5
    assert max(m.get_fill_opacity() for m in flashes[0]) > 0
    assert d.dots["b"].get_fill_opacity() == 0             # b only at 3.3


def test_the_u_channel_emits_before_it_absorbs():
    d = compton("u")
    clock = ValueTracker(0.0)
    g = d.unfold(clock, start=0.0, speed=1.0)
    _, g_in, _, _, g_out = d.edges
    step(g, clock, 2.0)                                    # after a (1.3), before b (3.3)
    assert drawn(g_out) > 0                                # gamma' has left a ...
    assert drawn(g_in) < drawn(compton("u").edges[1])      # ... while gamma is still on its way to b
    assert d.dots["b"].get_fill_opacity() == 0


def test_waves_travel_while_they_draw_and_flow_adds_no_second_mover():
    d = compton("s")
    clock = ValueTracker(0.0)
    g = d.unfold(clock, start=0.0, speed=1.0)
    g_in = d.edges[1]
    step(g, clock, 2.0)
    first = g_in.line.points.copy()
    step(g, clock, 2.1)                                    # fully drawn now: the wave still moves
    assert not np.allclose(first, g_in.line.points)
    n = len(g_in.line.updaters)
    d.flow(clock)
    assert len(g_in.line.updaters) == n                    # flow leaves unfolded waves alone


def test_before_it_starts_nothing_is_visible():
    d = compton("u")
    clock = ValueTracker(0.0)
    g = d.unfold(clock, start=5.0, speed=1.0)
    step(g, clock, 1.0)
    assert all(drawn(e) == 0 for e in d.edges)
    assert all(dot.get_fill_opacity() == 0 for dot in d.dots.values())


def shown(label) -> float:
    """A label's opacity, read from its glyphs (its group has no points of its own)."""
    return max(m.get_fill_opacity() for m in label.family_members_with_points())


def test_a_label_appears_when_its_line_reaches_it():
    d = compton("s")
    clock = ValueTracker(0.0)
    g = d.unfold(clock, start=0.0, speed=1.0, label_fade=0.1)
    e_in, e_out = d.edges[0], d.edges[3]
    step(g, clock, 0.2)                                    # the incoming legs' labels sit at their start: shown
    assert shown(e_in.label) > 0.9
    step(g, clock, 3.6)                                    # the outgoing leg has left b (3.3) but not reached its end
    assert shown(e_out.label) == 0
    step(g, clock, 4.7)                                    # it's there now
    assert shown(e_out.label) > 0.9


def test_a_diagram_is_a_drawable_mobject():
    # Diagram once kept its vertices in `points`, every Mobject's geometry: drawing the whole diagram (unfold adds it
    # to the scene) handed the camera a dict
    d = compton("s")
    assert d.points.shape[1] == 3
    assert set(d.vertices) == {"a", "b"}
    d.get_center()
