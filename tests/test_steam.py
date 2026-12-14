"""Checks on the steam-property wrapper (rankine/steam.py)."""

import pytest

from rankine import steam


@pytest.fixture
def if97():
    """Run a test with the IF97 formulation, then switch back to the default."""
    steam.set_backend(steam.BACKEND_IF97)
    yield
    steam.set_backend(steam.BACKEND_IAPWS95)


def test_default_backend_is_iapws95():
    assert steam.get_backend() == steam.BACKEND_IAPWS95


def test_boiling_point_at_one_atmosphere():
    # Water boils at 99.97 degC at 1.01325 bar; latent heat is about 2256.5 kJ/kg.
    assert steam.saturation_temperature(1.01325) == pytest.approx(99.97, abs=0.02)
    h_fg = steam.saturated_vapour(1.01325).h - steam.saturated_liquid(1.01325).h
    assert h_fg == pytest.approx(2256.5, abs=1.0)


def test_saturation_pressure_inverts_saturation_temperature():
    for p in (0.05, 1.0, 40.0, 170.0):
        assert steam.saturation_pressure(steam.saturation_temperature(p)) == pytest.approx(p, rel=1e-6)


def test_wet_state_obeys_the_lever_rule():
    p, x = 0.10, 0.9
    liquid, vapour = steam.saturated_liquid(p), steam.saturated_vapour(p)
    wet = steam.state_px(p, x)
    assert wet.h == pytest.approx(liquid.h + x * (vapour.h - liquid.h))
    assert wet.s == pytest.approx(liquid.s + x * (vapour.s - liquid.s))
    assert wet.T == pytest.approx(liquid.T)
    assert wet.phase == "wet steam"


def test_wet_state_is_recovered_from_ph_and_from_ps():
    wet = steam.state_px(5.0, 0.4)
    assert steam.state_ph(5.0, wet.h).x == pytest.approx(0.4)
    assert steam.state_ps(5.0, wet.s).x == pytest.approx(0.4)
    assert steam.state_ps(5.0, wet.s).h == pytest.approx(wet.h)


@pytest.mark.parametrize("p_bar, T_c, phase", [
    (170.0, 537.0, "superheated steam"),
    (170.0, 250.0, "compressed liquid"),
    (247.0, 565.0, "supercritical fluid"),
    (247.0, 290.0, "compressed liquid"),
    (0.10, 100.0, "superheated steam"),
])
def test_single_phase_states_round_trip(p_bar, T_c, phase):
    """A state found from (p, T) must be found again from (p, h) and (p, s)."""
    state = steam.state_pT(p_bar, T_c)
    assert state.phase == phase
    assert state.x is None
    assert steam.state_ph(p_bar, state.h).T == pytest.approx(T_c, abs=0.05)
    assert steam.state_ps(p_bar, state.s).h == pytest.approx(state.h, abs=0.1)


def test_no_saturation_state_above_the_critical_pressure():
    with pytest.raises(ValueError):
        steam.saturation_temperature(250.0)
    with pytest.raises(ValueError):
        steam.saturated_liquid(250.0)


def test_supercritical_isobar_has_no_wet_region():
    """Along 250 bar, temperature rises continuously with enthalpy: no flat boiling step."""
    enthalpies = range(200, 3600, 100)
    temperatures = [steam.state_ph(250.0, h).T for h in enthalpies]
    assert all(later > earlier for earlier, later in zip(temperatures, temperatures[1:]))
    assert all(steam.state_ph(250.0, h).x is None for h in enthalpies)


@pytest.mark.parametrize("p_bar, T_c", [
    (170.0, 537.0), (40.0, 537.0), (247.0, 565.0), (53.0, 593.0), (170.0, 253.0), (247.0, 290.0),
])
def test_if97_agrees_with_iapws95(p_bar, T_c):
    """The two formulations must agree closely at typical cycle states."""
    iapws95 = steam.state_pT(p_bar, T_c)
    steam.set_backend(steam.BACKEND_IF97)
    try:
        if97 = steam.state_pT(p_bar, T_c)
    finally:
        steam.set_backend(steam.BACKEND_IAPWS95)
    assert if97.h == pytest.approx(iapws95.h, abs=0.5)       # kJ/kg
    assert if97.s == pytest.approx(iapws95.s, abs=0.001)     # kJ/(kg K)


def test_saturation_values_are_cached_per_formulation(if97):
    """Saturation values are remembered per formulation, never mixed between them."""
    assert steam.get_backend() == steam.BACKEND_IF97
    h_if97 = steam.saturated_liquid(100.0).h
    steam.set_backend(steam.BACKEND_IAPWS95)
    h_iapws95 = steam.saturated_liquid(100.0).h
    assert h_if97 != h_iapws95
    assert h_if97 == pytest.approx(h_iapws95, abs=0.5)
