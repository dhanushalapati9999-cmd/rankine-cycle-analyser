"""Mass and energy balance on every feedwater heater, and the placement rule."""

import pytest

from rankine import CycleInputs, solve_cycle, steam
from tests.cases import ALL_CASES, REAL, REHEAT_SUB, SUBCRITICAL, SUPERCRITICAL, REHEAT_SUPER

cases_with_heaters = {name: inputs for name, inputs in ALL_CASES.items() if inputs.n_heaters > 0}
heater_cases = pytest.mark.parametrize(
    "inputs", cases_with_heaters.values(), ids=cases_with_heaters.keys())


@heater_cases
def test_mass_balance_on_each_heater(inputs):
    for heater in solve_cycle(inputs).heaters:
        mass_in = sum(stream.mass for stream in heater.inlets)
        mass_out = sum(stream.mass for stream in heater.outlets)
        assert mass_in == pytest.approx(mass_out, abs=1e-12), f"heater {heater.number}"


@heater_cases
def test_energy_balance_on_each_heater(inputs):
    """A heater is adiabatic and does no work: enthalpy in = enthalpy out."""
    for heater in solve_cycle(inputs).heaters:
        energy_in = sum(stream.mass * stream.state.h for stream in heater.inlets)
        energy_out = sum(stream.mass * stream.state.h for stream in heater.outlets)
        assert energy_in == pytest.approx(energy_out, abs=1e-9), f"heater {heater.number}"


@heater_cases
def test_heater_streams_match_the_rest_of_the_cycle(inputs):
    """The steam a heater receives must be exactly what the turbine gives up at that pressure."""
    result = solve_cycle(inputs)
    assert len(result.heaters) == inputs.n_heaters
    for heater in result.heaters:
        extraction = heater.inlets[0]
        assert extraction.name == "extraction steam"
        assert extraction.mass == pytest.approx(result.extraction_fractions[heater.number])
        assert extraction.state.p == pytest.approx(heater.pressure_bar)
        point = next(p for p in result.state_points
                     if p.description == f"Extraction to heater {heater.number}")
        assert point.state == extraction.state
        assert heater.feedwater_out.h > heater.feedwater_in.h


@heater_cases
def test_feedwater_gets_hotter_from_heater_to_heater(inputs):
    heaters = solve_cycle(inputs).heaters
    for lower, upper in zip(heaters, heaters[1:]):
        assert upper.pressure_bar > lower.pressure_bar
        assert upper.feedwater_out.T > lower.feedwater_out.T


def test_open_heater_delivers_saturated_liquid_at_its_own_pressure():
    result = solve_cycle(CycleInputs(**SUBCRITICAL, **REAL, n_heaters=4))
    for heater in result.heaters:
        assert heater.kind == "open"
        assert heater.feedwater_out == steam.saturated_liquid(heater.pressure_bar)


@pytest.mark.parametrize("base, reheat, T_final", [
    (SUBCRITICAL, REHEAT_SUB, 253.0),
    (SUPERCRITICAL, REHEAT_SUPER, 290.0),
])
def test_heaters_share_the_temperature_rise_equally(base, reheat, T_final):
    n = 6
    result = solve_cycle(CycleInputs(**base, **reheat, **REAL, n_heaters=n,
                                     final_feedwater_temp_c=T_final))
    T_cond = steam.saturation_temperature(base["condenser_pressure_bar"])
    expected_rise = (T_final - T_cond) / n
    temps = [T_cond] + [heater.feedwater_out.T for heater in result.heaters]
    for lower, upper in zip(temps, temps[1:]):
        assert upper - lower == pytest.approx(expected_rise, abs=1e-6)
    assert result.heaters[-1].feedwater_out.T == pytest.approx(T_final, abs=1e-6)


def test_automatic_final_feedwater_temperature_rule():
    """Subcritical: n equal steps out of n+1 between condenser and boiler saturation temperature."""
    n = 5
    result = solve_cycle(CycleInputs(**SUBCRITICAL, n_heaters=n))
    T_cond = steam.saturation_temperature(0.10)
    T_boiler = steam.saturation_temperature(166.7)
    assert result.final_feedwater_temp_c == pytest.approx(T_cond + n / (n + 1) * (T_boiler - T_cond))


def test_automatic_rule_is_continuous_across_the_critical_pressure():
    """Just below and just above the critical pressure the rule must give almost the same answer."""
    below = solve_cycle(CycleInputs(220.0, 565.0, 0.10, n_heaters=6))
    above = solve_cycle(CycleInputs(221.0, 565.0, 0.10, n_heaters=6))
    assert above.final_feedwater_temp_c == pytest.approx(below.final_feedwater_temp_c, abs=0.5)
    assert above.efficiency == pytest.approx(below.efficiency, abs=0.001)


def test_extraction_pressures_can_be_given_directly():
    result = solve_cycle(CycleInputs(150.0, 600.0, 0.10, n_heaters=2,
                                     extraction_pressures_bar=(5.0, 40.0)))
    assert result.heater_pressures_bar == [5.0, 40.0]
    assert [heater.pressure_bar for heater in result.heaters] == [5.0, 40.0]
