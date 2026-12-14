"""Print the numbers quoted in README.md and REPORT.md.

Run from the project folder:

    python scripts/validation_report.py

Everything printed here is calculated by the model at the moment you run it,
so the documents can always be checked against the code.
"""

import dataclasses
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import CoolProp  # noqa: E402

import numpy as np  # noqa: E402

from rankine import OPEN_HEATERS, CycleInputs, solve_cycle, steam, sweeps  # noqa: E402
from rankine.plant import estimate_plant  # noqa: E402
from rankine.presets import PRESETS  # noqa: E402
from tests.textbook_data import EXAMPLES, compare  # noqa: E402


def textbook_tables() -> None:
    print("## Textbook examples (Cengel & Boles, chapter 10)\n")
    worst_confirmed = worst_unconfirmed = 0.0
    for example in EXAMPLES:
        status = "published answer CONFIRMED" if example["confirmed"] else \
            "reference values NOT YET CONFIRMED against the book"
        print(f"### {example['name']} - {status}\n")
        print(f"Given: {example['given']}\n")
        print("| Quantity | Book | Model | Deviation |")
        print("|---|---:|---:|---:|")
        result = solve_cycle(example["inputs"])
        for quantity, published, computed, deviation in compare(example, result):
            print(f"| {quantity} | {published:g} | {computed:.4f} | {deviation:+.3f} % |")
            if example["confirmed"]:
                worst_confirmed = max(worst_confirmed, abs(deviation))
            else:
                worst_unconfirmed = max(worst_unconfirmed, abs(deviation))
        print()
    print(f"Largest deviation, confirmed example(s): {worst_confirmed:.3f} %")
    print(f"Largest deviation, examples still to be confirmed: {worst_unconfirmed:.3f} %\n")


def preset_table() -> None:
    print("## Presets (typical values, closed-heater model unless stated)\n")
    print("| Preset | Cycle efficiency | Cycle heat rate (kcal/kWh) | Steam rate (kg/kWh) | "
          "Exhaust dryness | All-open-heaters efficiency | Est. main steam (t/h) | "
          "Est. gross unit heat rate (kcal/kWh) |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|")
    for name, (rating, inputs, _) in PRESETS.items():
        result = solve_cycle(inputs)
        open_model = solve_cycle(dataclasses.replace(inputs, heater_model=OPEN_HEATERS))
        plant = estimate_plant(result, rating, 0.87, 0.985, 0.06)
        print(f"| {name} | {100 * result.efficiency:.2f} % | {result.heat_rate_kcal_per_kwh:.0f} | "
              f"{result.steam_rate_kg_per_kwh:.3f} | {result.exhaust_dryness:.3f} | "
              f"{100 * open_model.efficiency:.2f} % | {plant.main_steam_flow_t_per_h:.0f} | "
              f"{plant.gross_heat_rate_kcal_per_kwh:.0f} |")
    print("\n(Plant estimates use boiler efficiency 87 %, generator efficiency 98.5 %.)\n")


def resume_numbers() -> None:
    print("## Numbers for the resume line (500 MW typical preset)\n")
    _, preset, _ = PRESETS["500 MW subcritical (typical)"]
    simple = dataclasses.replace(preset, reheat=False, reheat_pressure_bar=None,
                                 reheat_temp_c=None, n_heaters=0)
    reheat_only = dataclasses.replace(preset, n_heaters=0)
    regeneration_only = dataclasses.replace(preset, reheat=False, reheat_pressure_bar=None,
                                            reheat_temp_c=None)
    open_model = dataclasses.replace(preset, heater_model=OPEN_HEATERS)
    print(f"Steam conditions: {preset.boiler_pressure_bar} bar (170 kg/cm2), "
          f"{preset.main_steam_temp_c:.0f} degC, condenser {preset.condenser_pressure_bar} bar, "
          f"turbine {preset.turbine_efficiency:.2f}, pump {preset.pump_efficiency:.2f}\n")
    print("| Cycle | Efficiency | Heat rate (kcal/kWh) | Exhaust dryness |")
    print("|---|---:|---:|---:|")
    for label, inputs in (
        ("No reheat, no heaters", simple),
        ("Reheat only", reheat_only),
        ("6 heaters only (deaerator + closed)", regeneration_only),
        ("Reheat + 6 heaters (deaerator + closed) = preset", preset),
        ("Reheat + 6 heaters (all open)", open_model),
    ):
        result = solve_cycle(inputs)
        print(f"| {label} | {100 * result.efficiency:.2f} % | "
              f"{result.heat_rate_kcal_per_kwh:.0f} | {result.exhaust_dryness:.3f} |")
    print()


def backend_comparison() -> None:
    print("## IAPWS-95 against IAPWS-IF97\n")
    print("| Preset | Efficiency, IAPWS-95 | Efficiency, IF97 | Difference (percentage points) |")
    print("|---|---:|---:|---:|")
    for name, (_, inputs, _) in PRESETS.items():
        steam.set_backend(steam.BACKEND_IAPWS95)
        reference = solve_cycle(inputs).efficiency
        steam.set_backend(steam.BACKEND_IF97)
        if97 = solve_cycle(inputs).efficiency
        steam.set_backend(steam.BACKEND_IAPWS95)
        print(f"| {name} | {100 * reference:.4f} % | {100 * if97:.4f} % | "
              f"{100 * (if97 - reference):+.4f} |")

    print("\nPump work per kg pumped, real enthalpy rise against v*dp "
          "(170 kg/cm2 cycle, 6 open heaters, pump efficiency 0.80):\n")
    inputs = CycleInputs(166.7, 537.0, 0.10, turbine_efficiency=0.88, pump_efficiency=0.80,
                         n_heaters=6)
    rows = {}
    for backend in (steam.BACKEND_IAPWS95, steam.BACKEND_IF97):
        steam.set_backend(backend)
        rows[backend] = solve_cycle(inputs).pumps
    steam.set_backend(steam.BACKEND_IAPWS95)
    print("| Pump | v*dp (kJ/kg) | Real, IAPWS-95 | Deviation | Real, IF97 backend | Deviation |")
    print("|---|---:|---:|---:|---:|---:|")
    for reference, if97 in zip(rows[steam.BACKEND_IAPWS95], rows[steam.BACKEND_IF97]):
        print(f"| {reference.name} | {reference.work_v_dp:.4f} | {reference.work:.4f} | "
              f"{100 * (reference.work_v_dp / reference.work - 1):+.2f} % | {if97.work:.4f} | "
              f"{100 * (if97.work_v_dp / if97.work - 1):+.2f} % |")
    print()


def best_reheat_pressure(inputs: CycleInputs, pressures) -> sweeps.SweepPoint:
    """The point of highest efficiency when only the reheat pressure is varied."""
    points = sweeps.sweep(inputs, "reheat_pressure_bar", pressures)
    return max(points, key=lambda point: point.efficiency)


def model_behaviour() -> None:
    print("## Model behaviour quoted in the documents\n")

    # Ideal reheat cycle without feedwater heating, at the 500 MW steam conditions.
    ideal = CycleInputs(166.7, 537.0, 0.10, reheat=True, reheat_pressure_bar=39.7,
                        reheat_temp_c=537.0)
    best = best_reheat_pressure(ideal, np.linspace(30.0, 55.0, 251))
    print(f"Ideal reheat cycle, no heaters: best reheat pressure {best.value:.1f} bar = "
          f"{best.value / ideal.boiler_pressure_bar:.3f} x boiler pressure\n")

    print("| Preset | Reheat pressure used | Efficiency | Model's best reheat pressure | "
          "Efficiency there |")
    print("|---|---:|---:|---:|---:|")
    for name in ("500 MW subcritical (typical)", "660 MW supercritical (typical)"):
        _, preset, _ = PRESETS[name]
        best = best_reheat_pressure(preset, sweeps.reheat_pressure_values(preset))
        print(f"| {name} | {preset.reheat_pressure_bar:.1f} bar | "
              f"{100 * solve_cycle(preset).efficiency:.2f} % | {best.value:.0f} bar | "
              f"{100 * best.efficiency:.2f} % |")

    _, preset, _ = PRESETS["500 MW subcritical (typical)"]
    print("\nEffect of the terminal temperature difference (500 MW preset):\n")
    print("| TTD (degC) | Efficiency |")
    print("|---:|---:|")
    for ttd in (0.0, 3.0, 6.0):
        result = solve_cycle(dataclasses.replace(preset, ttd_c=ttd))
        print(f"| {ttd:.0f} | {100 * result.efficiency:.3f} % |")

    print("\nGain from each added heater, in percentage points (170 kg/cm2, 537/537 degC, "
          "turbine 0.88, pump 0.80, open heaters, automatic feedwater temperature):\n")
    print("| Heaters | Without reheat | With reheat at 39.7 bar |")
    print("|---:|---:|---:|")
    plain = CycleInputs(166.7, 537.0, 0.10, turbine_efficiency=0.88, pump_efficiency=0.80)
    with_reheat = dataclasses.replace(plain, reheat=True, reheat_pressure_bar=39.7,
                                      reheat_temp_c=537.0)
    previous = None
    for n_heaters in range(9):
        now = [100 * solve_cycle(dataclasses.replace(inputs, n_heaters=n_heaters)).efficiency
               for inputs in (plain, with_reheat)]
        if previous is not None:
            print(f"| {n_heaters} | {now[0] - previous[0]:+.2f} | {now[1] - previous[1]:+.2f} |")
        previous = now
    print()


if __name__ == "__main__":
    print(f"CoolProp {CoolProp.__version__}, default formulation: "
          f"{steam.BACKEND_DESCRIPTION[steam.get_backend()]}\n")
    textbook_tables()
    preset_table()
    resume_numbers()
    model_behaviour()
    backend_comparison()
