"""Typical steam conditions of Indian coal-fired units, for the preset menu.

THESE ARE TYPICAL VALUES, NOT DATA FOR ANY PARTICULAR PLANT.

What is well established (BHEL / CEA published figures):
    210 MW  150 kg/cm² (abs), 535 / 535 °C                      subcritical
    500 MW  170 kg/cm² (abs), 537 / 537 °C                      subcritical
    660 MW  247 kg/cm² (abs), 565 / 593 °C (later units)        supercritical
    800 MW  247 kg/cm² (abs), 565 / 593 °C                      supercritical

Indian nameplate pressures are quoted in kg/cm² (also written "ata"), not
bar: 1 kg/cm² = 0.980665 bar.  So "170" means 166.7 bar and "247" means
242.2 bar.

What is a representative assumption, chosen to be plausible for the class of
unit: the reheat pressure and final feedwater temperature (taken from
published comparison tables where found), the number of heaters, the
condenser pressure and the turbine and pump efficiencies.  The 660 MW and
800 MW presets have the same steam conditions, as most Indian units of these
sizes do, so they give the same cycle efficiency; only the rating differs.
"""

from rankine.inputs import CLOSED_HEATERS, CycleInputs

BAR_PER_KG_CM2 = 0.980665


def _bar(kg_per_cm2: float) -> float:
    return round(kg_per_cm2 * BAR_PER_KG_CM2, 1)


# name -> (rating in MW, cycle inputs, one-line description)
PRESETS = {
    "210 MW subcritical (typical)": (
        210.0,
        CycleInputs(
            boiler_pressure_bar=_bar(150), main_steam_temp_c=535.0,
            condenser_pressure_bar=0.10,
            reheat=True, reheat_pressure_bar=35.0, reheat_temp_c=535.0,
            turbine_efficiency=0.88, pump_efficiency=0.80,
            n_heaters=6, heater_model=CLOSED_HEATERS,
            final_feedwater_temp_c=240.0, ttd_c=3.0,
        ),
        "150 kg/cm² (147.1 bar), 535/535 °C, 6 heaters (3 LP + deaerator + 2 HP)",
    ),
    "500 MW subcritical (typical)": (
        500.0,
        CycleInputs(
            boiler_pressure_bar=_bar(170), main_steam_temp_c=537.0,
            condenser_pressure_bar=0.10,
            reheat=True, reheat_pressure_bar=_bar(40.5), reheat_temp_c=537.0,
            turbine_efficiency=0.88, pump_efficiency=0.80,
            n_heaters=6, heater_model=CLOSED_HEATERS,
            final_feedwater_temp_c=253.0, ttd_c=3.0,
        ),
        "170 kg/cm² (166.7 bar), 537/537 °C, 6 heaters (3 LP + deaerator + 2 HP)",
    ),
    "660 MW supercritical (typical)": (
        660.0,
        CycleInputs(
            boiler_pressure_bar=_bar(247), main_steam_temp_c=565.0,
            condenser_pressure_bar=0.10,
            reheat=True, reheat_pressure_bar=_bar(54), reheat_temp_c=593.0,
            turbine_efficiency=0.90, pump_efficiency=0.80,
            n_heaters=8, heater_model=CLOSED_HEATERS,
            final_feedwater_temp_c=290.0, ttd_c=3.0,
        ),
        "247 kg/cm² (242.2 bar), 565/593 °C, 8 heaters (4 LP + deaerator + 3 HP)",
    ),
    "800 MW supercritical (typical)": (
        800.0,
        CycleInputs(
            boiler_pressure_bar=_bar(247), main_steam_temp_c=565.0,
            condenser_pressure_bar=0.10,
            reheat=True, reheat_pressure_bar=_bar(54), reheat_temp_c=593.0,
            turbine_efficiency=0.90, pump_efficiency=0.80,
            n_heaters=8, heater_model=CLOSED_HEATERS,
            final_feedwater_temp_c=290.0, ttd_c=3.0,
        ),
        "247 kg/cm² (242.2 bar), 565/593 °C, 8 heaters (4 LP + deaerator + 3 HP)",
    ),
}
