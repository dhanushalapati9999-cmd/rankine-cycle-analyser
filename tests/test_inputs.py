"""Impossible inputs must give a clear InputError, never any other kind of crash."""

import random

import pytest

from rankine import CLOSED_HEATERS, OPEN_HEATERS, CycleInputs, InputError, solve_cycle

GOOD = dict(boiler_pressure_bar=166.7, main_steam_temp_c=537.0, condenser_pressure_bar=0.10)


def assert_rejected(inputs, *words):
    """The inputs must be rejected, and the message must mention every one of `words`."""
    with pytest.raises(InputError) as error:
        solve_cycle(inputs)
    message = str(error.value).lower()
    for word in words:
        assert word in message, f"{word!r} not found in: {error.value}"


def test_reheat_pressure_above_boiler_pressure():
    assert_rejected(CycleInputs(**GOOD, reheat=True, reheat_pressure_bar=200.0, reheat_temp_c=537.0),
                    "reheat pressure", "below boiler pressure")


def test_reheat_pressure_below_condenser_pressure():
    assert_rejected(CycleInputs(**GOOD, reheat=True, reheat_pressure_bar=0.05, reheat_temp_c=537.0),
                    "reheat pressure", "above condenser pressure")


def test_reheat_without_pressure_or_temperature():
    assert_rejected(CycleInputs(**GOOD, reheat=True), "reheat")


def test_main_steam_below_saturation_temperature():
    assert_rejected(CycleInputs(166.7, 300.0, 0.10), "main-steam temperature", "saturation")


def test_supercritical_pressure_with_subcritical_temperature():
    assert_rejected(CycleInputs(250.0, 350.0, 0.10), "critical temperature")


def test_condenser_pressure_not_below_boiler_pressure():
    assert_rejected(CycleInputs(1.0, 537.0, 1.5), "boiler pressure", "condenser")


def test_condenser_pressure_too_low():
    assert_rejected(CycleInputs(166.7, 537.0, 0.001), "condenser pressure")


def test_reheat_temperature_below_saturation():
    assert_rejected(CycleInputs(**GOOD, reheat=True, reheat_pressure_bar=40.0, reheat_temp_c=200.0),
                    "reheat temperature", "saturation")


def test_reheat_that_would_cool_the_steam():
    # At 100 bar the steam leaving the HP turbine is at about 440 degC; "reheating" to 400 degC is not reheating.
    assert_rejected(CycleInputs(**GOOD, reheat=True, reheat_pressure_bar=100.0, reheat_temp_c=400.0),
                    "reheat temperature", "add no heat")


@pytest.mark.parametrize("field", ["turbine_efficiency", "pump_efficiency"])
@pytest.mark.parametrize("value", [0.0, 1.2, -0.5])
def test_efficiency_out_of_range(field, value):
    assert_rejected(CycleInputs(**GOOD, **{field: value}), "efficiency")


@pytest.mark.parametrize("n", [-1, 11])
def test_number_of_heaters_out_of_range(n):
    assert_rejected(CycleInputs(**GOOD, n_heaters=n), "heaters")


def test_final_feedwater_temperature_below_condenser_temperature():
    assert_rejected(CycleInputs(**GOOD, n_heaters=3, final_feedwater_temp_c=30.0),
                    "final feedwater temperature", "condenser temperature")


def test_final_feedwater_temperature_above_boiler_saturation():
    # 166.7 bar boils at about 351 degC, so an open heater cannot deliver water at 355 degC.
    assert_rejected(CycleInputs(**GOOD, n_heaters=3, final_feedwater_temp_c=355.0),
                    "boiler pressure", "final feedwater temperature")


def test_final_feedwater_temperature_too_close_to_critical():
    assert_rejected(CycleInputs(300.0, 600.0, 0.10, n_heaters=3, final_feedwater_temp_c=372.0),
                    "critical temperature")


def test_wrong_number_of_extraction_pressures():
    assert_rejected(CycleInputs(**GOOD, n_heaters=2, extraction_pressures_bar=(5.0,)),
                    "one extraction pressure per heater")


def test_extraction_pressures_out_of_order_or_out_of_range():
    assert_rejected(CycleInputs(**GOOD, n_heaters=2, extraction_pressures_bar=(40.0, 5.0)), "increase")
    assert_rejected(CycleInputs(**GOOD, n_heaters=1, extraction_pressures_bar=(0.05,)), "condenser")
    assert_rejected(CycleInputs(**GOOD, n_heaters=1, extraction_pressures_bar=(180.0,)), "boiler pressure")


def test_unknown_heater_model():
    assert_rejected(CycleInputs(**GOOD, n_heaters=2, heater_model="mixed"), "heater model")


def test_random_inputs_never_crash():
    """Throw 1500 random input sets at the solver, drawn from wider ranges than the app allows.
    Each one must either solve (and close its energy balance) or raise InputError."""
    rng = random.Random(2024)
    solved = 0
    for _ in range(1500):
        reheat = rng.random() < 0.6
        inputs = CycleInputs(
            boiler_pressure_bar=rng.uniform(1.0, 400.0),
            main_steam_temp_c=rng.uniform(150.0, 700.0),
            condenser_pressure_bar=rng.choice([rng.uniform(0.01, 0.3), rng.uniform(0.01, 5.0)]),
            reheat=reheat,
            reheat_pressure_bar=rng.uniform(0.5, 300.0) if reheat else None,
            reheat_temp_c=rng.uniform(150.0, 700.0) if reheat else None,
            turbine_efficiency=rng.uniform(0.5, 1.0),
            pump_efficiency=rng.uniform(0.5, 1.0),
            n_heaters=rng.randint(0, 10),
            heater_model=rng.choice([OPEN_HEATERS, CLOSED_HEATERS]),
            final_feedwater_temp_c=rng.choice([None, rng.uniform(40.0, 380.0)]),
            ttd_c=rng.uniform(0.0, 10.0),
        )
        try:
            result = solve_cycle(inputs)
        except InputError:
            continue
        solved += 1
        assert abs(result.energy_balance_error) < 1e-8, inputs
        assert 0.0 < result.efficiency < result.carnot_efficiency, inputs
    assert solved > 200   # make sure the test really exercised the solver
