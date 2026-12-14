"""Where the feedwater heaters sit: the rule that sets the extraction pressures.

The rule: equal feedwater temperature rise per heater
-----------------------------------------------------
Feedwater has to be heated from the condenser temperature to the final
feedwater temperature (the temperature at which it enters the boiler).  The
heaters share that rise equally:

    T_i = T_condenser + i * (T_final - T_condenser) / n        i = 1 ... n

T_i is the feedwater temperature leaving heater i (heater 1 is the coldest).
The extraction pressure of each heater then follows from how the heater works:

    open heater     the water leaves as saturated liquid at the heater
                    pressure, so          p_i = p_sat(T_i)
    closed heater   the heating steam condenses at T_i + TTD, so
                                          p_i = p_sat(T_i + TTD)

This rule never asks for the saturation temperature of the boiler, which
matters because a supercritical boiler does not have one.

The final feedwater temperature
-------------------------------
It is an input.  If it is left empty, the classic textbook choice is used:
count the boiler's own liquid heating as one more equal step, so that

    T_final = T_condenser + n/(n+1) * (T_top - T_condenser)

where T_top is the boiler saturation temperature, or the critical temperature
for a supercritical boiler (the two agree at the critical pressure, so the
rule has no jump there).
"""

from typing import List

from rankine import steam
from rankine.inputs import (
    CLOSED_HEATERS,
    MAX_FEEDWATER_SATURATION_TEMP_C,
    CycleInputs,
    InputError,
)


def automatic_final_feedwater_temp(inputs: CycleInputs) -> float:
    """Final feedwater temperature (deg C) from the equal-rise textbook rule."""
    T_cond = steam.saturation_temperature(inputs.condenser_pressure_bar)
    if inputs.boiler_pressure_bar < steam.CRITICAL_PRESSURE_BAR:
        T_top = steam.saturation_temperature(inputs.boiler_pressure_bar)
    else:
        T_top = steam.CRITICAL_TEMPERATURE_C
    n = inputs.n_heaters
    return T_cond + n / (n + 1) * (T_top - T_cond)


def final_feedwater_temp(inputs: CycleInputs) -> float:
    """The final feedwater temperature in use: the input, or the automatic rule."""
    if inputs.final_feedwater_temp_c is not None:
        return inputs.final_feedwater_temp_c
    return automatic_final_feedwater_temp(inputs)


def feedwater_outlet_temps(inputs: CycleInputs) -> List[float]:
    """Feedwater temperature leaving each heater, coldest heater first."""
    n = inputs.n_heaters
    T_cond = steam.saturation_temperature(inputs.condenser_pressure_bar)
    T_final = final_feedwater_temp(inputs)
    if T_final <= T_cond:
        raise InputError(
            f"Final feedwater temperature ({T_final:.1f} degC) must be above the "
            f"condenser temperature ({T_cond:.1f} degC)."
        )
    rise_per_heater = (T_final - T_cond) / n
    return [T_cond + i * rise_per_heater for i in range(1, n + 1)]


def deaerator_position(n_heaters: int) -> int:
    """Which heater (1 = coldest) is the open heater in the closed-heater model.

    Half of the heaters (rounded down) are low-pressure closed heaters below
    the deaerator; the rest are high-pressure closed heaters above it.  This
    gives the usual plant layouts: 6 heaters = 3 LP + deaerator + 2 HP,
    8 heaters = 4 LP + deaerator + 3 HP.
    """
    return n_heaters // 2 + 1


def heater_pressures(inputs: CycleInputs) -> List[float]:
    """Steam-side pressure (bar) of each heater, lowest first.

    These are also the turbine extraction pressures, because pressure drop in
    the extraction pipes is neglected.
    """
    if inputs.n_heaters == 0:
        return []
    if inputs.extraction_pressures_bar is not None:
        pressures = list(inputs.extraction_pressures_bar)
        if len(pressures) != inputs.n_heaters:
            raise InputError("Give exactly one extraction pressure per heater.")
    else:
        pressures = _pressures_from_temperature_rule(inputs)
    _check_heater_pressures(inputs, pressures)
    return pressures


def _pressures_from_temperature_rule(inputs: CycleInputs) -> List[float]:
    outlet_temps = feedwater_outlet_temps(inputs)
    deaerator = deaerator_position(inputs.n_heaters)
    pressures = []
    for number, T_out in enumerate(outlet_temps, start=1):
        is_closed = inputs.heater_model == CLOSED_HEATERS and number != deaerator
        # A closed heater needs steam that condenses TTD hotter than the water
        # it heats; an open heater delivers water at the steam's own
        # saturation temperature.
        T_saturation = T_out + inputs.ttd_c if is_closed else T_out
        if T_saturation > MAX_FEEDWATER_SATURATION_TEMP_C:
            raise InputError(
                f"Heater {number} would need steam condensing at {T_saturation:.1f} degC, "
                f"too close to the critical temperature. Lower the final feedwater "
                f"temperature (limit about {MAX_FEEDWATER_SATURATION_TEMP_C:.0f} degC)."
            )
        pressures.append(steam.saturation_pressure(T_saturation))
    return pressures


def _check_heater_pressures(inputs: CycleInputs, pressures: List[float]) -> None:
    for lower, higher in zip(pressures, pressures[1:]):
        if higher <= lower:
            raise InputError(
                "Heater pressures must increase from one heater to the next. "
                "With closed heaters this fails when the terminal temperature "
                "difference is larger than the temperature rise per heater."
            )
    if pressures[0] <= inputs.condenser_pressure_bar:
        raise InputError("The lowest heater pressure must be above condenser pressure.")
    if pressures[-1] >= inputs.boiler_pressure_bar:
        raise InputError(
            f"The top heater would need steam at {pressures[-1]:.1f} bar, which is not "
            f"below the boiler pressure ({inputs.boiler_pressure_bar:g} bar). "
            "Lower the final feedwater temperature."
        )
    if pressures[-1] >= steam.CRITICAL_PRESSURE_BAR:
        raise InputError("Heater pressures must be below the critical pressure.")
