"""First-law and second-law checks on the whole cycle, for every configuration.

Why these tests mean something: the heat added, the heat rejected and the
work are each added up from different components and different mass flows.
They only agree if every flow, every state and every heater balance in
between is consistent.
"""

import pytest

from rankine import solve_cycle, steam
from tests.cases import ALL_CASES

# Energy terms are of the order of 1000 kJ/kg; rounding in floating-point
# arithmetic is of the order of 1e-12 kJ/kg.  Anything above this tolerance
# would be a real book-keeping error.
ENERGY_TOLERANCE_KJ_PER_KG = 1e-8
MASS_TOLERANCE = 1e-12

# The second-law checks are run with both property formulations.
# IAPWS-95 is one single equation, so its properties are consistent with each
# other almost to rounding error.  IAPWS-IF97 is built from separate formulas
# for separate regions, which agree with each other only to about one part in
# a million (for example h_fg and T * s_fg on the saturation line).  The IF97
# tolerances allow for that.
ENTROPY_TOLERANCE = {steam.BACKEND_IF97: 1e-6, steam.BACKEND_IAPWS95: 1e-7}   # kJ/(kg K)
EFFICIENCY_TOLERANCE = {steam.BACKEND_IF97: 5e-6, steam.BACKEND_IAPWS95: 1e-8}


@pytest.fixture(params=[steam.BACKEND_IAPWS95, steam.BACKEND_IF97])
def backend(request):
    """Run the test once with each property formulation."""
    steam.set_backend(request.param)
    yield request.param
    steam.set_backend(steam.BACKEND_IAPWS95)


all_cases = pytest.mark.parametrize("inputs", ALL_CASES.values(), ids=ALL_CASES.keys())


@all_cases
def test_first_law_closes(inputs, backend):
    """Heat in - heat out = net work."""
    result = solve_cycle(inputs)
    assert result.heat_in - result.heat_out == pytest.approx(
        result.work_net, abs=ENERGY_TOLERANCE_KJ_PER_KG)
    assert abs(result.energy_balance_error) < ENERGY_TOLERANCE_KJ_PER_KG


@all_cases
def test_first_law_closes_when_recomputed_from_the_state_records(inputs):
    """Same check, rebuilt here from the raw component records."""
    result = solve_cycle(inputs)
    turbine = sum(seg.mass * (seg.inlet.h - seg.outlet.h) for seg in result.turbine_segments)
    pumps = sum(pump.mass * (pump.outlet.h - pump.inlet.h) for pump in result.pumps)
    condenser = (sum(s.mass * s.state.h for s in result.condenser_inlets)
                 - result.condenser_outlet.mass * result.condenser_outlet.state.h)
    assert result.heat_in - condenser == pytest.approx(turbine - pumps, abs=ENERGY_TOLERANCE_KJ_PER_KG)


@all_cases
def test_mass_is_conserved_around_the_cycle(inputs):
    result = solve_cycle(inputs)
    # Condenser: what enters equals what leaves.
    assert sum(s.mass for s in result.condenser_inlets) == pytest.approx(
        result.condenser_outlet.mass, abs=MASS_TOLERANCE)
    # Turbine: 1 kg enters; exhaust plus all extractions add up to 1 kg.
    exhaust_flow = result.condenser_inlets[0].mass
    assert exhaust_flow + sum(result.extraction_fractions.values()) == pytest.approx(
        1.0, abs=MASS_TOLERANCE)
    # 1 kg of feedwater reaches the boiler.
    assert result.pumps[-1].mass == pytest.approx(1.0, abs=MASS_TOLERANCE)
    assert all(fraction > 0 for fraction in result.extraction_fractions.values())


@all_cases
def test_entropy_never_decreases_in_an_adiabatic_component(inputs, backend):
    """Second law: turbines, pumps and heaters exchange no heat, so they cannot lose entropy."""
    result = solve_cycle(inputs)
    for seg in result.turbine_segments:
        assert seg.outlet.s >= seg.inlet.s - ENTROPY_TOLERANCE[backend]
    for pump in result.pumps:
        assert pump.outlet.s >= pump.inlet.s - ENTROPY_TOLERANCE[backend]
    for heater in result.heaters:
        entropy_in = sum(s.mass * s.state.s for s in heater.inlets)
        entropy_out = sum(s.mass * s.state.s for s in heater.outlets)
        assert entropy_out >= entropy_in - ENTROPY_TOLERANCE[backend]


@all_cases
def test_entropy_bookkeeping_closes_around_the_cycle(inputs, backend):
    """Entropy is a property: its changes summed over every component of a cycle are zero.

    This is independent of the energy check, and catches a wrong mass flow
    even where the energy terms happen to cancel.
    """
    result = solve_cycle(inputs)
    by_name = {point.description: point.state for point in result.state_points}
    main_steam = by_name["Main steam (turbine inlet)"]
    boiler_inlet = next(point.state for point in result.state_points
                        if point.description.endswith("= boiler inlet"))

    boiler = main_steam.s - boiler_inlet.s
    reheater = 0.0
    if result.inputs.reheat:
        cold = by_name["Cold reheat (HP turbine exhaust)"]
        hot = by_name["Hot reheat (reheater outlet)"]
        reheater = result.reheat_flow * (hot.s - cold.s)
    turbine = sum(seg.mass * (seg.outlet.s - seg.inlet.s) for seg in result.turbine_segments)
    pumps = sum(pump.mass * (pump.outlet.s - pump.inlet.s) for pump in result.pumps)
    heaters = sum(sum(s.mass * s.state.s for s in heater.outlets)
                  - sum(s.mass * s.state.s for s in heater.inlets)
                  for heater in result.heaters)
    condenser = (result.condenser_outlet.mass * result.condenser_outlet.state.s
                 - sum(s.mass * s.state.s for s in result.condenser_inlets))

    assert boiler + reheater + turbine + pumps + heaters + condenser == pytest.approx(
        0.0, abs=1e-9)


@all_cases
def test_efficiency_is_below_carnot(inputs):
    result = solve_cycle(inputs)
    assert 0.0 < result.efficiency < result.carnot_efficiency


@all_cases
def test_efficiency_is_below_the_mean_temperature_limit(inputs, backend):
    """No cycle beats 1 - T_low / T_mean, where T_mean is its mean temperature of heat addition."""
    result = solve_cycle(inputs)
    limit = 1.0 - (result.min_temp_c + 273.15) / (result.mean_temp_heat_addition_c + 273.15)
    assert result.efficiency <= limit + EFFICIENCY_TOLERANCE[backend]
    assert result.mean_temp_heat_addition_c < result.max_temp_c
