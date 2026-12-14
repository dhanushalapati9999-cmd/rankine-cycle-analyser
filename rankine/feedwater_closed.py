"""Feedwater train, model 2: one open heater (the deaerator), the rest closed.

This is closer to a real power station than model 1.

Layout for 6 heaters (heater 1 is the coldest):

                       LP closed heaters    deaerator       HP closed heaters
    condenser -> CEP -> [1] -> [2] -> [3] -> [4 open] -> BFP -> [5] -> [6] -> boiler
        ^                |      |      |       ^                 |      |
        +--- drains -----+<-----+<-----+       +---- drains -----+<-----+

    CEP = condensate extraction pump (condenser pressure -> deaerator pressure)
    BFP = boiler feed pump           (deaerator pressure -> boiler pressure)

How a closed heater works
-------------------------
Feedwater flows inside tubes; extracted steam condenses on the outside of the
tubes.  The two streams never mix, so they can be at different pressures and
only two pumps are needed for the whole train.

    Steam side   The steam condenses at the extraction pressure and leaves as
                 SATURATED LIQUID at that pressure (the "drain").
    Water side   The feedwater cannot quite reach the condensing temperature.
                 It leaves TTD below it:
                     T_feedwater_out = T_sat(extraction pressure) - TTD
                 TTD is the terminal temperature difference, an input.

Where the drains go ("cascaded backward")
-----------------------------------------
The drain is still hot, pressurised water.  It is let down through a valve
(throttled: no work, no heat, so its enthalpy does not change) into the next
heater at lower pressure, where it gives up some more heat and joins that
heater's drain.  The HP drains end up in the deaerator; the LP drains end up
in the condenser.

Balances, per kg of main steam
------------------------------
Closed heater i (feedwater flow m_fw, drain d_in arriving from the heater above):

    mass, steam side   d_out = y_i + d_in
    energy             y_i * h_extraction + d_in * h_drain_in + m_fw * h_fw_in
                           = d_out * h_drain_out + m_fw * h_fw_out

    =>  y_i = [ m_fw * (h_fw_out - h_fw_in) - d_in * (h_drain_in - h_drain_out) ]
              / (h_extraction - h_drain_out)

Deaerator (an open heater that also receives the HP drains D_hp; 1 kg leaves):

    mass     1 = y + D_hp + m_condensate
    energy   y * h_extraction + D_hp * h_drain + m_condensate * h_fw_in = 1 * h_out

The order of solution follows from what is known: the HP heaters carry the
full 1 kg of feedwater, so they are solved first (top down); then the
deaerator, which gives the condensate flow; then the LP heaters.
"""

from dataclasses import replace
from typing import Dict, List

from rankine import steam
from rankine.extraction import deaerator_position
from rankine.feedwater_open import solve_open_heater_train
from rankine.inputs import CycleInputs, InputError
from rankine.machines import compress
from rankine.records import FeedwaterTrain, Heater, ProcessPath, Stream
from rankine.steam import State


def solve_closed_heater_train(inputs: CycleInputs, heater_pressures: List[float],
                              extraction_states: Dict[int, State],
                              condenser_outlet: State) -> FeedwaterTrain:
    n = len(heater_pressures)
    if n == 0:
        # No heaters: both models reduce to a single feed pump.
        return solve_open_heater_train(inputs, heater_pressures, extraction_states,
                                       condenser_outlet)

    deaerator = deaerator_position(n)
    lp_heaters = list(range(1, deaerator))            # closed heaters below the deaerator
    hp_heaters = list(range(deaerator + 1, n + 1))    # closed heaters above it
    p_deaerator = heater_pressures[deaerator - 1]
    pressure = {number: heater_pressures[number - 1] for number in range(1, n + 1)}

    # --- States that do not depend on the mass flows ------------------------
    deaerator_outlet = steam.saturated_liquid(p_deaerator)
    condensate_pump = compress("Condensate pump", 1.0, condenser_outlet, p_deaerator,
                               inputs.pump_efficiency)
    feed_pump = compress("Boiler feed pump", 1.0, deaerator_outlet,
                         inputs.boiler_pressure_bar, inputs.pump_efficiency)

    # Steam side of each closed heater: the drain is saturated liquid.
    drain = {number: steam.saturated_liquid(pressure[number])
             for number in lp_heaters + hp_heaters}

    # Water side of each closed heater: the outlet is fixed by the water
    # pressure and the temperature T_sat(heater) - TTD.  LP heaters sit
    # between the two pumps (deaerator pressure); HP heaters come after the
    # feed pump (boiler pressure).
    feedwater_out = {}
    for number in lp_heaters + hp_heaters:
        water_pressure = p_deaerator if number in lp_heaters else inputs.boiler_pressure_bar
        T_out = steam.saturation_temperature(pressure[number]) - inputs.ttd_c
        feedwater_out[number] = steam.state_pT(water_pressure, T_out)
    feedwater_out[deaerator] = deaerator_outlet

    # Each heater receives the water that left the heater before it; the
    # first heater after each pump receives the pump's outlet.
    feedwater_in = {}
    for number in range(1, n + 1):
        if number == 1:
            feedwater_in[number] = condensate_pump.outlet
        elif number == deaerator + 1:
            feedwater_in[number] = feed_pump.outlet
        else:
            feedwater_in[number] = feedwater_out[number - 1]

    # --- Mass flows ----------------------------------------------------------
    extraction_fractions = {}
    drain_flow = {}    # flow leaving each closed heater's steam side

    # 1. HP heaters, from the top down.  The feedwater flow is the full 1 kg.
    _balance_closed_heaters(list(reversed(hp_heaters)), 1.0, extraction_states, feedwater_in,
                            feedwater_out, drain, extraction_fractions, drain_flow)
    hp_drain_flow = drain_flow[hp_heaters[0]] if hp_heaters else 0.0

    # 2. Deaerator.  Mixing balance, solved for its own extraction fraction.
    h_in = feedwater_in[deaerator].h
    h_extraction = extraction_states[deaerator].h
    heat_from_hp_drains = hp_drain_flow * (drain[hp_heaters[0]].h - h_in) if hp_heaters else 0.0
    y_deaerator = (deaerator_outlet.h - h_in - heat_from_hp_drains) / (h_extraction - h_in)
    condensate_flow = 1.0 - y_deaerator - hp_drain_flow
    if y_deaerator <= 0.0 or condensate_flow <= 0.0:
        raise InputError(
            f"The deaerator (heater {deaerator}) cannot be balanced with these inputs "
            f"(it would need an extraction of {y_deaerator:.3f} kg per kg)."
        )
    extraction_fractions[deaerator] = y_deaerator

    # 3. LP heaters, from the top down.  They carry the condensate flow only.
    _balance_closed_heaters(list(reversed(lp_heaters)), condensate_flow, extraction_states,
                            feedwater_in, feedwater_out, drain, extraction_fractions, drain_flow)
    lp_drain_flow = drain_flow[lp_heaters[0]] if lp_heaters else 0.0

    # --- Records for the tables and the T-s diagram -------------------------
    pumps = [replace(condensate_pump, mass=condensate_flow), feed_pump]
    heaters = []
    for number in range(1, n + 1):
        # Water arriving at the deaerator and below it is the condensate flow;
        # above the deaerator it is the full 1 kg.
        water_flow = condensate_flow if number <= deaerator else 1.0
        inlets = [Stream("extraction steam", extraction_fractions[number], extraction_states[number]),
                  Stream("feedwater in", water_flow, feedwater_in[number])]
        # Drain arriving from the heater above (none for the top heater of each group).
        if number + 1 in drain_flow:
            inlets.append(Stream(f"drain from heater {number + 1}", drain_flow[number + 1],
                                 drain[number + 1]))
        if number == deaerator:
            outlets = [Stream("feedwater out", 1.0, deaerator_outlet)]
        else:
            outlets = [Stream("feedwater out", water_flow, feedwater_out[number]),
                       Stream("drain out", drain_flow[number], drain[number])]
        heaters.append(Heater(
            number=number,
            kind="deaerator" if number == deaerator else "closed",
            pressure_bar=pressure[number],
            extraction_fraction=extraction_fractions[number],
            feedwater_in=feedwater_in[number],
            feedwater_out=feedwater_out[number],
            inlets=inlets,
            outlets=outlets,
        ))

    feedwater_points = [
        Stream("Condenser outlet (saturated liquid)", condensate_flow, condenser_outlet),
        Stream("Condensate pump outlet", condensate_flow, condensate_pump.outlet),
    ]
    for number in lp_heaters:
        feedwater_points.append(Stream(f"Heater {number} feedwater outlet", condensate_flow,
                                       feedwater_out[number]))
    feedwater_points.append(Stream(f"Deaerator (heater {deaerator}) outlet (saturated liquid)",
                                   1.0, deaerator_outlet))
    feedwater_points.append(Stream("Boiler feed pump outlet", 1.0, feed_pump.outlet))
    for number in hp_heaters:
        feedwater_points.append(Stream(f"Heater {number} feedwater outlet", 1.0,
                                       feedwater_out[number]))

    drain_points = [Stream(f"Heater {number} drain (saturated liquid)", drain_flow[number],
                           drain[number]) for number in lp_heaters + hp_heaters]
    drains_to_condenser = []
    if lp_heaters:
        drains_to_condenser.append(Stream("drain from heater 1", lp_drain_flow, drain[1]))

    paths = _ts_paths(inputs, heaters, pumps, deaerator, drain, pressure, extraction_states)

    return FeedwaterTrain(
        boiler_inlet=feedwater_points[-1].state,
        condensate_flow=condensate_flow,
        pumps=pumps,
        heaters=heaters,
        extraction_fractions=extraction_fractions,
        feedwater_points=feedwater_points,
        drain_points=drain_points,
        drains_to_condenser=drains_to_condenser,
        paths=paths,
    )


def _balance_closed_heaters(numbers_top_down: List[int], water_flow: float,
                            extraction_states: Dict[int, State],
                            feedwater_in: Dict[int, State], feedwater_out: Dict[int, State],
                            drain: Dict[int, State], extraction_fractions: Dict[int, float],
                            drain_flow: Dict[int, float]) -> None:
    """Energy balance on a group of closed heaters whose drains cascade downward.

    Fills in extraction_fractions and drain_flow for each heater in the group.
    """
    drain_in_flow = 0.0     # drain arriving from the heater above (none for the top one)
    drain_in_h = 0.0
    for number in numbers_top_down:
        heat_to_water = water_flow * (feedwater_out[number].h - feedwater_in[number].h)
        if heat_to_water <= 0.0:
            raise InputError(
                f"Heater {number} would not heat the feedwater: the water already arrives "
                f"at {feedwater_in[number].T:.1f} degC. Use fewer heaters or a higher final "
                "feedwater temperature."
            )
        # The cascaded drain enters at the enthalpy it left the heater above with
        # (throttling does not change enthalpy) and leaves as part of this
        # heater's drain, so it gives up (h_in - h_out) per kg.
        heat_from_drain = drain_in_flow * (drain_in_h - drain[number].h)
        # Each kg of extracted steam gives up (h_extraction - h_drain).
        y = (heat_to_water - heat_from_drain) / (extraction_states[number].h - drain[number].h)
        if y <= 0.0:
            raise InputError(
                f"Heater {number} cannot be balanced with these inputs: the drain cascading "
                "into it already supplies more heat than its feedwater needs."
            )
        extraction_fractions[number] = y
        drain_flow[number] = y + drain_in_flow
        drain_in_flow = drain_flow[number]
        drain_in_h = drain[number].h


def _ts_paths(inputs: CycleInputs, heaters: List[Heater], pumps, deaerator: int,
              drain: Dict[int, State], pressure: Dict[int, float],
              extraction_states: Dict[int, State]) -> List[ProcessPath]:
    """Lines for the T-s diagram (no physics: only which states to join)."""
    condensate_pump, feed_pump = pumps
    paths = [ProcessPath(condensate_pump.name, "line", "cycle",
                         condensate_pump.inlet, condensate_pump.outlet)]
    for heater in heaters:
        if heater.number == deaerator + 1:
            paths.append(ProcessPath(feed_pump.name, "line", "cycle",
                                     feed_pump.inlet, feed_pump.outlet))
        paths.append(ProcessPath(f"Heater {heater.number}: feedwater heating", "isobar", "cycle",
                                 heater.feedwater_in, heater.feedwater_out))
        # Extracted steam cools and condenses at the heater pressure.
        condensed = heater.feedwater_out if heater.number == deaerator else drain[heater.number]
        paths.append(ProcessPath(f"Extraction to heater {heater.number}", "isobar", "extraction",
                                 extraction_states[heater.number], condensed))
        # Drain let down through a valve to the next lower pressure: constant enthalpy.
        if heater.number != deaerator:
            lower_pressure = (inputs.condenser_pressure_bar if heater.number == 1
                              else pressure[heater.number - 1])
            after_valve = steam.state_ph(lower_pressure, drain[heater.number].h)
            paths.append(ProcessPath(f"Heater {heater.number} drain valve", "line", "drain",
                                     drain[heater.number], after_valve))
    if deaerator == len(heaters):
        paths.append(ProcessPath(feed_pump.name, "line", "cycle",
                                 feed_pump.inlet, feed_pump.outlet))
    return paths
