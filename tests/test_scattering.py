"""Compton kinematics obey energy and momentum conservation; a wave packet is a packet."""

import numpy as np
import pytest

from amanim import compton_energies, compton_lambda, compton_recoil, wave_packet


@pytest.mark.parametrize("lam0", [0.2, 1.0, 3.5])
@pytest.mark.parametrize("deg", [5, 45, 90, 135, 180])
def test_compton_conserves_energy_and_momentum(lam0: float, deg: float):
    theta = np.radians(deg)
    lam1 = compton_lambda(theta, lam0)
    phi, pe = compton_recoil(theta, lam0)
    # momentum (units of |p0| = 1/lam0): p0 x-hat = p' (at -theta) + p_e (at +phi)
    p0, p1, p_e = 1 / lam0, 1 / lam1, pe / lam0
    assert p0 == pytest.approx(p1 * np.cos(theta) + p_e * np.cos(phi))
    assert 0 == pytest.approx(-p1 * np.sin(theta) + p_e * np.sin(phi), abs=1e-12)
    # energy (units of m_e c^2): E0 + 1 = E' + sqrt(p_e^2 + 1)
    e0, e1, t = compton_energies(theta, lam0)
    assert e0 + 1 == pytest.approx(e1 + np.sqrt(p_e ** 2 + 1))
    assert t == pytest.approx(np.sqrt(p_e ** 2 + 1) - 1)


def test_the_shift_is_two_compton_wavelengths_at_backscatter_whatever_lambda0():
    for lam0 in (0.1, 1, 10):
        assert compton_lambda(np.pi, lam0) - lam0 == pytest.approx(2)


def test_a_wave_packet_is_flat_at_its_ends_and_full_in_the_middle():
    p = wave_packet((1, 1, 0), (1, 0, 0), wavelength=0.4, length=2.4, amp=0.2, phase=np.pi / 2)
    pts = p.points
    assert pts[0][0] == pytest.approx(-0.2) and pts[-1][0] == pytest.approx(2.2)
    assert abs(pts[0][1] - 1) < 0.01 and abs(pts[-1][1] - 1) < 0.01         # flat ends
    assert np.abs(pts[:, 1] - 1).max() == pytest.approx(0.2, abs=0.01)      # full amplitude at the centre
