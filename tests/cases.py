"""Cycle configurations shared by the tests.

The list is meant to cover every kind of cycle the model can build:
subcritical and supercritical, with and without reheat, 0 to 8 heaters, both
heater models, ideal and real machines, automatic and fixed final feedwater
temperature.
"""

from rankine import CLOSED_HEATERS, OPEN_HEATERS, CycleInputs

SUBCRITICAL = dict(boiler_pressure_bar=166.7, main_steam_temp_c=537.0, condenser_pressure_bar=0.10)
SUPERCRITICAL = dict(boiler_pressure_bar=242.2, main_steam_temp_c=565.0, condenser_pressure_bar=0.10)
LOW_PRESSURE = dict(boiler_pressure_bar=30.0, main_steam_temp_c=350.0, condenser_pressure_bar=0.75)

REHEAT_SUB = dict(reheat=True, reheat_pressure_bar=39.7, reheat_temp_c=537.0)
REHEAT_SUPER = dict(reheat=True, reheat_pressure_bar=53.0, reheat_temp_c=593.0)

IDEAL = dict(turbine_efficiency=1.0, pump_efficiency=1.0)
REAL = dict(turbine_efficiency=0.88, pump_efficiency=0.80)


def _build_cases(heater_model):
    cases = {}
    for machines_name, machines in (("ideal", IDEAL), ("real", REAL)):
        # No regeneration.
        cases[f"low-pressure simple, {machines_name}"] = CycleInputs(**LOW_PRESSURE, **machines)
        cases[f"subcritical simple, {machines_name}"] = CycleInputs(**SUBCRITICAL, **machines)
        cases[f"subcritical reheat, {machines_name}"] = CycleInputs(
            **SUBCRITICAL, **REHEAT_SUB, **machines)
        cases[f"supercritical reheat, {machines_name}"] = CycleInputs(
            **SUPERCRITICAL, **REHEAT_SUPER, **machines)
        # Regeneration, automatic final feedwater temperature.
        for n in range(1, 9):
            cases[f"subcritical {n} heaters, {machines_name}"] = CycleInputs(
                **SUBCRITICAL, **machines, n_heaters=n, heater_model=heater_model)
            cases[f"subcritical reheat {n} heaters, {machines_name}"] = CycleInputs(
                **SUBCRITICAL, **REHEAT_SUB, **machines, n_heaters=n, heater_model=heater_model)
            cases[f"supercritical reheat {n} heaters, {machines_name}"] = CycleInputs(
                **SUPERCRITICAL, **REHEAT_SUPER, **machines, n_heaters=n,
                heater_model=heater_model)
        # Regeneration, final feedwater temperature given (as in the presets).
        cases[f"subcritical reheat 6 heaters at 253 C, {machines_name}"] = CycleInputs(
            **SUBCRITICAL, **REHEAT_SUB, **machines, n_heaters=6,
            final_feedwater_temp_c=253.0, heater_model=heater_model)
        cases[f"supercritical reheat 8 heaters at 290 C, {machines_name}"] = CycleInputs(
            **SUPERCRITICAL, **REHEAT_SUPER, **machines, n_heaters=8,
            final_feedwater_temp_c=290.0, heater_model=heater_model)
        cases[f"low-pressure 3 heaters, {machines_name}"] = CycleInputs(
            **LOW_PRESSURE, **machines, n_heaters=3, heater_model=heater_model)
    return cases


OPEN_CASES = _build_cases(OPEN_HEATERS)
CLOSED_CASES = {name: inputs for name, inputs in _build_cases(CLOSED_HEATERS).items()
                if inputs.n_heaters > 0}

ALL_CASES = {f"open: {name}": inputs for name, inputs in OPEN_CASES.items()}
ALL_CASES.update({f"closed: {name}": inputs for name, inputs in CLOSED_CASES.items()})
