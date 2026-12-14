"""Cycle inputs and the checks that reject physically impossible inputs.

All checks raise InputError with a message written for the person using the
app.  The app shows that message instead of crashing.
"""

from dataclasses import dataclass
from typing import Optional, Tuple

from rankine import steam

OPEN_HEATERS = "open"      # every heater is an open (direct-contact) heater
CLOSED_HEATERS = "closed"  # one open heater (deaerator), the rest closed

MAX_HEATERS = 10

# Ranges in which the model is meant to be used.
MIN_CONDENSER_PRESSURE_BAR = 0.01
MAX_BOILER_PRESSURE_BAR = 400.0
MAX_STEAM_TEMPERATURE_C = 700.0

# A final feedwater temperature this close to the critical temperature would
# put a heater at a near-critical saturation state, where properties change
# very steeply.  No real plant heats feedwater that far.
MAX_FEEDWATER_SATURATION_TEMP_C = steam.CRITICAL_TEMPERATURE_C - 5.0


class InputError(ValueError):
    """The inputs describe a cycle that cannot exist."""


@dataclass(frozen=True)
class CycleInputs:
    """Everything needed to define one cycle."""

    boiler_pressure_bar: float
    main_steam_temp_c: float
    condenser_pressure_bar: float

    # Reheat: steam leaves the turbine at reheat_pressure_bar, goes back to
    # the boiler, and returns at the same pressure and reheat_temp_c.
    reheat: bool = False
    reheat_pressure_bar: Optional[float] = None
    reheat_temp_c: Optional[float] = None

    # Isentropic efficiencies (1.0 = ideal machine).
    turbine_efficiency: float = 1.0
    pump_efficiency: float = 1.0

    # Regeneration.
    n_heaters: int = 0
    heater_model: str = OPEN_HEATERS
    # Temperature of the feedwater entering the boiler.  None = use the
    # equal-temperature-rise rule in rankine/extraction.py.
    final_feedwater_temp_c: Optional[float] = None
    # Terminal temperature difference of the closed heaters (closed model only):
    # saturation temperature of the heating steam minus feedwater outlet temperature.
    ttd_c: float = 3.0
    # Optional: give the heater (extraction) pressures directly, lowest first,
    # instead of using the temperature rule.  Used to reproduce textbook
    # problems, which state the extraction pressures.
    extraction_pressures_bar: Optional[Tuple[float, ...]] = None


def validate_inputs(inputs: CycleInputs) -> None:
    """Raise InputError if the basic inputs are not physically possible.

    Checks that need intermediate results (heater pressures, extraction
    fractions) are made later, where those results are calculated.
    """
    _check_pressures(inputs)
    _check_main_steam(inputs)
    _check_efficiencies(inputs)
    _check_heater_settings(inputs)
    if inputs.reheat:
        _check_reheat(inputs)


def _check_pressures(inputs: CycleInputs) -> None:
    p_boiler = inputs.boiler_pressure_bar
    p_cond = inputs.condenser_pressure_bar
    if p_cond < MIN_CONDENSER_PRESSURE_BAR:
        raise InputError(
            f"Condenser pressure must be at least {MIN_CONDENSER_PRESSURE_BAR} bar."
        )
    if p_boiler > MAX_BOILER_PRESSURE_BAR:
        raise InputError(f"Boiler pressure must not exceed {MAX_BOILER_PRESSURE_BAR:.0f} bar.")
    if p_cond >= steam.CRITICAL_PRESSURE_BAR:
        raise InputError("Condenser pressure must be below the critical pressure.")
    if p_boiler <= p_cond:
        raise InputError(
            f"Boiler pressure ({p_boiler:g} bar) must be higher than condenser "
            f"pressure ({p_cond:g} bar)."
        )


def _check_main_steam(inputs: CycleInputs) -> None:
    p_boiler = inputs.boiler_pressure_bar
    T_main = inputs.main_steam_temp_c
    if T_main > MAX_STEAM_TEMPERATURE_C:
        raise InputError(
            f"Main-steam temperature must not exceed {MAX_STEAM_TEMPERATURE_C:.0f} degC."
        )
    if p_boiler < steam.CRITICAL_PRESSURE_BAR:
        # Below the critical pressure the steam must be hotter than its boiling
        # point, otherwise (p, T) describes liquid water, not steam.
        T_sat = steam.saturation_temperature(p_boiler)
        if T_main <= T_sat:
            raise InputError(
                f"Main-steam temperature ({T_main:.1f} degC) must be above the "
                f"saturation temperature at {p_boiler:g} bar ({T_sat:.1f} degC). "
                "For a saturated-steam cycle, enter a temperature slightly above saturation."
            )
    elif T_main <= steam.CRITICAL_TEMPERATURE_C:
        raise InputError(
            f"At a supercritical boiler pressure ({p_boiler:g} bar) the main-steam "
            f"temperature must be above the critical temperature "
            f"({steam.CRITICAL_TEMPERATURE_C:.1f} degC)."
        )


def _check_efficiencies(inputs: CycleInputs) -> None:
    for name, value in (
        ("Turbine", inputs.turbine_efficiency),
        ("Pump", inputs.pump_efficiency),
    ):
        if not 0.3 <= value <= 1.0:
            raise InputError(f"{name} isentropic efficiency must be between 0.3 and 1.0.")


def _check_heater_settings(inputs: CycleInputs) -> None:
    if not 0 <= inputs.n_heaters <= MAX_HEATERS:
        raise InputError(f"Number of feedwater heaters must be between 0 and {MAX_HEATERS}.")
    if inputs.heater_model not in (OPEN_HEATERS, CLOSED_HEATERS):
        raise InputError(f"Unknown heater model: {inputs.heater_model!r}.")
    if not 0.0 <= inputs.ttd_c <= 20.0:
        raise InputError("Terminal temperature difference must be between 0 and 20 degC.")


def _check_reheat(inputs: CycleInputs) -> None:
    p_reheat = inputs.reheat_pressure_bar
    T_reheat = inputs.reheat_temp_c
    if p_reheat is None or T_reheat is None:
        raise InputError("Reheat is switched on, so reheat pressure and temperature are needed.")
    if p_reheat >= inputs.boiler_pressure_bar:
        raise InputError(
            f"Reheat pressure ({p_reheat:g} bar) must be below boiler pressure "
            f"({inputs.boiler_pressure_bar:g} bar)."
        )
    if p_reheat <= inputs.condenser_pressure_bar:
        raise InputError(
            f"Reheat pressure ({p_reheat:g} bar) must be above condenser pressure "
            f"({inputs.condenser_pressure_bar:g} bar)."
        )
    if T_reheat > MAX_STEAM_TEMPERATURE_C:
        raise InputError(
            f"Reheat temperature must not exceed {MAX_STEAM_TEMPERATURE_C:.0f} degC."
        )
    if p_reheat < steam.CRITICAL_PRESSURE_BAR:
        T_sat = steam.saturation_temperature(p_reheat)
        if T_reheat <= T_sat:
            raise InputError(
                f"Reheat temperature ({T_reheat:.1f} degC) must be above the saturation "
                f"temperature at the reheat pressure ({T_sat:.1f} degC at {p_reheat:g} bar)."
            )
    elif T_reheat <= steam.CRITICAL_TEMPERATURE_C:
        raise InputError("Reheat temperature must be above the critical temperature.")
