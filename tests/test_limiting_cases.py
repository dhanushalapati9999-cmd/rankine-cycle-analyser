"""Limiting cases: situations where the right answer is known without the model."""

import pytest
from CoolProp.CoolProp import PropsSI

from rankine import CycleInputs, solve_cycle
from rankine.cycle import KJ_PER_KCAL
from tests.cases import IDEAL, LOW_PRESSURE, REAL, REHEAT_SUB, REHEAT_SUPER, SUBCRITICAL, SUPERCRITICAL

WATER = "HEOS::Water"   # IAPWS-95, the formulation the model uses by default


def hand_calculated_simple_rankine(p_boiler_bar, T_main_c, p_cond_bar):
    """The four-state ideal Rankine cycle, worked the way it is done by hand.

    Uses CoolProp directly (not the project's own wrapper) so that this is an
    independent calculation.  Returns (efficiency, h1, h2, h3, h4, x4).
    """
    p_boiler, p_cond, T_main = p_boiler_bar * 1e5, p_cond_bar * 1e5, T_main_c + 273.15

    # State 1: saturated liquid at condenser pressure.
    h1 = PropsSI("H", "P", p_cond, "Q", 0, WATER) / 1000
    s1 = PropsSI("S", "P", p_cond, "Q", 0, WATER) / 1000
    # State 2: pumped isentropically to boiler pressure (s2 = s1).
    h2 = PropsSI("H", "P", p_boiler, "S", s1 * 1000, WATER) / 1000
    # State 3: superheated steam at boiler pressure and main-steam temperature.
    h3 = PropsSI("H", "P", p_boiler, "T", T_main, WATER) / 1000
    s3 = PropsSI("S", "P", p_boiler, "T", T_main, WATER) / 1000
    # State 4: expanded isentropically to condenser pressure (s4 = s3), wet steam.
    hg = PropsSI("H", "P", p_cond, "Q", 1, WATER) / 1000
    sg = PropsSI("S", "P", p_cond, "Q", 1, WATER) / 1000
    x4 = (s3 - s1) / (sg - s1)
    h4 = h1 + x4 * (hg - h1)

    efficiency = 1 - (h4 - h1) / (h3 - h2)   # 1 - q_out / q_in
    return efficiency, h1, h2, h3, h4, x4


@pytest.mark.parametrize("p_boiler, T_main, p_cond", [
    (30.0, 350.0, 0.75),
    (80.0, 480.0, 0.08),
    (150.0, 600.0, 0.10),
])
def test_simple_ideal_cycle_equals_the_hand_calculation(p_boiler, T_main, p_cond):
    """Zero heaters, no reheat, 100 % efficiencies: must equal the four-state hand calculation."""
    efficiency, h1, h2, h3, h4, x4 = hand_calculated_simple_rankine(p_boiler, T_main, p_cond)
    result = solve_cycle(CycleInputs(p_boiler, T_main, p_cond))

    assert result.efficiency == pytest.approx(efficiency, rel=1e-9)
    assert result.heat_in == pytest.approx(h3 - h2, rel=1e-9)
    assert result.heat_out == pytest.approx(h4 - h1, rel=1e-9)
    assert result.work_turbine == pytest.approx(h3 - h4, rel=1e-9)
    assert result.work_pump == pytest.approx(h2 - h1, rel=1e-7)
    assert result.exhaust_dryness == pytest.approx(x4, rel=1e-9)
    assert len(result.state_points) == 4


def test_simple_ideal_cycle_reaches_its_mean_temperature_limit():
    """An internally reversible cycle rejecting heat at one temperature has
    efficiency exactly 1 - T_low / T_mean.  This checks the mean-temperature calculation."""
    result = solve_cycle(CycleInputs(80.0, 480.0, 0.08))
    limit = 1 - (result.min_temp_c + 273.15) / (result.mean_temp_heat_addition_c + 273.15)
    assert result.efficiency == pytest.approx(limit, rel=1e-7)


def test_one_open_heater_equals_the_hand_calculation():
    """Ideal cycle with a single open heater, worked by hand from the heater energy balance."""
    p_boiler, T_main, p_heater, p_cond = 150e5, 873.15, 12e5, 0.10e5
    h1 = PropsSI("H", "P", p_cond, "Q", 0, WATER) / 1000
    s1 = PropsSI("S", "P", p_cond, "Q", 0, WATER) / 1000
    h2 = PropsSI("H", "P", p_heater, "S", s1 * 1000, WATER) / 1000          # condensate pump
    h3 = PropsSI("H", "P", p_heater, "Q", 0, WATER) / 1000                  # heater outlet
    s3 = PropsSI("S", "P", p_heater, "Q", 0, WATER) / 1000
    h4 = PropsSI("H", "P", p_boiler, "S", s3 * 1000, WATER) / 1000          # feed pump
    h5 = PropsSI("H", "P", p_boiler, "T", T_main, WATER) / 1000             # main steam
    s5 = PropsSI("S", "P", p_boiler, "T", T_main, WATER) / 1000
    h6 = PropsSI("H", "P", p_heater, "S", s5 * 1000, WATER) / 1000          # extraction (superheated)
    hg = PropsSI("H", "P", p_cond, "Q", 1, WATER) / 1000
    sg = PropsSI("S", "P", p_cond, "Q", 1, WATER) / 1000
    h7 = h1 + (s5 - s1) / (sg - s1) * (hg - h1)                             # exhaust (wet)

    y = (h3 - h2) / (h6 - h2)                 # heater: y*h6 + (1-y)*h2 = h3
    efficiency = 1 - (1 - y) * (h7 - h1) / (h5 - h4)

    result = solve_cycle(CycleInputs(150.0, 600.0, 0.10, n_heaters=1,
                                     extraction_pressures_bar=(12.0,)))
    assert result.extraction_fractions[1] == pytest.approx(y, rel=1e-7)
    assert result.efficiency == pytest.approx(efficiency, rel=1e-7)


@pytest.mark.parametrize("base", [SUBCRITICAL, SUPERCRITICAL, LOW_PRESSURE],
                         ids=["subcritical", "supercritical", "low pressure"])
@pytest.mark.parametrize("machines", [IDEAL, REAL], ids=["ideal", "real"])
def test_each_added_heater_helps_but_helps_less(base, machines):
    """Without reheat and with the automatic placement rule: efficiency rises with every
    heater, and each extra heater adds less than the one before (diminishing returns)."""
    efficiencies = [solve_cycle(CycleInputs(**base, **machines, n_heaters=n)).efficiency
                    for n in range(0, 9)]
    gains = [later - earlier for earlier, later in zip(efficiencies, efficiencies[1:])]
    assert all(gain > 0 for gain in gains)
    assert all(later < earlier for earlier, later in zip(gains, gains[1:]))


@pytest.mark.parametrize("base, reheat, T_final", [
    (SUBCRITICAL, REHEAT_SUB, None), (SUBCRITICAL, REHEAT_SUB, 253.0),
    (SUPERCRITICAL, REHEAT_SUPER, None), (SUPERCRITICAL, REHEAT_SUPER, 290.0),
], ids=["subcritical auto", "subcritical 253 C", "supercritical auto", "supercritical 290 C"])
def test_each_added_heater_helps_with_reheat_too(base, reheat, T_final):
    """With reheat, efficiency still rises with every heater.  The gains are not required to
    shrink at every single step here: an extraction point moving from one side of the
    reheater to the other changes how much one particular heater is worth."""
    efficiencies = [solve_cycle(CycleInputs(**base, **reheat, **REAL, n_heaters=n,
                                            final_feedwater_temp_c=T_final)).efficiency
                    for n in range(0, 9)]
    gains = [later - earlier for earlier, later in zip(efficiencies, efficiencies[1:])]
    assert all(gain > 0 for gain in gains)
    assert gains[-1] < gains[0] / 10      # the 8th heater is worth far less than the 1st


def test_cutting_an_ideal_turbine_into_segments_changes_nothing():
    """With 100 % efficiency the expansion is one isentropic line however it is divided."""
    whole = solve_cycle(CycleInputs(**SUBCRITICAL))
    segmented = solve_cycle(CycleInputs(**SUBCRITICAL, n_heaters=6))
    assert segmented.exhaust.s == pytest.approx(whole.exhaust.s, abs=1e-9)
    assert segmented.exhaust.h == pytest.approx(whole.exhaust.h, abs=1e-6)
    assert len(segmented.turbine_segments) == 7


def test_segment_efficiency_is_applied_to_each_segment():
    """Every segment must deliver exactly eta x its own isentropic enthalpy drop."""
    eta = 0.88
    result = solve_cycle(CycleInputs(**SUBCRITICAL, **REHEAT_SUB, turbine_efficiency=eta,
                                     n_heaters=6))
    for seg in result.turbine_segments:
        assert seg.ideal_outlet.s == pytest.approx(seg.inlet.s, abs=1e-9)
        assert seg.ideal_outlet.p == seg.outlet.p
        assert seg.inlet.h - seg.outlet.h == pytest.approx(
            eta * (seg.inlet.h - seg.ideal_outlet.h), rel=1e-9)
        assert seg.outlet.s > seg.inlet.s


def test_segmented_real_turbine_beats_its_segment_efficiency_overall():
    """The 'reheat factor': friction heat from one segment is partly recovered in the next,
    so the whole turbine has a slightly higher isentropic efficiency than each segment."""
    eta = 0.88
    whole = solve_cycle(CycleInputs(**SUBCRITICAL, turbine_efficiency=eta))
    segmented = solve_cycle(CycleInputs(**SUBCRITICAL, turbine_efficiency=eta, n_heaters=6))
    assert segmented.exhaust.h < whole.exhaust.h
    main_steam = whole.turbine_segments[0].inlet
    ideal_exhaust = whole.turbine_segments[0].ideal_outlet
    overall = (main_steam.h - segmented.exhaust.h) / (main_steam.h - ideal_exhaust.h)
    assert eta < overall < eta + 0.04


def test_real_machines_lower_the_efficiency():
    ideal = solve_cycle(CycleInputs(**SUBCRITICAL, **REHEAT_SUB, n_heaters=6))
    poor_turbine = solve_cycle(CycleInputs(**SUBCRITICAL, **REHEAT_SUB, n_heaters=6,
                                           turbine_efficiency=0.88))
    poor_pump = solve_cycle(CycleInputs(**SUBCRITICAL, **REHEAT_SUB, n_heaters=6,
                                        pump_efficiency=0.80))
    assert poor_turbine.efficiency < ideal.efficiency
    assert poor_pump.efficiency < ideal.efficiency
    assert poor_pump.work_pump == pytest.approx(ideal.work_pump / 0.80, rel=2e-3)


def test_textbook_trends_of_the_simple_cycle():
    base = solve_cycle(CycleInputs(100.0, 500.0, 0.10))
    assert solve_cycle(CycleInputs(100.0, 500.0, 0.05)).efficiency > base.efficiency   # lower condenser pressure
    assert solve_cycle(CycleInputs(100.0, 600.0, 0.10)).efficiency > base.efficiency   # more superheat
    assert solve_cycle(CycleInputs(150.0, 500.0, 0.10)).efficiency > base.efficiency   # higher boiler pressure
    # Higher boiler pressure at the same temperature makes the exhaust wetter.
    assert solve_cycle(CycleInputs(150.0, 500.0, 0.10)).exhaust_dryness < base.exhaust_dryness


def test_reheat_dries_the_exhaust_and_raises_efficiency():
    plain = solve_cycle(CycleInputs(**SUBCRITICAL, **REAL))
    reheated = solve_cycle(CycleInputs(**SUBCRITICAL, **REHEAT_SUB, **REAL))
    assert reheated.exhaust_dryness > plain.exhaust_dryness
    assert reheated.efficiency > plain.efficiency
    assert reheated.reheat_flow == pytest.approx(1.0)
    assert reheated.mean_temp_heat_addition_c > plain.mean_temp_heat_addition_c


def test_extraction_before_the_reheater_reduces_the_reheat_flow():
    result = solve_cycle(CycleInputs(**SUPERCRITICAL, **REHEAT_SUPER, **REAL, n_heaters=8,
                                     final_feedwater_temp_c=290.0))
    above_reheat = sum(fraction for number, fraction in result.extraction_fractions.items()
                       if result.heater_pressures_bar[number - 1] >= 53.0)
    assert above_reheat > 0
    assert result.reheat_flow == pytest.approx(1.0 - above_reheat)


def test_pump_work_agrees_with_v_dp():
    """v*dp treats water as incompressible; it must be close to the real enthalpy rise,
    and slightly above it because hot water under high pressure is a little compressible."""
    result = solve_cycle(CycleInputs(**SUBCRITICAL, **REAL, n_heaters=6))
    for pump in result.pumps:
        assert pump.work == pytest.approx(pump.outlet.h - pump.inlet.h)
        assert pump.work_v_dp == pytest.approx(pump.work, rel=0.01)
        assert pump.work_v_dp >= pump.work * (1 - 1e-4)
    # One feed pump straight to a supercritical pressure: still within 1 %.
    single = solve_cycle(CycleInputs(**SUPERCRITICAL, **REHEAT_SUPER, **REAL)).pumps[0]
    assert single.work_v_dp == pytest.approx(single.work, rel=0.01)


def test_performance_figures_follow_their_definitions():
    result = solve_cycle(CycleInputs(**SUBCRITICAL, **REHEAT_SUB, **REAL, n_heaters=6))
    assert result.efficiency == pytest.approx(result.work_net / result.heat_in)
    assert result.heat_rate_kj_per_kwh == pytest.approx(3600 / result.efficiency)
    assert result.heat_rate_kcal_per_kwh == pytest.approx(result.heat_rate_kj_per_kwh / 4.1868)
    assert KJ_PER_KCAL == 4.1868
    assert result.steam_rate_kg_per_kwh == pytest.approx(3600 / result.work_net)
    assert result.back_work_ratio == pytest.approx(result.work_pump / result.work_turbine)
    assert result.carnot_efficiency == pytest.approx(1 - (result.min_temp_c + 273.15) / (537 + 273.15))
    assert result.heat_in == pytest.approx(result.heat_boiler + result.heat_reheat)
