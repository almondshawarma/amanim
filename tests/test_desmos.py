"""The translator is checked against Desmos itself: every expected number below was computed by
Desmos (2026-10-31, desmos.com/calculator and /3d, reading Calc.expressionAnalysis or the
expression list) from Aman's own graphs in tests/fixtures/desmos/, and the camera against
how Desmos drew the three axes for the Laplace graph's view."""

from pathlib import Path

import numpy as np

from amanim import desmos
from amanim.threed import project

FIX = Path(__file__).parent / "fixtures" / "desmos"


def graph(name: str) -> desmos.Graph:
    return desmos.read(FIX / f"{name}.txt")


def test_load_takes_the_quoted_string_the_console_prints():
    for name in ("laplace", "lorentz", "penning", "linear_map"):
        state = desmos.load(FIX / f"{name}.txt")
        assert state["version"] == 11
    lorentz = desmos.load(FIX / "lorentz.txt")
    note = next(e["text"] for e in lorentz["expressions"]["list"] if e.get("type") == "text")
    assert '"boost"' in note and "S'" in note and "\n\n" in note       # JS escapes undone


def test_everything_translates():
    for name in ("laplace", "lorentz", "penning", "linear_map"):
        assert graph(name).untranslated == [], name


# |F(s)| at three points, for each of the nine transforms the selector picks (Desmos, complex mode).
LAPLACE = {
    1: (0.294085848838, 0.350233157776, 0.0790569415042),
    2: (0.606273508878, 0.517113060438, 0.285043856275),
    3: (0.4, 0.806399650381, 0.268741924943),
    4: (0.0985030467156, 0.242818602179, 0.0413449115297),
    5: (0.203069233027, 0.358517369691, 0.1490711985),
    6: (0.606530659713, 3.66929666762, 0.135335283237),
    7: (0.294210585314, 2.48516128683, 0.0375352540838),
    8: (0.7997472878, 0.184581821213, 2.049355434),
    9: (0.0479840479556, 0.132981183902, 0.00433229370758),
}


def test_laplace_matches_desmos_for_every_selector():
    ns = graph("laplace").namespace()
    s = np.array([0.5 + 2j, -1.3 + 0.7j, 2 - 3j])
    for sel, expected in LAPLACE.items():
        ns["p"].S_elector = sel
        assert np.allclose(np.abs(ns["F"](s)), expected, rtol=1e-11), sel


def test_laplace_surface_is_a_function_of_u_and_v_only():
    g = graph("laplace")
    surf = next(d for d in g.drawn if d.kind == "surface")
    assert surf.args == ("u", "v") and surf.domain == {"u": ("-5", "5"), "v": ("-5", "5")}
    ns = g.namespace()
    ns["p"].S_elector = 9
    assert np.isclose(ns[surf.name](0.5, 2.0)[2], LAPLACE[9][0])


def test_lorentz_matches_desmos_and_follows_a_tracker():
    class Tracker:                                   # anything with get_value() binds, as a ValueTracker does
        def __init__(self, v): self.v = v
        def get_value(self): return self.v

    ns = graph("lorentz").namespace()
    p = ns["p"]
    p.a_nimation = 0.4
    p.v = Tracker(13_000_000.0)
    expected = {13e6: (1.0009415173123768, 0.9575373576084629, 1.0443456770162907, -1.0764231606570576,
                       -43.05692642628256, 0.6881104601303696),
                200e6: (1.3423847008414211, 0.44684202455339983, 2.2379273771294423, -22.209458371942965,
                        -888.3783348777172, 0.5451157668749519)}
    for v, (gamma, l1, l2, total_y, total_xl, c17x) in expected.items():
        p.raw("v").v = v
        grid = ns["expr_33"](2.0)                    # the family of grid lines, all 31 of them, at t = 2
        assert grid.shape == (2, 31)
        got = (ns["gamma"](), ns["lam_1"](), ns["lam_2"](), grid[1].sum(), (grid[0] * ns["L"]()).sum(),
               ns["expr_17"](0.7)[0])
        assert np.allclose(got, (gamma, l1, l2, total_y, total_xl, c17x), rtol=1e-12), v
    # Light's directions are eigenvectors of the boost: what the graph's note says, checked here.
    A = np.array([[ns["u_x"](), ns["v_x"]()], [ns["u_y"](), ns["v_y"]()]])
    assert np.allclose(A @ [1, 1], ns["lam_1"]() * np.array([1, 1]))
    assert np.allclose(A @ [1, -1], ns["lam_2"]() * np.array([1, -1]))


def test_penning_matches_desmos():
    ns = graph("penning").namespace()
    expected = {"omega_p": 23.92031320581919, "omega_m": 1.079686794180807, "omega_z": 7.186994682200862,
                "z_vel": 11.403503915731912, "s_F": 0.06868242677210207}
    for name, value in expected.items():
        assert np.isclose(ns[name](), value, rtol=1e-12), name
    assert np.isclose(ns["x_pos"](1.3), 0.7385157215856968, rtol=1e-12)
    assert np.isclose(ns["y_pos"](ns["a"]()), -0.18998296919020538, rtol=1e-12)
    # An invariant the graph never states: ω₊ω₋ = ω_z²/2.
    assert np.isclose(ns["omega_p"]() * ns["omega_m"](), ns["omega_z"]() ** 2 / 2)


def test_drawn_things_are_classified():
    kinds = {d.name: d.kind for d in graph("penning").drawn}
    assert kinds["B_arrel"] == "surface" and kinds["P_ath"] == "curve" and kinds["P_article"] == "point"
    assert kinds["L_orentz"] == "vector" and kinds["E_fieldcaps"] == "vector"
    lorentz = {d.name: d.kind for d in graph("lorentz").drawn}
    assert lorentz["implicit_70"] == "implicit" and lorentz["expr_68"] == "polygon" and lorentz["V_1"] == "point"
    ns = graph("penning").namespace()
    caps = ns["E_fieldcaps"]()
    assert caps.tail.shape == (3, 12)                # join(k, k) broadcasts into twelve arrows


def test_lists_are_one_indexed_and_ranges_include_the_end():
    assert list(desmos.drange(-3, 3)) == [-3, -2, -1, 0, 1, 2, 3]
    assert list(desmos.drange(0, 5, step=1)) == [0, 1, 2, 3, 4, 5]
    assert desmos.idx(np.array([10, 20, 30]), 1) == 10


def test_implicit_multiplication_and_calls():
    fns = {"f"}
    assert desmos.emit(desmos.parse(r"tu_{x}", fns), desmos.Scope({"u_x"}, {}, {"t"}))[0] == "t * p.u_x"
    assert desmos.emit(desmos.parse(r"f\left(t\right)", fns), desmos.Scope(set(), {"f": ["t"]}, {"t"}))[0] == "f(t)"
    assert desmos.emit(desmos.parse(r"a\left(t\right)"), desmos.Scope(set(), {}, {"a", "t"}))[0] == "a * t"
    assert desmos.emit(desmos.parse(r"e^{-s}"), desmos.Scope(set(), {}, {"s"}))[0] == "np.exp(-s)"
    assert desmos.emit(desmos.parse(r"\sum_{n=1}^{10}n"), desmos.Scope(set(), {}, set()))[0].startswith("_sum(")


ROTATIONS = {
    "laplace": [-0.5111813124605122, -0.7588423143048281, -0.4035492631781804, 0.595610715123576,
                -0.6512743984070796, 0.47020158869307294, -0.6196301653576459, -4.556337582185538e-15,
                0.7848939152387854],
    "penning": [0.6494674125462522, -0.7253818362060231, 0.22806418338453147, 0.6844107165084142,
                0.6883467089355312, 0.2403347237210256, -0.3313216732556372, 7.667438862059579e-16,
                0.9435178582470428],
}


def test_the_camera_draws_each_axis_where_desmos_does():
    for rot in ROTATIONS.values():
        view = desmos.desmos_view(rot)
        for axis in np.eye(3):
            assert np.allclose(desmos.desmos_screen(rot, axis), project(axis, view), atol=1e-9)
    # Measured off Desmos's own drawing of the Laplace view: x down-right, y up-right, z straight up.
    rot = ROTATIONS["laplace"]
    for axis, seen in ((0, (0.88, -0.47)), (1, (0.81, 0.58)), (2, (0.0, 1.0))):
        d = desmos.desmos_screen(rot, np.eye(3)[axis])
        assert np.allclose(d / np.linalg.norm(d), seen, atol=0.03)
