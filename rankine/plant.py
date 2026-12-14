"""Rough plant-level figures built on top of the cycle result.

The cycle model stops at the steam: it knows nothing about the furnace, the
generator or the station's own power consumption.  These estimates add those
three losses as simple multiplying factors.  They are estimates for
orientation, not a plant heat balance.

    fuel heat --(boiler efficiency)--> heat to steam --(cycle efficiency)--> shaft work
              --(generator efficiency)--> gross electricity
              --(1 - auxiliary fraction)--> net electricity sent out
"""

from dataclasses import dataclass

from rankine.cycle import KJ_PER_KCAL, KJ_PER_KWH
from rankine.records import CycleResult


@dataclass(frozen=True)
class PlantEstimate:
    gross_efficiency: float                # gross electricity / fuel heat
    net_efficiency: float                  # net electricity / fuel heat
    gross_heat_rate_kcal_per_kwh: float    # fuel heat per kWh at the generator terminals
    net_heat_rate_kcal_per_kwh: float      # fuel heat per kWh sent out
    main_steam_flow_t_per_h: float         # main steam flow for the rated gross output


def estimate_plant(result: CycleResult, rating_mw: float, boiler_efficiency: float,
                   generator_efficiency: float, auxiliary_fraction: float) -> PlantEstimate:
    """Estimate unit heat rate and steam flow from the cycle result.

    Simplification: the cycle's net work (turbine minus pumps) is treated as
    the shaft work reaching the generator, as if the feed pumps were driven by
    the turbine shaft.
    """
    gross_efficiency = boiler_efficiency * result.efficiency * generator_efficiency
    net_efficiency = gross_efficiency * (1.0 - auxiliary_fraction)

    # Electrical energy per kg of main steam, kJ/kg.
    electrical_work = result.work_net * generator_efficiency
    # rating [MW] = flow [kg/s] x electrical_work [kJ/kg] / 1000
    flow_kg_per_s = rating_mw * 1000.0 / electrical_work

    return PlantEstimate(
        gross_efficiency=gross_efficiency,
        net_efficiency=net_efficiency,
        gross_heat_rate_kcal_per_kwh=KJ_PER_KWH / gross_efficiency / KJ_PER_KCAL,
        net_heat_rate_kcal_per_kwh=KJ_PER_KWH / net_efficiency / KJ_PER_KCAL,
        main_steam_flow_t_per_h=flow_kg_per_s * 3600.0 / 1000.0,
    )
