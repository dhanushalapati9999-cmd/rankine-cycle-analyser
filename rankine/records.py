"""Plain data records that carry results between the modules.

There is no physics in this file: these classes only name and group numbers.
All mass flows are "per kg of main steam", i.e. kg of this stream for every
1 kg of steam entering the turbine.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from rankine.inputs import CycleInputs
from rankine.steam import State


@dataclass(frozen=True)
class Stream:
    """A flow entering or leaving a component."""

    name: str
    mass: float   # kg per kg of main steam
    state: State


@dataclass(frozen=True)
class Pump:
    name: str
    mass: float            # kg per kg of main steam passing through this pump
    inlet: State
    outlet: State
    work: float            # real work input, kJ per kg of water pumped (= h_out - h_in)
    work_v_dp: float       # the v*dp estimate of the same quantity, kJ/kg


@dataclass(frozen=True)
class Heater:
    number: int            # 1 = lowest pressure
    kind: str              # "open", "deaerator" or "closed"
    pressure_bar: float    # steam-side pressure = extraction pressure
    extraction_fraction: float   # kg extracted per kg of main steam
    feedwater_in: State
    feedwater_out: State
    inlets: List[Stream]   # every stream entering the heater
    outlets: List[Stream]  # every stream leaving the heater


@dataclass(frozen=True)
class TurbineSegment:
    """Expansion between two neighbouring points of the turbine."""

    inlet: State
    outlet: State
    ideal_outlet: State    # where an isentropic expansion would have ended
    mass: float            # kg per kg of main steam flowing through this segment


@dataclass(frozen=True)
class StatePoint:
    """One numbered row of the state table / one labelled dot on the T-s diagram."""

    number: int
    description: str
    state: State
    mass: float            # kg per kg of main steam arriving at this point


@dataclass(frozen=True)
class ProcessPath:
    """A line to draw on the T-s diagram.

    kind "isobar": a constant-pressure process (heating, condensing).  The
                   plot follows the real shape of the isobar between the two
                   states.
    kind "line":   a pump, a turbine segment or a throttle valve.  Only the end
                   states are known, so the plot joins them with a straight line.
    """

    name: str
    kind: str              # "isobar" or "line"
    group: str             # "cycle", "extraction" or "drain"
    start: State
    end: State


@dataclass
class FeedwaterTrain:
    """Everything between the condenser outlet and the boiler inlet."""

    boiler_inlet: State
    condensate_flow: float                   # flow leaving the condenser hotwell
    pumps: List[Pump]
    heaters: List[Heater]
    extraction_fractions: Dict[int, float]   # heater number -> kg per kg of main steam
    feedwater_points: List[Stream]           # condenser outlet ... boiler inlet, in flow order
    drain_points: List[Stream]               # heater drains (closed-heater model only)
    drains_to_condenser: List[Stream]        # drain flows that end up in the condenser
    paths: List[ProcessPath]


@dataclass
class CycleResult:
    """The solved cycle.  Specific quantities are per kg of main steam."""

    inputs: CycleInputs
    backend: str                             # which property formulation was used
    final_feedwater_temp_c: Optional[float]  # None when there are no heaters
    heater_pressures_bar: List[float]

    state_points: List[StatePoint]
    turbine_segments: List[TurbineSegment]
    pumps: List[Pump]
    heaters: List[Heater]
    extraction_fractions: Dict[int, float]
    condenser_inlets: List[Stream]
    condenser_outlet: Stream
    reheat_flow: float                       # kg reheated per kg of main steam (0 if no reheat)
    paths: List[ProcessPath] = field(default_factory=list)

    # Energy terms, kJ per kg of main steam.
    heat_boiler: float = 0.0
    heat_reheat: float = 0.0
    heat_in: float = 0.0
    heat_out: float = 0.0
    work_turbine: float = 0.0
    work_pump: float = 0.0
    work_pump_v_dp: float = 0.0
    work_net: float = 0.0
    energy_balance_error: float = 0.0        # (heat_in - heat_out) - work_net

    # Performance figures.
    efficiency: float = 0.0                  # cycle thermal efficiency, fraction
    heat_rate_kj_per_kwh: float = 0.0
    heat_rate_kcal_per_kwh: float = 0.0
    steam_rate_kg_per_kwh: float = 0.0
    back_work_ratio: float = 0.0
    mean_temp_heat_addition_c: float = 0.0
    carnot_efficiency: float = 0.0
    max_temp_c: float = 0.0
    min_temp_c: float = 0.0
    exhaust: Optional[State] = None
    exhaust_dryness: Optional[float] = None  # None when the exhaust is superheated
