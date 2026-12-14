"""Feedwater train, model 1: every heater is an open (direct-contact) heater.

This is the textbook regenerative cycle.

Layout (heater 1 is the coldest, heater n the hottest):

    condenser -> pump -> [heater 1] -> pump -> [heater 2] -> ... -> [heater n] -> pump -> boiler
                             ^                     ^                    ^
                        extraction 1          extraction 2         extraction n

How an open heater works
------------------------
Extracted steam and feedwater are mixed in one vessel at the extraction
pressure.  Enough steam is extracted to bring the water exactly to boiling,
so the mixture leaves as SATURATED LIQUID at the heater pressure.  That one
assumption fixes the outlet state (pressure + "saturated liquid").

Because the vessel is at the extraction pressure, the water must be pumped up
to that pressure before it enters, and pumped again after it: n open heaters
need n + 1 pumps.

Balances on heater i (per kg of main steam):

    mass     m_out = y_i + m_in
    energy   m_out * h_out = y_i * h_extraction + m_in * h_in

    =>  y_i = m_out * (h_out - h_in) / (h_extraction - h_in)

The flow leaving the top heater is the full 1 kg going to the boiler, so the
heaters are solved from the top down: each one gives the flow that the heater
below it must deliver.
"""

from dataclasses import replace
from typing import Dict, List

from rankine import steam
from rankine.inputs import CycleInputs, InputError
from rankine.machines import compress
from rankine.records import FeedwaterTrain, Heater, ProcessPath, Stream
from rankine.steam import State


def solve_open_heater_train(inputs: CycleInputs, heater_pressures: List[float],
                            extraction_states: Dict[int, State],
                            condenser_outlet: State) -> FeedwaterTrain:
    n = len(heater_pressures)

    # --- States (they do not depend on the mass flows) ----------------------
    # Water leaves each open heater as saturated liquid at the heater pressure.
    heater_outlets = [steam.saturated_liquid(p) for p in heater_pressures]

    # Pump k takes water from the condenser (k = 0) or from heater k, and
    # delivers it to the next heater, or to the boiler after the last heater.
    pump_inlets = [condenser_outlet] + heater_outlets
    pump_delivery_pressures = heater_pressures + [inputs.boiler_pressure_bar]

    # What a pump does to 1 kg of water does not depend on how many kg flow
    # through it, so the pump outlet states can be found before the flows.
    pumps_per_kg = [
        compress(_pump_name(k, n), 1.0, pump_inlets[k], pump_delivery_pressures[k],
                 inputs.pump_efficiency)
        for k in range(n + 1)
    ]

    # --- Mass flows, from the top heater down -------------------------------
    # flow_after[k] = flow leaving heater k (and passing through pump k).
    # Heater n feeds the boiler, so flow_after[n] is the full 1 kg.
    flow_after = [0.0] * (n + 1)
    flow_after[n] = 1.0
    extraction_fractions = {}

    for number in range(n, 0, -1):          # heater number, n down to 1
        m_out = flow_after[number]
        h_out = heater_outlets[number - 1].h
        h_extraction = extraction_states[number].h
        h_in = pumps_per_kg[number - 1].outlet.h   # water arriving from the pump below

        # Energy balance of the mixing vessel, solved for the steam fraction.
        y = m_out * (h_out - h_in) / (h_extraction - h_in)
        m_in = m_out - y
        if y <= 0.0 or m_in <= 0.0:
            raise InputError(
                f"Heater {number} cannot be balanced with these inputs (it would need "
                f"an extraction of {y:.3f} kg per kg). Check the heater pressures."
            )
        extraction_fractions[number] = y
        flow_after[number - 1] = m_in

    # Now that the flows are known, attach them to the pumps.
    pumps = [replace(pump, mass=flow_after[k]) for k, pump in enumerate(pumps_per_kg)]

    # --- Records for the tables and the T-s diagram -------------------------
    heaters = []
    for number in range(1, n + 1):
        y = extraction_fractions[number]
        feed = pumps[number - 1]
        outlet = heater_outlets[number - 1]
        heaters.append(Heater(
            number=number,
            kind="open",
            pressure_bar=heater_pressures[number - 1],
            extraction_fraction=y,
            feedwater_in=feed.outlet,
            feedwater_out=outlet,
            inlets=[Stream("extraction steam", y, extraction_states[number]),
                    Stream("feedwater in", feed.mass, feed.outlet)],
            outlets=[Stream("feedwater out", flow_after[number], outlet)],
        ))

    feedwater_points = [Stream("Condenser outlet (saturated liquid)", flow_after[0], condenser_outlet)]
    paths = []
    for k, pump in enumerate(pumps):
        feedwater_points.append(Stream(f"{pump.name} outlet", pump.mass, pump.outlet))
        paths.append(ProcessPath(pump.name, "line", "cycle", pump.inlet, pump.outlet))
        if k < n:
            heater = heaters[k]
            feedwater_points.append(Stream(
                f"Heater {heater.number} outlet (saturated liquid)",
                flow_after[k + 1], heater.feedwater_out))
            # Water is heated at the heater pressure up to saturation ...
            paths.append(ProcessPath(f"Heater {heater.number}: feedwater heating", "isobar",
                                     "cycle", heater.feedwater_in, heater.feedwater_out))
            # ... while the extracted steam cools and condenses at the same pressure.
            paths.append(ProcessPath(f"Extraction to heater {heater.number}", "isobar",
                                     "extraction", extraction_states[heater.number],
                                     heater.feedwater_out))

    return FeedwaterTrain(
        boiler_inlet=pumps[n].outlet,
        condensate_flow=flow_after[0],
        pumps=pumps,
        heaters=heaters,
        extraction_fractions=extraction_fractions,
        feedwater_points=feedwater_points,
        drain_points=[],
        drains_to_condenser=[],
        paths=paths,
    )


def _pump_name(k: int, n_heaters: int) -> str:
    if n_heaters == 0:
        return "Feed pump"
    if k == 0:
        return "Condensate pump"
    if k == n_heaters:
        return "Boiler feed pump"
    return f"Booster pump after heater {k}"
