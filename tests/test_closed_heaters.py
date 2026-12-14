"""Checks specific to model 2: deaerator + closed heaters with drains cascaded backward.

The mass and energy balance of every heater, and the first-law closure of the
whole cycle, are already tested for this model in test_heaters.py and
test_energy_balance.py.  This file checks that the model is built the way it
is described.
"""

import pytest

from rankine import CLOSED_HEATERS, OPEN_HEATERS, CycleInputs, solve_cycle, steam
from rankine.extraction import deaerator_position
from tests.cases import REAL, REHEAT_SUB, REHEAT_SUPER, SUBCRITICAL, SUPERCRITICAL


def closed_cycle(n=6, ttd=3.0, T_final=253.0, base=SUBCRITICAL, reheat=REHEAT_SUB):
    return solve_cycle(CycleInputs(**base, **reheat, **REAL, n_heaters=n, heater_model=CLOSED_HEATERS,
                                   ttd_c=ttd, final_feedwater_temp_c=T_final))


@pytest.mark.parametrize("n, expected", [(1, 1), (2, 2), (3, 2), (6, 4), (7, 4), (8, 5)])
def test_deaerator_position(n, expected):
    """6 heaters = 3 LP + deaerator + 2 HP; 8 heaters = 4 LP + deaerator + 3 HP."""
    assert deaerator_position(n) == expected
    result = closed_cycle(n=n)
    kinds = [heater.kind for heater in result.heaters]
    assert kinds.count("deaerator") == 1
    assert kinds.index("deaerator") == expected - 1
    assert kinds.count("closed") == n - 1


def test_only_two_pumps_are_needed():
    result = closed_cycle()
    assert [pump.name for pump in result.pumps] == ["Condensate pump", "Boiler feed pump"]
    deaerator = next(h for h in result.heaters if h.kind == "deaerator")
    assert result.pumps[0].outlet.p == pytest.approx(deaerator.pressure_bar)
    assert result.pumps[1].inlet == steam.saturated_liquid(deaerator.pressure_bar)
    assert result.pumps[1].outlet.p == pytest.approx(166.7)
    assert result.pumps[1].mass == pytest.approx(1.0)
    assert result.pumps[0].mass == pytest.approx(result.condenser_outlet.mass)


@pytest.mark.parametrize("ttd", [0.0, 3.0, 5.0])
def test_closed_heaters_keep_the_terminal_temperature_difference(ttd):
    result = closed_cycle(ttd=ttd)
    for heater in result.heaters:
        T_steam = steam.saturation_temperature(heater.pressure_bar)
        if heater.kind == "closed":
            assert T_steam - heater.feedwater_out.T == pytest.approx(ttd, abs=1e-6)
        else:
            assert heater.feedwater_out.T == pytest.approx(T_steam, abs=1e-6)


def test_closed_heater_drains_are_saturated_liquid_and_cascade_downward():
    result = closed_cycle()
    by_number = {heater.number: heater for heater in result.heaters}
    for heater in result.heaters:
        if heater.kind != "closed":
            continue
        drain_out = heater.outlets[1]
        assert drain_out.name == "drain out"
        assert drain_out.state == steam.saturated_liquid(heater.pressure_bar)
        # The drain must turn up, unchanged, as an inlet of the next lower heater
        # (or of the condenser for heater 1).
        if heater.number == 1:
            destination = result.condenser_inlets
        else:
            destination = by_number[heater.number - 1].inlets
        arriving = next(s for s in destination if s.name == f"drain from heater {heater.number}")
        assert arriving.mass == pytest.approx(drain_out.mass)
        assert arriving.state == drain_out.state


def test_drain_flow_is_the_sum_of_the_extractions_above_it():
    result = closed_cycle(n=8, T_final=290.0, base=SUPERCRITICAL, reheat=REHEAT_SUPER)
    y = result.extraction_fractions
    drain_out = {h.number: h.outlets[1].mass for h in result.heaters if h.kind == "closed"}
    assert drain_out[8] == pytest.approx(y[8])
    assert drain_out[6] == pytest.approx(y[6] + y[7] + y[8])        # HP group: heaters 6-8
    assert drain_out[1] == pytest.approx(y[1] + y[2] + y[3] + y[4])  # LP group: heaters 1-4
    # Condensate flow = main steam - deaerator extraction - HP drains.
    assert result.condenser_outlet.mass == pytest.approx(1.0 - y[5] - drain_out[6])


@pytest.mark.parametrize("base, reheat, T_final", [
    (SUBCRITICAL, REHEAT_SUB, 253.0),
    (SUPERCRITICAL, REHEAT_SUPER, 290.0),
])
def test_feedwater_reaches_the_requested_final_temperature(base, reheat, T_final):
    """The water entering the boiler is at boiler pressure and the final feedwater temperature,
    also when the boiler pressure is supercritical."""
    result = closed_cycle(n=8, T_final=T_final, base=base, reheat=reheat)
    boiler_inlet = next(p.state for p in result.state_points
                        if p.description.endswith("= boiler inlet"))
    assert boiler_inlet.T == pytest.approx(T_final, abs=1e-6)
    assert boiler_inlet.p == pytest.approx(base["boiler_pressure_bar"])
    assert boiler_inlet.phase == "compressed liquid"


def test_one_heater_is_the_same_in_both_models():
    """With a single heater, model 2 has only the deaerator, which is an open heater."""
    kwargs = dict(**SUBCRITICAL, **REHEAT_SUB, **REAL, n_heaters=1, final_feedwater_temp_c=180.0)
    open_model = solve_cycle(CycleInputs(**kwargs, heater_model=OPEN_HEATERS))
    closed_model = solve_cycle(CycleInputs(**kwargs, heater_model=CLOSED_HEATERS))
    assert closed_model.efficiency == pytest.approx(open_model.efficiency, rel=1e-12)
    assert closed_model.extraction_fractions[1] == pytest.approx(open_model.extraction_fractions[1])


def test_no_heaters_is_the_same_in_both_models():
    kwargs = dict(**SUBCRITICAL, **REHEAT_SUB, **REAL)
    assert solve_cycle(CycleInputs(**kwargs, heater_model=CLOSED_HEATERS)).efficiency == \
        solve_cycle(CycleInputs(**kwargs, heater_model=OPEN_HEATERS)).efficiency


def test_larger_ttd_costs_efficiency():
    """A larger temperature difference in the heaters is a larger irreversibility."""
    efficiencies = [closed_cycle(ttd=ttd).efficiency for ttd in (0.0, 2.0, 4.0, 6.0)]
    assert all(later < earlier for earlier, later in zip(efficiencies, efficiencies[1:]))


def test_closed_train_is_a_little_less_efficient_than_all_open_heaters():
    """Throttled drains and the TTD are extra irreversibilities that ideal open heaters do not have.
    The penalty must exist but be small (well under one percentage point)."""
    for n in (4, 6, 8):
        kwargs = dict(**SUBCRITICAL, **REHEAT_SUB, **REAL, n_heaters=n, final_feedwater_temp_c=253.0)
        open_model = solve_cycle(CycleInputs(**kwargs, heater_model=OPEN_HEATERS))
        closed_model = solve_cycle(CycleInputs(**kwargs, heater_model=CLOSED_HEATERS, ttd_c=3.0))
        assert 0.0 < open_model.efficiency - closed_model.efficiency < 0.01


def test_efficiency_rises_with_each_added_heater():
    for T_final in (None, 253.0):
        efficiencies = [closed_cycle(n=n, T_final=T_final).efficiency for n in range(0, 9)]
        assert all(later > earlier for earlier, later in zip(efficiencies, efficiencies[1:]))


def test_ttd_larger_than_the_heater_spacing_is_rejected():
    from rankine import InputError
    with pytest.raises(InputError, match="terminal temperature difference"):
        solve_cycle(CycleInputs(100.0, 500.0, 0.10, n_heaters=8, heater_model=CLOSED_HEATERS,
                                final_feedwater_temp_c=120.0, ttd_c=15.0))
