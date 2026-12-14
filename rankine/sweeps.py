"""Sensitivity studies: change one input, keep the others, solve again.

Combinations that are not physically possible (for example a boiler pressure
below the reheat pressure) are simply left out of the result.
"""

from dataclasses import dataclass, replace
from typing import List, Optional

import numpy as np

from rankine.cycle import solve_cycle
from rankine.inputs import CycleInputs, InputError


@dataclass(frozen=True)
class SweepPoint:
    value: float                       # value of the input that was varied
    efficiency: float                  # cycle thermal efficiency, fraction
    exhaust_dryness: Optional[float]   # None when the exhaust is superheated


def sweep(inputs: CycleInputs, field_name: str, values) -> List[SweepPoint]:
    """Solve the cycle for each value of one input field."""
    points = []
    for value in values:
        if field_name == "n_heaters":
            value = int(value)
        else:
            value = float(value)
        try:
            result = solve_cycle(replace(inputs, **{field_name: value}))
        except InputError:
            continue
        points.append(SweepPoint(value, result.efficiency, result.exhaust_dryness))
    return points


def boiler_pressure_values():
    return np.arange(40.0, 351.0, 10.0)              # bar


def main_steam_temp_values():
    return np.arange(400.0, 651.0, 10.0)             # deg C


def condenser_pressure_values():
    return np.arange(0.03, 0.3001, 0.01)             # bar


def heater_count_values():
    return range(0, 9)


def reheat_pressure_values(inputs: CycleInputs):
    """From 4 % to 60 % of the boiler pressure: wide enough to show the optimum."""
    p_boiler = inputs.boiler_pressure_bar
    return np.linspace(0.04 * p_boiler, 0.60 * p_boiler, 40)
