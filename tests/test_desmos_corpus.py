"""The translator against the graphs in Aman's Desmos account, and against Desmos's grammar.

tests/fixtures/desmos/corpus/ holds each graph's state as the Desmos API returned it
(2026-11-04; embedded images stripped): 38 of the account's 41, leaving out a copy of someone
else's graph and two about lab work. _oracle.json holds what Desmos itself computed for
each expression (Calc.expressionAnalysis, animations paused); null where Desmos shows nothing.
The grammar tests below use numbers checked the same way in a blank calculator."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from amanim import desmos

CORPUS = Path(__file__).parent / "fixtures" / "desmos" / "corpus"
ORACLE = json.loads((CORPUS / "_oracle.json").read_text(encoding="utf-8"))
GRAPHS = sorted(p for p in CORPUS.glob("*.json") if not p.name.startswith("_"))

# Expressions Desmos itself errors on: the translator must say so, not guess.
DESMOS_ERRORS = {
    "odgeltdnhi": "uses n",          # Fourier: Σ reaches one term, so a_n cos(nx) + … sits outside it
    "leuouryuex": "expected }",      # TNB: vector(P, (…, …, …)) with a stray bracket
}


def raw(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def as_array(v):
    a = np.asarray(v)
    if np.iscomplexobj(a) and a.ndim == 0:
        return np.array([a.real, a.imag])
    return a


@pytest.mark.parametrize("path", GRAPHS, ids=lambda p: p.stem)
def test_every_graph_matches_desmos(path: Path):
    state = raw(path)
    h = state["hash"]
    if "cells" in state["state"]:
        nb = desmos.read_notebook(state)
        assert all(not g.untranslated for g in nb.cells.values())
        return
    g = desmos.read(state)
    if h in DESMOS_ERRORS:
        assert len(g.untranslated) == 1 and DESMOS_ERRORS[h] in g.untranslated[0][1]
    else:
        assert g.untranslated == [], g.untranslated
    compile(g.code, h, "exec")
    for eid, want in ORACLE.get(h, {}).items():
        with np.errstate(all="ignore"):
            got = as_array(g.value(eid))
        want_a = np.array(np.nan if want is None else want, dtype=float)
        assert got.shape == want_a.shape, (eid, got, want)
        np.testing.assert_allclose(np.asarray(got, float), want_a, rtol=1e-9, atol=1e-11, equal_nan=True,
                                   err_msg=f"{h} expression {eid}")


def test_corpus_covers_the_account():
    values = {h: v for h, v in ORACLE.items() if not h.startswith("_")}   # _about is prose, not values
    assert len(GRAPHS) >= 38
    assert set(values) <= {p.stem for p in GRAPHS}                       # no values for a graph that's gone
    assert sum(len(v) for v in values.values()) >= 160


# ── grammar, as Desmos reads it ───────────────────────────────────────────────


def calc(*latex: str, three_d: bool = False) -> desmos.Graph:
    exprs = [{"type": "expression", "id": str(i + 1), "latex": s} for i, s in enumerate(latex)]
    graph = {"threeDMode": True} if three_d else {}
    return desmos.read({"version": 11, "graph": graph, "expressions": {"list": exprs}})


def last(*latex: str, three_d: bool = False):
    g = calc(*latex, three_d=three_d)
    assert g.untranslated == [], g.untranslated
    return g.value(str(len(latex)))


def test_comprehension_runs_the_first_variable_fastest():
    got = last(r"\left[a+10b\operatorname{for}a=\left[1,2,3\right],b=\left[1,2\right]\right]")
    assert list(np.asarray(got)) == [11, 12, 13, 21, 22, 23]


@pytest.mark.parametrize("latex, want", [
    (r"\sum_{n=1}^{3}n^{2}+1", 15),          # Σ takes n², then +1
    (r"\sum_{n=1}^{3}n\cdot2", 12),          # but a product stays inside
    (r"\prod_{n=1}^{4}n+1", 25),
])
def test_sum_and_product_reach_one_term(latex, want):
    assert last(latex) == pytest.approx(want)


@pytest.mark.parametrize("latex, want", [
    (r"\int_{0}^{1}x^{2}dx", 1 / 3),
    (r"\int_{0}^{1}x^{2}dx+1", 4 / 3),       # the integral ends at dx
    (r"\int_{0}^{1}\int_{0}^{2}xydxdy", 1.0),
])
def test_integrals_end_at_their_differential(latex, want):
    assert float(last(latex)) == pytest.approx(want, rel=1e-9)


def test_prime_is_a_derivative():
    assert float(last(r"f\left(x\right)=x^{3}", r"f'\left(2\right)")) == pytest.approx(12, rel=1e-6)


def test_points_have_members_dot_products_and_distances():
    assert last(r"P=\left(1,2\right)", r"P.y") == 2
    assert last(r"\left(1,2\right)\cdot\left(3,4\right)") == 11
    assert last(r"\operatorname{distance}\left(\left(0,0\right),\left(3,4\right)\right)") == 5
    np.testing.assert_allclose(np.asarray(last(r"\operatorname{midpoint}\left(\left(0,0\right),\left(2,4\right)\right)")),
                               [1, 2])


def test_times_of_two_3d_points_is_a_cross_product():
    got = last(r"\left(1,0,0\right)\times\left(0,1,0\right)", three_d=True)
    np.testing.assert_allclose(np.asarray(got), [0, 0, 1])


def test_chained_inequality_restricts_a_curve():
    g = calc(r"y=x^{2}\left\{0<x<1\right\}")
    f = g.namespace()[g.drawn[0].name]
    with np.errstate(all="ignore"):
        assert float(f(0.5)) == 0.25 and np.isnan(float(f(2.0)))


def test_r_in_2d_is_polar_unless_a_slider_owns_it():
    assert calc(r"r=1+\cos\theta").drawn[0].kind == "polar"
    assert calc(r"r=2").drawn[0].kind == "polar"                      # a bare r = 2 is a circle in Desmos
    g = desmos.read({"version": 11, "graph": {}, "expressions": {"list": [
        {"type": "expression", "id": "1", "latex": "r=2", "slider": {"min": "0", "max": "5"}},
        {"type": "expression", "id": "2", "latex": "y=rx"}]}})
    assert [s.name for s in g.sliders] == ["r"] and g.drawn[0].kind == "explicit"


def test_tone_and_images_are_kept():
    g = calc(r"\operatorname{tone}\left(440,1\right)")
    assert g.drawn[0].kind == "tone"
    music = desmos.read(raw(CORPUS / "01ikqtenht.json"))
    assert len(music.images) == 6


def test_step_only_slider_writes_valid_code():
    g = desmos.read(raw(CORPUS / "01ikqtenht.json"))
    compile(g.code, "music", "exec")


def test_notebook_cells_share_connected_sliders():
    nb = desmos.read_notebook(raw(CORPUS / "crzgowt3nj.json"))
    assert len(nb.cells) == 4 and nb.prose
    assert {"a", "r"} <= {s.name for s in nb.cells["1"].sliders}


# ── the storyboard ────────────────────────────────────────────────────────────

FIX = Path(__file__).parent / "fixtures" / "desmos"


def moves(name: str) -> set[tuple[str, tuple[str, ...]]]:
    return {(m.kind, tuple(m.names)) for m in desmos.storyboard(desmos.read(FIX / f"{name}.txt")).moves}


def test_storyboard_names_the_moves():
    assert ("morph", ("a_nimation",)) in moves("lorentz")
    assert ("reveal", ("r_otation",)) in moves("penning") and ("clock", ("t_ime",)) in moves("penning")
    assert ("cases", ("S_elector",)) in moves("laplace")
    assert ("drag", ("u_x", "u_y")) in moves("linear_map")


def test_storyboard_merges_repeats_and_reads_labels():
    sb = desmos.storyboard(desmos.read(FIX / "linear_map.txt"))
    keys = [(m.kind, tuple(m.names), m.folder) for m in sb.moves]
    assert len(keys) == len(set(keys))
    assert any("d_eterminant()" in m.names for m in sb.moves if m.kind == "readout")
    assert any(s.optional and s.title.startswith("Determinant") for s in sb.sections)


def test_storyboard_flags_typed_constants_only_when_off():
    sb = desmos.storyboard(desmos.read(raw(CORPUS / "mxcw5x1miy.json")))
    assert len(sb.constants) == 1 and "1.6·10^-19" in sb.constants[0] and "elementary charge" in sb.constants[0]


def test_storyboard_finds_questions_and_display_parameters():
    assert desmos.storyboard(desmos.read(FIX / "lorentz.txt")).questions
    assert "s_display" in desmos.storyboard(desmos.read(FIX / "penning.txt")).for_show
