"""The views are geometry, so they're tested as geometry: angles to the normal, dot products, what's drawn at 90°."""

import numpy as np
import pytest
from manim import DEGREES, ThreeDCamera

from amanim import (View, apparent_angle, edge_on_view, facing, oblique_view, orbit_to, plane_basis, plane_patch,
                    project, right_angle_3d, split_parallelogram, vec3, view_direction)
from amanim.threed import screen_axes

NORMALS = [(1, 1, 1), (1, 1, -1), (0, 0, 1), (1, 0, 0), (0, 1, 0), (2, -1, 0.5), (-1, 3, 2)]


def angle(u, v) -> float:
    u, v = np.asarray(u, float), np.asarray(v, float)
    return float(np.arccos(np.clip(u @ v / np.linalg.norm(u) / np.linalg.norm(v), -1, 1)))


def test_view_direction_is_where_manims_camera_sits():
    cam = ThreeDCamera(focal_distance=1e6)          # orthographic, for comparing directions
    for phi, theta in ((60, -20), (75, -110), (30, 45), (90, -90), (120, 10)):
        cam.set_phi(phi * DEGREES)
        cam.set_theta(theta * DEGREES)
        cam.reset_rotation_matrix()
        d = view_direction(View(phi * DEGREES, theta * DEGREES))
        assert np.allclose(cam.project_points(d.reshape(1, 3))[0, :2], 0, atol=1e-6)   # straight at the camera
        right, up = screen_axes(View(phi * DEGREES, theta * DEGREES))
        assert np.allclose(cam.project_points(np.array([right, up]))[:, :2], [[1, 0], [0, 1]], atol=1e-6)
        v = np.array([0.3, -1.2, 0.7])
        assert np.allclose(project(v, View(phi * DEGREES, theta * DEGREES)), cam.project_points(v.reshape(1, 3))[0, :2])


@pytest.mark.parametrize("n", NORMALS)
def test_oblique_view_sits_54_degrees_off_the_normal(n):
    view = oblique_view(n)
    off = angle(view_direction(view), n)
    assert min(off, np.pi - off) == pytest.approx(54 * DEGREES, abs=1e-9)
    assert facing(n, view) == pytest.approx(np.cos(54 * DEGREES))
    assert 0 <= view.phi <= np.pi


def test_oblique_view_takes_any_angle():
    for a in (20, 40, 70):
        assert facing((1, 1, 1), oblique_view((1, 1, 1), angle=a * DEGREES)) == pytest.approx(np.cos(a * DEGREES))


def test_the_guessed_angle_that_hid_the_row_space_is_inside_it():
    # The four-subspaces clip's first "nice" view: phi 68, theta -62. It looks along R(A^T), so the plane drew as a line.
    assert facing((1, 1, 1), View(68 * DEGREES, -62 * DEGREES)) < 0.01
    assert facing((1, 1, 1), oblique_view((1, 1, 1))) > 0.5


@pytest.mark.parametrize("n", NORMALS)
def test_edge_on_view_looks_along_the_plane(n):
    view = edge_on_view(n)
    d = view_direction(view)
    assert d @ np.asarray(n, float) == pytest.approx(0, abs=1e-9)
    # the normal is drawn at its full length
    assert np.linalg.norm(project(n, view)) == pytest.approx(np.linalg.norm(n))


@pytest.mark.parametrize("n", NORMALS)
def test_edge_on_view_shows_the_right_angle_as_one(n):
    b1, b2 = plane_basis(n)
    for u in (b1, b2, b1 + 2 * b2, np.asarray(n, float) + b1):     # the last isn't in the plane: its in-plane part is used
        view = edge_on_view(n, u)
        d = view_direction(view)
        u_in = u - (u @ np.asarray(n, float)) / (np.asarray(n, float) @ np.asarray(n, float)) * np.asarray(n, float)
        assert d @ np.asarray(n, float) == pytest.approx(0, abs=1e-9)
        assert d @ u_in == pytest.approx(0, abs=1e-9)
        assert apparent_angle(n, u_in, view) == pytest.approx(np.pi / 2, abs=1e-9)
        # and from an oblique view the same right angle is drawn some other size
    assert abs(apparent_angle(n, b1 + b2, oblique_view(n)) - np.pi / 2) > 1 * DEGREES


def test_plane_basis_is_orthonormal_level_and_right_handed():
    for n in NORMALS:
        b1, b2 = plane_basis(n)
        nh = np.asarray(n, float) / np.linalg.norm(n)
        assert np.allclose([b1 @ b1, b2 @ b2, b1 @ b2, b1 @ nh, b2 @ nh], [1, 1, 0, 0, 0], atol=1e-12)
        assert np.allclose(np.cross(b1, b2), nh)
        if np.hypot(nh[0], nh[1]) > 1e-9:
            assert b1[2] == pytest.approx(0)


def test_plane_patch_lies_in_its_plane():
    n = np.array([1.0, 1.0, -1.0])
    patch = plane_patch(n, size=4)
    for f in patch.get_family():
        if f.has_points():
            assert np.allclose(f.points @ n, 0, atol=1e-9)
    assert patch.sheet.width > 0 and len(patch.grid) == 12


def test_right_angle_3d_is_square_in_the_edge_on_view():
    n = np.array([1.0, 1.0, 1.0])
    b1, _ = plane_basis(n)
    corner = right_angle_3d(n, b1)
    p = corner.get_anchors()
    legs = (p[0] - p[1], p[-1] - p[1])
    assert legs[0] @ legs[1] == pytest.approx(0, abs=1e-9)
    assert apparent_angle(*legs, edge_on_view(n, b1)) == pytest.approx(np.pi / 2)


def test_split_parallelogram_closes_and_refuses_parts_that_dont_add_up():
    v, a = np.array([2.0, 0.0, 1.0]), np.array([1.0, -1.0, 0.0])
    group = split_parallelogram(v, a, v - a)
    for side in group.sides:
        assert np.allclose(side.get_end(), v)
    with pytest.raises(ValueError):
        split_parallelogram(v, a, a)


def test_orbit_to_stops_on_the_goal_going_the_asked_way():
    for now, goal in ((0.3, 2.0), (2.0, 0.3), (-1.0, 3.0)):
        for direction in (1, -1):
            for turns in (0, 1):
                end = orbit_to(now, goal, turns=turns, direction=direction)
                assert np.cos(end - goal) == pytest.approx(1)
                assert np.sign(end - now) == direction
                assert abs(end - now) == pytest.approx((abs(end - now) % (2 * np.pi)) + 2 * np.pi * turns)


def test_vec3_points_where_it_should_in_every_style():
    v = np.array([1.0, 2.0, -0.5])
    for style in ("line", "flat"):
        arrow = vec3(v, color="#ffffff", style=style)
        pts = np.vstack([f.points for f in arrow.get_family() if f.has_points()])
        far = pts[np.argmax(pts @ v)]
        assert np.allclose(far, v, atol=1e-6)
    with pytest.raises(ValueError):
        vec3(v, style="nope")


# ---------- palette arithmetic (amanim.palette), against published reference values ----------

def test_contrast_ratio_matches_wcag():
    from amanim import contrast_ratio
    assert contrast_ratio("#000000", "#ffffff") == pytest.approx(21)
    assert contrast_ratio("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)


def test_delta_e_matches_sharmas_test_data():
    from amanim.palette import delta_e, delta_e_lab, lab
    # Pairs 1, 7, 17, 25, and 34 of Sharma, Wu & Dalal (2005), Table 1: Lab in, CIEDE2000 out.
    for lab1, lab2, expected in (((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425),
                                 ((50, 0, 0), (50, -1, 2), 2.3669),
                                 ((50, 2.5, 0), (73, 25, -18), 27.1492),
                                 ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
                                 ((90.8027, -2.0831, 1.4410), (91.1528, -1.6435, 0.0447), 1.4441)):
        assert delta_e_lab(lab1, lab2) == pytest.approx(expected, abs=1e-4)
    assert lab("#ffffff") == pytest.approx((100, 0, 0), abs=0.02)
    assert delta_e("#123456", "#123456") == 0
    assert delta_e("#E88C2A", "#B5651D") < delta_e("#E88C2A", "#4A7FA5")


def test_confusable_finds_an_alias():
    from amanim import confusable
    pairs = confusable({"flow": "#4A7FA5", "warn": "#4A7FA5", "good": "#5cc08a"})
    assert pairs[0][:2] == ("flow", "warn") and pairs[0][2] == 0


def test_clear_view_spreads_the_basis_like_an_isometric_drawing():
    from amanim import clear_view
    from amanim.threed import _screen_angle
    view = clear_view(*np.eye(3))
    flat = [project(e, view) for e in np.eye(3)]
    # Isometric is the best possible: the three axes drawn 60° apart as lines (120° as arrows).
    assert min(_screen_angle(a, b) for i, a in enumerate(flat) for b in flat[i + 1:]) > 50 * DEGREES


def test_clear_view_unstacks_columns_a_nice_angle_stacks():
    from amanim import clear_view
    from amanim.threed import _screen_angle
    A = np.array([[1.0, 0.5, 0.0], [0.0, 1.2, 0.4], [0.3, 0.0, 1.0]])
    guessed = View(65 * DEGREES, -40 * DEGREES)        # the gallery's first try: A e1 and A e2 nearly one line
    cols = list(A.T)

    def spread(view):
        flat = [project(c, view) for c in cols]
        return min(_screen_angle(a, b) for i, a in enumerate(flat) for b in flat[i + 1:])

    assert spread(guessed) < 15 * DEGREES
    assert spread(clear_view(*np.eye(3), *cols)) > 30 * DEGREES


def test_oblique_view_can_also_keep_vectors_readable():
    # Node space of the four-subspaces clip: the plain oblique view draws x = (2, 0, 1) as a stub.
    n, x = np.array([1.0, 1.0, 1.0]), np.array([2.0, 0.0, 1.0])
    xn = (x @ n) / (n @ n) * n
    plain, shown = oblique_view(n), oblique_view(n, show=[x, x - xn, xn])
    off = angle(view_direction(shown), n)
    assert min(off, np.pi - off) == pytest.approx(54 * DEGREES, abs=1e-9)     # still shows the plane as a plane
    keep = lambda view: np.linalg.norm(project(x, view)) / np.linalg.norm(x)  # noqa: E731
    assert keep(shown) > 1.5 * keep(plain)                                   # 0.64 against 0.40
    assert 10 * DEGREES <= shown.phi <= 85 * DEGREES


def test_nudge_moves_a_point_on_screen_and_nowhere_else():
    from amanim import nudge
    for view in (View(30 * DEGREES, -32 * DEGREES), View(82 * DEGREES, -84 * DEGREES)):
        p = np.array([1.0, 1.0, 1.0])
        assert np.allclose(project(p + nudge(view, right=0.3, up=-0.4), view) - project(p, view), [0.3, -0.4])
