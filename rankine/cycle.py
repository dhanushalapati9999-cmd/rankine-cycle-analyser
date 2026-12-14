"""Solve the whole cycle and work out its performance.

solve_cycle() is the one function the app and the tests call.  It works in
this order:

    1. check the inputs
    2. choose the heater (extraction) pressures          -> extraction.py
    3. expand the steam through the turbine              -> machines.py
    4. balance the feedwater heaters                     -> feedwater_open.py / feedwater_closed.py
    5. add up heat and work, per kg of main steam        -> this file

Everything is "per kg of main steam" (steam entering the turbine).  With
regeneration the flow is not the same everywhere in the cycle, so every heat
and work term is (mass fraction) x (enthalpy change).

Sign convention: heat_in, heat_out, work_turbine and work_pump are all
positive numbers.  First law for the cycle:

    heat_in - heat_out = work_turbine - work_pump = work_net
"""

from typing import List

from rankine import steam
from rankine.extraction import final_feedwater_temp, heater_pressures
from rankine.feedwater_closed import solve_closed_heater_train
from rankine.feedwater_open import solve_open_heater_train
from rankine.inputs import OPEN_HEATERS, CycleInputs, InputError, validate_inputs
from rankine.machines import (
    COLD_REHEAT,
    EXHAUST,
    EXTRACTION,
    HOT_REHEAT,
    INLET,
    ExpansionPoint,
    expansion_line,
    turbine_flows,
)
from rankine.records import CycleResult, FeedwaterTrain, ProcessPath, StatePoint, Stream

KJ_PER_KWH = 3600.0     # 1 kWh = 3600 kJ
KJ_PER_KCAL = 4.1868    # International Steam Table calorie
KELVIN_OFFSET = 273.15


def solve_cycle(inputs: CycleInputs) -> CycleResult:
    """Solve the cycle described by `inputs`.  Raises InputError for impossible inputs."""
    validate_inputs(inputs)

    pressures = heater_pressures(inputs)

    # Condenser outlet: the condensate leaves as saturated liquid at condenser
    # pressure (no sub-cooling), so the state is fixed by the pressure alone.
    condenser_liquid = steam.saturated_liquid(inputs.condenser_pressure_bar)

    # Turbine: steam states at the inlet, every extraction, reheat and exhaust.
    points = expansion_line(inputs, pressures)
    extraction_states = {pt.heater: pt.state for pt in points if pt.kind == EXTRACTION}

    # Feedwater heaters and pumps: gives the extraction fractions and the
    # state of the water entering the boiler.
    if inputs.heater_model == OPEN_HEATERS:
        train = solve_open_heater_train(inputs, pressures, extraction_states, condenser_liquid)
    else:
        train = solve_closed_heater_train(inputs, pressures, extraction_states, condenser_liquid)

    # With the extraction fractions known, find the flow in each turbine segment.
    segments, reheat_flow = turbine_flows(points, train.extraction_fractions)
    exhaust = points[-1].state
    exhaust_flow = 1.0 - sum(train.extraction_fractions.values())
    if exhaust_flow <= 0.0:
        raise InputError("The heaters would extract all of the steam; nothing reaches the condenser.")

    result = CycleResult(
        inputs=inputs,
        backend=steam.get_backend(),
        final_feedwater_temp_c=final_feedwater_temp(inputs) if inputs.n_heaters > 0 else None,
        heater_pressures_bar=pressures,
        state_points=_number_the_states(points, train, exhaust_flow),
        turbine_segments=segments,
        pumps=train.pumps,
        heaters=train.heaters,
        extraction_fractions=train.extraction_fractions,
        condenser_inlets=[Stream("turbine exhaust", exhaust_flow, exhaust)]
        + train.drains_to_condenser,
        condenser_outlet=Stream("condensate", train.condensate_flow, condenser_liquid),
        reheat_flow=reheat_flow,
        paths=_ts_paths(points, train, condenser_liquid),
        exhaust=exhaust,
        exhaust_dryness=exhaust.x,
    )
    _add_energy_terms(result, points, train)
    _add_performance(result, points, train)
    return result


# ---------------------------------------------------------------------------
# Step 5a: heat and work, kJ per kg of main steam
# ---------------------------------------------------------------------------

def _add_energy_terms(result: CycleResult, points: List[ExpansionPoint],
                      train: FeedwaterTrain) -> None:
    main_steam = points[0].state

    # Boiler: 1 kg of feedwater is heated at constant pressure to main steam.
    # No work is done in a heat exchanger, so heat added = enthalpy rise.
    result.heat_boiler = main_steam.h - train.boiler_inlet.h

    # Reheater: only the steam that was not extracted upstream passes through it.
    result.heat_reheat = 0.0
    for previous, point in zip(points, points[1:]):
        if point.kind == HOT_REHEAT:
            result.heat_reheat = result.reheat_flow * (point.state.h - previous.state.h)
    result.heat_in = result.heat_boiler + result.heat_reheat

    # Condenser: everything that enters (exhaust steam, any heater drains)
    # leaves as saturated liquid.  Heat rejected = enthalpy in - enthalpy out.
    enthalpy_in = sum(stream.mass * stream.state.h for stream in result.condenser_inlets)
    enthalpy_out = result.condenser_outlet.mass * result.condenser_outlet.state.h
    result.heat_out = enthalpy_in - enthalpy_out

    # Turbine: each segment is adiabatic, so work = flow x enthalpy drop.
    result.work_turbine = sum(seg.mass * (seg.inlet.h - seg.outlet.h)
                              for seg in result.turbine_segments)

    # Pumps: work = flow x real enthalpy rise.
    result.work_pump = sum(pump.mass * pump.work for pump in result.pumps)
    result.work_pump_v_dp = sum(pump.mass * pump.work_v_dp for pump in result.pumps)

    result.work_net = result.work_turbine - result.work_pump

    # First-law check.  heat_in, heat_out and the works are added up from
    # different components, so this is zero only if every flow and every
    # heater balance in between is consistent.
    result.energy_balance_error = (result.heat_in - result.heat_out) - result.work_net


# ---------------------------------------------------------------------------
# Step 5b: performance figures
# ---------------------------------------------------------------------------

def _add_performance(result: CycleResult, points: List[ExpansionPoint],
                     train: FeedwaterTrain) -> None:
    inputs = result.inputs

    # Thermal efficiency of the CYCLE: net work per unit of heat given to the
    # steam.  Boiler losses, generator losses and auxiliary power are not in it.
    result.efficiency = result.work_net / result.heat_in

    # Heat rate: heat needed for one kWh of net work.  1 kWh = 3600 kJ.
    result.heat_rate_kj_per_kwh = KJ_PER_KWH / result.efficiency
    result.heat_rate_kcal_per_kwh = result.heat_rate_kj_per_kwh / KJ_PER_KCAL

    # Steam rate (specific steam consumption): kg of main steam per kWh of net work.
    result.steam_rate_kg_per_kwh = KJ_PER_KWH / result.work_net

    # Back-work ratio: the share of turbine work that the pumps take back.
    result.back_work_ratio = result.work_pump / result.work_turbine

    # Mean temperature of heat addition.  For reversible heat transfer
    # dq = T ds, so the single temperature that would take in the same heat
    # with the same entropy change is  T_mean = q_in / (entropy change).
    # The entropy change is summed over the boiler and the reheater, each
    # weighted by its mass flow.  Temperatures must be absolute (kelvin).
    main_steam = points[0].state
    entropy_gain = main_steam.s - train.boiler_inlet.s
    for previous, point in zip(points, points[1:]):
        if point.kind == HOT_REHEAT:
            entropy_gain += result.reheat_flow * (point.state.s - previous.state.s)
    result.mean_temp_heat_addition_c = result.heat_in / entropy_gain - KELVIN_OFFSET

    # Carnot efficiency between the hottest steam temperature and the
    # condenser temperature: the upper limit for any engine between these two
    # temperatures.  The Rankine cycle is below it because most of its heat is
    # taken in at temperatures well below the maximum.
    result.max_temp_c = inputs.main_steam_temp_c
    if inputs.reheat:
        result.max_temp_c = max(result.max_temp_c, inputs.reheat_temp_c)
    result.min_temp_c = steam.saturation_temperature(inputs.condenser_pressure_bar)
    result.carnot_efficiency = 1.0 - (result.min_temp_c + KELVIN_OFFSET) / (
        result.max_temp_c + KELVIN_OFFSET)


# ---------------------------------------------------------------------------
# Book-keeping for the state table and the T-s diagram (no physics below)
# ---------------------------------------------------------------------------

_POINT_DESCRIPTION = {
    INLET: "Main steam (turbine inlet)",
    COLD_REHEAT: "Cold reheat (HP turbine exhaust)",
    HOT_REHEAT: "Hot reheat (reheater outlet)",
    EXHAUST: "Turbine exhaust (condenser inlet)",
}


def _number_the_states(points: List[ExpansionPoint], train: FeedwaterTrain,
                       exhaust_flow: float) -> List[StatePoint]:
    """Number the states in flow order: water side first, then the steam side."""
    rows = [(stream.name, stream.state, stream.mass) for stream in train.feedwater_points]
    rows[-1] = (rows[-1][0] + " = boiler inlet", rows[-1][1], rows[-1][2])

    flow = 1.0   # flow arriving at each turbine point
    for point in points:
        if point.kind == EXTRACTION:
            description = f"Extraction to heater {point.heater}"
        else:
            description = _POINT_DESCRIPTION[point.kind]
        rows.append((description, point.state, flow))
        if point.kind == EXTRACTION:
            flow -= train.extraction_fractions[point.heater]

    rows += [(stream.name, stream.state, stream.mass) for stream in train.drain_points]
    return [StatePoint(number, description, state, mass)
            for number, (description, state, mass) in enumerate(rows, start=1)]


def _ts_paths(points: List[ExpansionPoint], train: FeedwaterTrain, condenser_liquid) -> List[ProcessPath]:
    """The processes to draw on the T-s diagram."""
    paths = list(train.paths)
    main_steam = points[0].state
    paths.append(ProcessPath("Boiler", "isobar", "cycle", train.boiler_inlet, main_steam))
    for previous, point in zip(points, points[1:]):
        if point.kind == HOT_REHEAT:
            paths.append(ProcessPath("Reheater", "isobar", "cycle", previous.state, point.state))
        elif point.state.p < previous.state.p:
            paths.append(ProcessPath("Turbine", "line", "cycle", previous.state, point.state))
    paths.append(ProcessPath("Condenser", "isobar", "cycle", points[-1].state, condenser_liquid))
    return paths
