"""The two machines of the cycle: turbine and pump.

Isentropic efficiency
---------------------
A real turbine or pump is adiabatic (no heat exchange) but not reversible:
friction makes entropy rise.  We cannot calculate that from first principles
here, so the real machine is compared with an ideal one working between the
same inlet state and the same outlet pressure:

    turbine   eta_t = real work out  / ideal work out = (h_in - h_out) / (h_in - h_out_s)
    pump      eta_p = ideal work in  / real work in   = (h_out_s - h_in) / (h_out - h_in)

h_out_s is the outlet enthalpy of the ideal (isentropic) machine: the state at
the outlet pressure with the inlet entropy.  The real outlet state is then
fixed by the outlet pressure and the real outlet enthalpy.
"""

from typing import Dict, List, Optional, Tuple

from dataclasses import dataclass

from rankine import steam
from rankine.inputs import CycleInputs, InputError
from rankine.records import Pump, TurbineSegment
from rankine.steam import State

# 1 bar * 1 m^3/kg = 1e5 N/m^2 * m^3/kg = 1e5 J/kg = 100 kJ/kg
KJ_PER_BAR_M3 = 100.0

# Kinds of point along the turbine.
INLET = "inlet"
EXTRACTION = "extraction"
COLD_REHEAT = "cold reheat"
HOT_REHEAT = "hot reheat"
EXHAUST = "exhaust"


def expand(inlet: State, outlet_pressure_bar: float, efficiency: float) -> Tuple[State, State]:
    """Adiabatic expansion in a turbine.  Returns (real outlet, ideal outlet)."""
    # Ideal turbine: reversible and adiabatic, so entropy stays constant.
    ideal_outlet = steam.state_ps(outlet_pressure_bar, inlet.s)
    if efficiency == 1.0:
        return ideal_outlet, ideal_outlet   # an ideal turbine ends exactly there
    # The real turbine delivers only a fraction eta of the ideal enthalpy drop;
    # the rest stays in the steam as extra enthalpy at the outlet.
    h_out = inlet.h - efficiency * (inlet.h - ideal_outlet.h)
    return steam.state_ph(outlet_pressure_bar, h_out), ideal_outlet


def compress(name: str, mass: float, inlet: State, outlet_pressure_bar: float,
             efficiency: float) -> Pump:
    """Adiabatic compression of liquid water in a pump."""
    # Ideal pump: constant entropy.
    ideal_outlet = steam.state_ps(outlet_pressure_bar, inlet.s)
    # The real pump needs more work than the ideal one; the extra work ends up
    # as a slightly higher outlet enthalpy (the water leaves a little warmer).
    work = (ideal_outlet.h - inlet.h) / efficiency
    if efficiency == 1.0:
        outlet = ideal_outlet               # an ideal pump ends exactly there
    else:
        outlet = steam.state_ph(outlet_pressure_bar, inlet.h + work)
    # Classroom estimate.  For an isentropic process dh = v dp, and liquid water
    # is nearly incompressible, so v can be taken as constant at its inlet value:
    #     ideal work = v_in * (p_out - p_in)
    work_v_dp = inlet.v * (outlet_pressure_bar - inlet.p) * KJ_PER_BAR_M3 / efficiency
    return Pump(name=name, mass=mass, inlet=inlet, outlet=outlet, work=work, work_v_dp=work_v_dp)


@dataclass(frozen=True)
class ExpansionPoint:
    """A point of interest along the turbine, from inlet to exhaust."""

    kind: str               # INLET, EXTRACTION, COLD_REHEAT, HOT_REHEAT or EXHAUST
    state: State
    heater: Optional[int]   # heater number fed from this point (extraction points only)
    ideal_state: Optional[State] = None  # isentropic end state of the segment ending here


def expansion_line(inputs: CycleInputs, heater_pressures: List[float]) -> List[ExpansionPoint]:
    """Steam states along the turbine, from main steam to exhaust.

    The turbine is cut into segments at every extraction and at the reheat
    point, and the isentropic efficiency is applied to each segment in turn:
    each segment starts from the REAL outlet state of the one before it.

    The states do not depend on how much steam is extracted (specific
    properties do not depend on mass flow), so the whole line can be
    calculated before the heater balances.
    """
    # Collect the pressures at which something happens, highest first.
    events = [(p, EXTRACTION, number) for number, p in enumerate(heater_pressures, start=1)]
    if inputs.reheat:
        events.append((inputs.reheat_pressure_bar, COLD_REHEAT, None))
    # Sort by falling pressure.  If an extraction is at exactly the reheat
    # pressure it is listed first: it is taken from the cold-reheat line
    # (before the reheater), as the top heater is in many plants.
    events.sort(key=lambda event: (-event[0], event[1] != EXTRACTION))

    main_steam = steam.state_pT(inputs.boiler_pressure_bar, inputs.main_steam_temp_c)
    points = [ExpansionPoint(INLET, main_steam, None)]
    current = main_steam

    for pressure, kind, heater in events:
        ideal = None
        if pressure < current.p:
            current, ideal = expand(current, pressure, inputs.turbine_efficiency)
        points.append(ExpansionPoint(kind, current, heater, ideal))
        if kind == COLD_REHEAT:
            # Reheater: constant-pressure heating back to the reheat temperature.
            hot_reheat = steam.state_pT(pressure, inputs.reheat_temp_c)
            if hot_reheat.h <= current.h:
                raise InputError(
                    f"Reheat temperature ({inputs.reheat_temp_c:.1f} degC) is not above the "
                    f"temperature of the steam leaving the high-pressure turbine "
                    f"({current.T:.1f} degC), so the reheater would add no heat."
                )
            current = hot_reheat
            points.append(ExpansionPoint(HOT_REHEAT, current, None))

    exhaust, ideal = expand(current, inputs.condenser_pressure_bar, inputs.turbine_efficiency)
    points.append(ExpansionPoint(EXHAUST, exhaust, None, ideal))
    return points


def turbine_flows(points: List[ExpansionPoint],
                  extraction_fractions: Dict[int, float]) -> Tuple[List[TurbineSegment], float]:
    """Mass flow through each turbine segment, and through the reheater.

    Starts with 1 kg at the turbine inlet and removes each extraction as it is
    passed.  Returns (segments, reheat flow).
    """
    segments = []
    reheat_flow = 0.0
    flow = 1.0
    for previous, point in zip(points, points[1:]):
        if point.kind == HOT_REHEAT:
            # The step cold reheat -> hot reheat is the reheater, not a turbine.
            reheat_flow = flow
        elif point.state.p < previous.state.p:
            segments.append(TurbineSegment(previous.state, point.state, point.ideal_state, flow))
        if point.kind == EXTRACTION:
            flow -= extraction_fractions[point.heater]
    return segments, reheat_flow
