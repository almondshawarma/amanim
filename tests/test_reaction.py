"""A reacting particle shows the energy it holds: the timeline conserves energy, the flash and jolt start at the
impact and die away, and the updater brightens, whitens, grows, and moves with the physics."""

import numpy as np
import pytest
from manim import RIGHT, ValueTracker

from amanim import (
    Flare, compton_energies, compton_steps, energy_held, flare_envelope, glow, react, shake_offset, spark,
)


@pytest.mark.parametrize("lam0", [0.3, 1.0, 4.0])
@pytest.mark.parametrize("deg", [10, 60, 120, 180])
def test_a_compton_electron_ends_holding_its_recoil_energy(lam0: float, deg: float):
    theta = np.radians(deg)
    held = energy_held(compton_steps(theta, lam0, t_in=1.0, t_out=2.0, duration=1.0))
    e0, e1, t_e = compton_energies(theta, lam0)
    assert held(0.5) == 0
    assert held(2.0) == pytest.approx(1.0)               # all of E0 is in when the packet's tail arrives
    assert held(9.0) == pytest.approx(t_e / e0)           # and what's left after E' leaves is the recoil energy
    assert held(9.0) * e0 + e1 == pytest.approx(e0)       # nothing made or lost


def test_backscatter_leaves_the_electron_the_most():
    ends = [energy_held(compton_steps(np.radians(d), 1.0, t_in=0, t_out=1, duration=1))(5) for d in (30, 90, 180)]
    assert ends == sorted(ends)


def test_an_atom_that_absorbs_and_emits_the_same_quantum_goes_dark_again():
    held = energy_held([(0.0, 0.2, 1.0), (3.0, 3.2, -1.0)])        # held for a lifetime of ~3 s
    assert held(1.5) == pytest.approx(1.0)
    assert held(5.0) == pytest.approx(0.0)


def test_energy_flows_in_monotonically_over_the_packet():
    held = energy_held([(1.0, 2.0, 1.0)])
    samples = [held(t) for t in np.linspace(0.5, 2.5, 41)]
    assert all(b >= a for a, b in zip(samples, samples[1:]))
    assert held(1.5) == pytest.approx(0.5)


def test_a_step_cannot_end_before_it_starts():
    with pytest.raises(ValueError):
        energy_held([(2.0, 1.0, 1.0)])


def test_a_flash_is_fast_up_and_slow_down():
    assert flare_envelope(0.99, 1.0) == 0
    assert flare_envelope(1.06, 1.0) == pytest.approx(1.0)
    rise = 0.06
    half_down = next(t for t in np.arange(1.06, 3, 0.001) if flare_envelope(t, 1.0) < 0.5) - 1.06
    assert half_down > 3 * rise                            # it falls far slower than it rose
    assert flare_envelope(1.0 + 0.06 + 4 * 0.35, 1.0) < 0.02


def test_the_jolt_starts_forward_and_dies():
    assert shake_offset(0.0, 0.0) == 0
    assert shake_offset(0.01, 0.0) > 0                     # forward first, along the momentum that came in
    late = max(abs(shake_offset(t, 0.0)) for t in np.linspace(1.0, 1.2, 50))
    early = max(abs(shake_offset(t, 0.0)) for t in np.linspace(0.0, 0.2, 50))
    assert late < 0.02 * early


def test_react_brightens_whitens_and_grows_with_the_level():
    clock = ValueTracker(0.0)
    s = spark(radius=0.13)
    h0, op0 = s.height, s[0][-1].get_fill_opacity()
    upd = react(s, clock, energy_held([(1.0, 2.0, 1.0)]), size=0.4, whiten=0.5, brighten=0.8, shake=0)
    upd(s)
    assert s.height == pytest.approx(h0)                    # nothing held yet: as it was
    clock.set_value(3.0)
    upd(s)
    assert s.height == pytest.approx(1.4 * h0)
    assert s[0][-1].get_fill_opacity() == pytest.approx(min(1.0, op0 * 1.8))


def test_react_moves_toward_white_by_whiten_times_level():
    clock = ValueTracker(5.0)
    g = glow((0, 0, 0), "#3366ff", radius=0.2)
    upd = react(g, clock, lambda t: 1.0, whiten=0.5, size=0, brighten=0, shake=0)
    upd(g)
    r, gr, b = g[-1].get_fill_color().to_rgb()
    assert r == pytest.approx((0x33 / 255 + 1) / 2, abs=0.01)    # halfway from #3366ff to white
    assert b == pytest.approx(1.0, abs=0.01)


def test_react_follows_its_position_and_jolts_along_the_flare():
    clock = ValueTracker(0.0)
    s = spark()
    where = np.array([2.0, 1.0, 0.0])
    upd = react(s, clock, lambda t: 0.0, at=lambda: where, flares=[Flare(1.0, 1.0, RIGHT)], shake=0.1)
    upd(s)
    assert np.allclose(s.get_center(), where)
    clock.set_value(1.02)
    upd(s)
    d = s.get_center() - where
    assert d[0] > 0 and abs(d[1]) < 1e-9                  # pushed along +x, the photon's way
    clock.set_value(3.0)
    where = np.array([3.0, -1.0, 0.0])                    # it moves on (the recoil): the jolt has died, it follows
    upd(s)
    assert np.allclose(s.get_center(), where, atol=1e-4)


def test_react_fades_through_its_gain_without_losing_the_layers_shares():
    clock, show = ValueTracker(0.0), ValueTracker(0.0)
    g = glow((0, 0, 0), "#ffffff", radius=0.2)
    shares = [m.get_fill_opacity() for m in g]
    upd = react(g, clock, lambda t: 0.0, gain=show.get_value, shake=0)
    upd(g)
    assert all(m.get_fill_opacity() == 0 for m in g)
    show.set_value(1.0)
    upd(g)
    assert [m.get_fill_opacity() for m in g] == pytest.approx(shares)


def test_held_energy_hums_and_a_calm_particle_does_not():
    clock = ValueTracker(0.0)
    s = spark()
    h0 = s.height
    held = energy_held([(1.0, 1.1, 1.0), (3.0, 3.1, -1.0)])
    upd = react(s, clock, held, size=0.5, shake=0, hum=0.3)
    heights = []
    for t in np.linspace(1.5, 2.5, 31):                  # holding: restless
        clock.set_value(t)
        upd(s)
        heights.append(s.height)
    assert max(heights) - min(heights) > 0.1 * h0
    assert min(heights) > h0                              # it never dips below its resting size while excited
    for t in (0.2, 4.0, 4.37):                            # before and after: calm
        clock.set_value(t)
        upd(s)
        assert s.height == pytest.approx(h0)


def test_react_takes_a_plain_function_as_its_clock():
    t = {"now": 0.0}
    s = spark()
    h0 = s.height
    upd = react(s, lambda: t["now"], lambda x: 1.0 if x > 1 else 0.0, size=0.5, shake=0)
    upd(s)
    assert s.height == pytest.approx(h0)
    t["now"] = 2.0
    upd(s)
    assert s.height == pytest.approx(1.5 * h0)
