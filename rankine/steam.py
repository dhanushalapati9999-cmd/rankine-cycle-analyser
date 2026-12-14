"""Steam and water properties.

Every property used by the cycle model comes through this one file, so this is
the only place that talks to CoolProp.

Units used everywhere in this project (the units an engineer reads off a
steam table):

    pressure      bar (absolute)
    temperature   degrees Celsius
    enthalpy  h   kJ/kg
    entropy   s   kJ/(kg K)
    volume    v   m^3/kg
    dryness   x   kg vapour per kg mixture (0 = saturated liquid, 1 = saturated vapour)

CoolProp works in SI units (Pa, K, J/kg), so each function converts on the way
in and on the way out.

Why "two properties fix the state"
----------------------------------
For a pure substance such as water, two independent intensive properties fix
the thermodynamic state (the state postulate).  Each function below is named
after the pair it starts from:

    state_pT(p, T)   single-phase only.  Inside the wet region p and T are
                     NOT independent (T = Tsat(p)), so they cannot fix a state.
    state_ph(p, h)   works everywhere.  Used after an energy balance, because
                     an energy balance gives enthalpy.
    state_ps(p, s)   works everywhere.  Used for isentropic (ideal) expansion
                     or compression, because those keep entropy constant.
    state_px(p, x)   a saturated or wet state.

Inside the wet region the functions use the lever rule on saturated-liquid
and saturated-vapour values, exactly as you would with a steam table:

    x = (h - hf) / (hg - hf)        h = hf + x (hg - hf)

Which property formulation
--------------------------
BACKEND_IAPWS95 IAPWS-95, the scientific reference formulation for water and
                steam (CoolProp calls it HEOS).  This is the default.
BACKEND_IF97    IAPWS-IF97, the faster industrial formulation.  Available as
                a cross-check only.

Why IF97 is not the default: CoolProp's IF97 backend does accept every input
pair this project needs, but it gets T(p,h) and T(p,s) from IF97's "backward"
formulas, which match the main formulas only to about 0.025 K.  A condensate
pump warms the water by less than that, so with IF97 its enthalpy rise came
out 40 % away from v*dp, and an ideal pump could show a falling temperature.
IAPWS-95 is a single equation, so all properties of a state agree with each
other.  Cycle efficiency differs by less than 0.01 percentage points between
the two (see tests/test_backends.py).
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

from CoolProp.CoolProp import PropsSI

# Critical point of water (the same numbers in IAPWS-IF97 and IAPWS-95).
# Above the critical pressure there is no boiling: liquid turns into vapour
# gradually, with no saturation temperature and no wet region.
CRITICAL_PRESSURE_BAR = 220.64
CRITICAL_TEMPERATURE_C = 373.946

PA_PER_BAR = 1.0e5
KELVIN_OFFSET = 273.15

BACKEND_IF97 = "IF97"
BACKEND_IAPWS95 = "IAPWS95"

# CoolProp fluid strings and readable names for each formulation.
_COOLPROP_FLUID = {
    BACKEND_IAPWS95: "HEOS::Water",
    BACKEND_IF97: "IF97::Water",
}
BACKEND_DESCRIPTION = {
    BACKEND_IAPWS95: "IAPWS-95 (CoolProp 'HEOS' backend)",
    BACKEND_IF97: "IAPWS-IF97 (CoolProp 'IF97' backend)",
}

_active_backend = BACKEND_IAPWS95


def set_backend(backend: str) -> None:
    """Choose the property formulation used by every function in this file."""
    global _active_backend
    if backend not in _COOLPROP_FLUID:
        raise ValueError(f"Unknown property backend: {backend!r}")
    _active_backend = backend


def get_backend() -> str:
    """Return the name of the property formulation currently in use."""
    return _active_backend


@dataclass(frozen=True)
class State:
    """One thermodynamic state of water or steam."""

    p: float            # pressure, bar
    T: float            # temperature, deg C
    h: float            # specific enthalpy, kJ/kg
    s: float            # specific entropy, kJ/(kg K)
    v: float            # specific volume, m^3/kg
    x: Optional[float]  # dryness fraction; None when the state is not saturated/wet
    phase: str          # plain-language description, e.g. "superheated steam"


# ---------------------------------------------------------------------------
# Saturation properties
# ---------------------------------------------------------------------------

def saturation_temperature(p_bar: float) -> float:
    """Boiling temperature (deg C) at a pressure below the critical pressure."""
    _require_subcritical(p_bar)
    return _saturation_temperature(p_bar, _active_backend)


def saturation_pressure(T_c: float) -> float:
    """Boiling pressure (bar) at a temperature below the critical temperature."""
    if T_c >= CRITICAL_TEMPERATURE_C:
        raise ValueError(
            f"No saturation pressure at {T_c:.1f} degC: it is above the critical "
            f"temperature ({CRITICAL_TEMPERATURE_C} degC)."
        )
    p_pa = PropsSI("P", "T", T_c + KELVIN_OFFSET, "Q", 0, _COOLPROP_FLUID[_active_backend])
    return p_pa / PA_PER_BAR


def saturated_liquid(p_bar: float) -> State:
    """Saturated liquid (x = 0) at pressure p: the 'f' column of a steam table."""
    _require_subcritical(p_bar)
    return _saturated_state(p_bar, 0, _active_backend)


def saturated_vapour(p_bar: float) -> State:
    """Saturated vapour (x = 1) at pressure p: the 'g' column of a steam table."""
    _require_subcritical(p_bar)
    return _saturated_state(p_bar, 1, _active_backend)


# ---------------------------------------------------------------------------
# States from two properties
# ---------------------------------------------------------------------------

def state_pT(p_bar: float, T_c: float) -> State:
    """Single-phase state from pressure and temperature.

    Use this for compressed liquid, superheated steam or supercritical fluid.
    It must not be used on the saturation line, where p and T are not
    independent.
    """
    h = _call("H", "P", p_bar * PA_PER_BAR, "T", T_c + KELVIN_OFFSET) / 1000.0
    s = _call("S", "P", p_bar * PA_PER_BAR, "T", T_c + KELVIN_OFFSET) / 1000.0
    v = 1.0 / _call("D", "P", p_bar * PA_PER_BAR, "T", T_c + KELVIN_OFFSET)
    return State(p=p_bar, T=T_c, h=h, s=s, v=v, x=None, phase=_single_phase_name(p_bar, T_c))


def state_px(p_bar: float, x: float) -> State:
    """Saturated or wet state from pressure and dryness fraction (lever rule)."""
    liquid = saturated_liquid(p_bar)
    vapour = saturated_vapour(p_bar)
    return _wet_state(liquid, vapour, x)


def state_ph(p_bar: float, h: float) -> State:
    """State from pressure and enthalpy (valid in every region)."""
    if p_bar < CRITICAL_PRESSURE_BAR:
        liquid = saturated_liquid(p_bar)
        vapour = saturated_vapour(p_bar)
        # Between hf and hg the fluid is a liquid-vapour mixture.
        if liquid.h <= h <= vapour.h:
            x = (h - liquid.h) / (vapour.h - liquid.h)
            return _wet_state(liquid, vapour, x)
    T_c = _call("T", "P", p_bar * PA_PER_BAR, "H", h * 1000.0) - KELVIN_OFFSET
    s = _call("S", "P", p_bar * PA_PER_BAR, "H", h * 1000.0) / 1000.0
    v = 1.0 / _call("D", "P", p_bar * PA_PER_BAR, "H", h * 1000.0)
    return State(p=p_bar, T=T_c, h=h, s=s, v=v, x=None, phase=_single_phase_name(p_bar, T_c))


def state_ps(p_bar: float, s: float) -> State:
    """State from pressure and entropy (valid in every region).

    This is the function behind every isentropic step: an ideal turbine or
    pump keeps entropy constant, so the ideal outlet state is fixed by the
    outlet pressure and the inlet entropy.
    """
    if p_bar < CRITICAL_PRESSURE_BAR:
        liquid = saturated_liquid(p_bar)
        vapour = saturated_vapour(p_bar)
        # Between sf and sg the fluid is a liquid-vapour mixture.
        if liquid.s <= s <= vapour.s:
            x = (s - liquid.s) / (vapour.s - liquid.s)
            return _wet_state(liquid, vapour, x)
    T_c = _call("T", "P", p_bar * PA_PER_BAR, "S", s * 1000.0) - KELVIN_OFFSET
    h = _call("H", "P", p_bar * PA_PER_BAR, "S", s * 1000.0) / 1000.0
    v = 1.0 / _call("D", "P", p_bar * PA_PER_BAR, "S", s * 1000.0)
    return State(p=p_bar, T=T_c, h=h, s=s, v=v, x=None, phase=_single_phase_name(p_bar, T_c))


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _call(output: str, name1: str, value1: float, name2: str, value2: float) -> float:
    """One CoolProp lookup with the active formulation (SI units in and out)."""
    return PropsSI(output, name1, value1, name2, value2, _COOLPROP_FLUID[_active_backend])


def _require_subcritical(p_bar: float) -> None:
    if p_bar >= CRITICAL_PRESSURE_BAR:
        raise ValueError(
            f"No saturation state at {p_bar:.1f} bar: it is above the critical "
            f"pressure ({CRITICAL_PRESSURE_BAR} bar)."
        )


# Saturation values are looked up many times at the same few pressures
# (condenser, each heater), so they are remembered.  The backend name is part
# of the key so that switching formulation never returns a stale value.
@lru_cache(maxsize=4096)
def _saturation_temperature(p_bar: float, backend: str) -> float:
    T_k = PropsSI("T", "P", p_bar * PA_PER_BAR, "Q", 0, _COOLPROP_FLUID[backend])
    return T_k - KELVIN_OFFSET


@lru_cache(maxsize=4096)
def _saturated_state(p_bar: float, x: int, backend: str) -> State:
    fluid = _COOLPROP_FLUID[backend]
    p_pa = p_bar * PA_PER_BAR
    return State(
        p=p_bar,
        T=PropsSI("T", "P", p_pa, "Q", x, fluid) - KELVIN_OFFSET,
        h=PropsSI("H", "P", p_pa, "Q", x, fluid) / 1000.0,
        s=PropsSI("S", "P", p_pa, "Q", x, fluid) / 1000.0,
        v=1.0 / PropsSI("D", "P", p_pa, "Q", x, fluid),
        x=float(x),
        phase="saturated liquid" if x == 0 else "saturated vapour",
    )


def _wet_state(liquid: State, vapour: State, x: float) -> State:
    """Lever rule: every specific property of a mixture is mass-weighted."""
    if x <= 0.0:
        return liquid
    if x >= 1.0:
        return vapour
    return State(
        p=liquid.p,
        T=liquid.T,  # a boiling mixture stays at the saturation temperature
        h=liquid.h + x * (vapour.h - liquid.h),
        s=liquid.s + x * (vapour.s - liquid.s),
        v=liquid.v + x * (vapour.v - liquid.v),
        x=x,
        phase="wet steam",
    )


def _single_phase_name(p_bar: float, T_c: float) -> str:
    if p_bar >= CRITICAL_PRESSURE_BAR:
        if T_c >= CRITICAL_TEMPERATURE_C:
            return "supercritical fluid"
        return "compressed liquid"
    if T_c < saturation_temperature(p_bar):
        return "compressed liquid"
    return "superheated steam"
