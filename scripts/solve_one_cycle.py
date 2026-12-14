"""Solve one cycle and print it in the terminal - no browser needed.

Edit the inputs below, then run from the project folder:

    python scripts/solve_one_cycle.py

This is the quickest way to check the model against a worked example in your
own textbook: type in the example's data, run, and compare state by state.
Textbook problems usually state the extraction pressures; give them with
extraction_pressures_bar (lowest first) and set n_heaters to match.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rankine import OPEN_HEATERS, CycleInputs, InputError, solve_cycle  # noqa: E402

inputs = CycleInputs(
    boiler_pressure_bar=150.0,          # 15 MPa
    main_steam_temp_c=600.0,
    condenser_pressure_bar=0.10,        # 10 kPa
    reheat=False,
    reheat_pressure_bar=None,
    reheat_temp_c=None,
    turbine_efficiency=1.0,             # 1.0 = ideal
    pump_efficiency=1.0,
    n_heaters=1,
    heater_model=OPEN_HEATERS,
    extraction_pressures_bar=(12.0,),   # 1.2 MPa; use None for the automatic rule
)

try:
    result = solve_cycle(inputs)
except InputError as error:
    sys.exit(f"These inputs do not describe a possible cycle: {error}")

print(f"{'No.':>3}  {'Location':<45} {'p bar':>9} {'T degC':>8} {'h kJ/kg':>9} "
      f"{'s kJ/kgK':>9} {'x':>7} {'flow':>7}")
for point in result.state_points:
    st = point.state
    x = "" if st.x is None else f"{st.x:.4f}"
    print(f"{point.number:>3}  {point.description:<45} {st.p:>9.3f} {st.T:>8.2f} {st.h:>9.2f} "
          f"{st.s:>9.4f} {x:>7} {point.mass:>7.4f}")

print()
for number, fraction in sorted(result.extraction_fractions.items()):
    print(f"Extraction to heater {number}: {fraction:.4f} kg per kg of main steam")
print(f"Heat added      {result.heat_in:10.2f} kJ/kg")
print(f"Heat rejected   {result.heat_out:10.2f} kJ/kg")
print(f"Turbine work    {result.work_turbine:10.2f} kJ/kg")
print(f"Pump work       {result.work_pump:10.2f} kJ/kg   (v*dp estimate {result.work_pump_v_dp:.2f})")
print(f"Net work        {result.work_net:10.2f} kJ/kg")
print(f"Efficiency      {100 * result.efficiency:10.2f} %   (Carnot {100 * result.carnot_efficiency:.2f} %)")
print(f"Heat rate       {result.heat_rate_kj_per_kwh:10.0f} kJ/kWh = {result.heat_rate_kcal_per_kwh:.0f} kcal/kWh")
print(f"Steam rate      {result.steam_rate_kg_per_kwh:10.3f} kg/kWh")
print(f"First-law check {result.energy_balance_error:10.1e} kJ/kg")
