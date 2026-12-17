"""Brands: loading by name, the check, the ramps. Brand values here are test fixtures, not anyone's tokens."""

import sys
import types

import pytest

from amanim.brands import NEUTRAL, Brand, check_brand, from_module, load_brand
from amanim.palette import cvd_delta_e, delta_e, simulate_cvd


def _module(name: str, **attrs: object) -> types.ModuleType:
    m = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(m, k, v)
    return m


GOOD = dict(bg="#FFFFFF", ink="#202020", muted="#707070", accent="#500000", flow="#3B99CA", warm="#732F2F",
            ground="#D1D1D1", good="#01694C", bad="#B28955", second="#8839A1")


def test_a_brand_module_loads_by_short_name_and_reads_ground_as_struct(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "brand_testy", _module("brand_testy", PALETTE=GOOD, MODE="light"))
    b = load_brand("testy", fallback=None)
    assert b.name == "testy" and b.struct == "#D1D1D1" and b.mode == "light"


def test_the_environment_picks_the_brand_and_a_missing_one_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "brand_envy", _module("brand_envy", PALETTE=GOOD))
    monkeypatch.setenv("AMANIM_BRAND", "envy")
    assert load_brand().name == "envy"
    monkeypatch.setenv("AMANIM_BRAND", "nowhere_at_all")      # a typo'd name raises, never renders neutral
    with pytest.raises(ModuleNotFoundError, match="nowhere_at_all"):
        load_brand()
    with pytest.raises(ModuleNotFoundError):
        load_brand("nowhere_at_all")
    monkeypatch.delenv("AMANIM_BRAND")
    monkeypatch.setitem(sys.modules, "brand", None)             # no brand.py at all: the neutral look
    assert load_brand() is NEUTRAL


def test_a_readable_brand_passes_and_a_faint_one_fails() -> None:
    ok = from_module(_module("brand_ok", PALETTE=GOOD, SERIES=("#500000", "#3B99CA", "#01694C", "#B28955", "#8839A1")))
    assert not [f for f in check_brand(ok) if f.level == "fail"]
    faint = Brand(name="faint", bg="#FFFFFF", ink="#BBBBBB", muted="#707070", accent="#500000", flow="#3B99CA",
                  warm="#732F2F", struct="#D1D1D1")
    assert any("text role ink" in f.what for f in check_brand(faint))


def test_series_that_only_colour_vision_separates_fail_for_a_deutan_viewer() -> None:
    red_green = ("#D62728", "#2CA02C", "#1F77B4", "#9467BD", "#8C564B")
    b = Brand(name="rg", bg="#FFFFFF", ink="#202020", muted="#707070", accent="#500000", flow="#1F77B4",
              warm="#732F2F", struct="#D1D1D1", series=red_green)
    assert any("deutan" in f.what for f in check_brand(b))


def test_official_colours_must_survive_unmodified() -> None:
    b = Brand(name="o", bg="#FFFFFF", ink="#202020", muted="#707070", accent="#510000", flow="#3B99CA",
              warm="#732F2F", struct="#D1D1D1", official=("#500000",))
    assert any("official colour #500000" in f.what for f in check_brand(b))


def test_a_ramp_whose_lightness_falls_back_fails() -> None:
    b = Brand(name="r", bg="#000000", ink="#FFFFFF", muted="#AAAAAA", accent="#E88C2A", flow="#6FA3CC",
              warm="#B5651D", struct="#333333", sun=("#111111", "#555555", "#333333"))
    assert any("sun ramp" in f.what for f in check_brand(b))


def test_magnitude_recedes_into_the_background_on_either_canvas() -> None:
    from amanim.palette import contrast_ratio

    for mode, bg in (("dark", "#101010"), ("light", "#FFFFFF")):
        b = Brand(name=mode, mode=mode, bg=bg, ink="#808080", muted="#808080", accent="#C04040", flow="#4080C0",
                  warm="#B5651D", struct="#333333")
        assert contrast_ratio(b.magnitude(0).to_hex(), bg) < contrast_ratio(b.magnitude(1).to_hex(), bg)


def test_colour_vision_simulation_keeps_greys_and_merges_red_with_green() -> None:
    assert simulate_cvd("#808080", "deutan") == "#808080"
    assert delta_e("#FF0000", "#00AA00") > 50 > 5 > cvd_delta_e("#FF0000", "#00AA00", "deutan")


def test_a_light_brand_turns_off_the_glow() -> None:
    assert Brand(name="l", mode="light", bg="#FFFFFF", ink="#000000", muted="#666666", accent="#500000",
                 flow="#3B99CA", warm="#732F2F", struct="#D1D1D1").look_name == "none"
    assert NEUTRAL.look_name == "ethereal"


def test_neutral_can_be_asked_for_by_name(monkeypatch) -> None:
    from amanim.brands import NEUTRAL, load_brand
    monkeypatch.setenv("AMANIM_BRAND", "neutral")
    assert load_brand() is NEUTRAL
