"""Circuits are physics: the solved currents obey Kirchhoff, and the dots move with the current."""

import numpy as np
import pytest
from manim import Line, ValueTracker

from amanim import branch_currents, flow_dots, resistor


def test_branch_currents_match_the_mesh_solution():
    # mnemosyne's mesh-matrix circuit: R1 = 2 (left), R2 = 4 (right), R3 = 2 (middle), E1 = E2 = 10, + at the top.
    # Nodes: 0 bottom, 1 top. Edges, each oriented bottom -> top: left (E1, R1), middle (R3), right (E2, R2).
    A = [[-1, 1], [-1, 1], [-1, 1]]
    _x, y = branch_currents(A, conductance=[1 / 2, 1 / 2, 1 / 4], sources=[10, 0, 10])
    # Mesh analysis gives I1 = 2 (clockwise, up the left) and I2 = -1 (clockwise, down the right).
    assert y == pytest.approx([2, -3, 1])          # up the left 2 A, down the middle 3 A, up the right 1 A
    assert np.asarray(A, float).T @ y == pytest.approx([0, 0])   # KCL at both nodes


def test_dots_move_with_the_current_and_back_against_it():
    path = Line((0, 0, 0), (4, 0, 0))
    clock = ValueTracker(0)
    fwd = flow_dots(path, clock, current=2.0, n=4)
    back = flow_dots(path, clock, current=-2.0, n=4)
    x_fwd, x_back = fwd[0].get_x(), back[0].get_x()
    clock.set_value(1)
    fwd.update(), back.update()
    step = 0.35 * 2.0                                   # speed x current per unit of clock
    assert fwd[0].get_x() - x_fwd == pytest.approx(step, abs=1e-6)
    assert (back[0].get_x() - x_back) % 4 == pytest.approx(4 - step, abs=1e-6)


def test_resistor_runs_end_to_end():
    r = resistor((0, 0), (3, 0))
    assert np.allclose(r.get_start(), (0, 0, 0)) and np.allclose(r.get_end(), (3, 0, 0))
