"""Presets, sensitivity sweeps, plant estimate and figures."""

import numpy as np
import pytest

from rankine import CLOSED_HEATERS, OPEN_HEATERS, CycleInputs, plots, solve_cycle, steam, sweeps
from rankine.plant import estimate_plant
from rankine.presets import PRESETS
from tests.cases import IDEAL, REAL, REHEAT_SUB, REHEAT_SUPER, SUBCRITICAL, SUPERCRITICAL


@pytest.mark.parametrize("name", PRESETS)
@pytest.mark.parametrize("model", [OPEN_HEATERS, CLOSED_HEATERS])
def test_every_preset_solves_with_both_heater_models(name, model):
    import dataclasses
    rating, inputs, description = PRESETS[name]
    result = solve_cycle(dataclasses.replace(inputs, heater_model=model))
    assert abs(result.energy_balance_error) < 1e-8
    # Cycle efficiencies of large reheat-regenerative units lie in the 40s of percent.
    assert 0.40 < result.efficiency < 0.52
    assert result.exhaust_dryness > 0.88
    assert "typical" in name


def test_supercritical_presets_are_supercritical():
    for name, (_, inputs, _) in PRESETS.items():
        is_supercritical = inputs.boiler_pressure_bar > steam.CRITICAL_PRESSURE_BAR
        assert is_supercritical == ("supercritical" in name)


def test_supercritical_preset_beats_subcritical_preset():
    efficiency = {name: solve_cycle(inputs).efficiency for name, (_, inputs, _) in PRESETS.items()}
    assert efficiency["660 MW supercritical (typical)"] > efficiency["500 MW subcritical (typical)"]
    assert efficiency["500 MW subcritical (typical)"] > efficiency["210 MW subcritical (typical)"]


# --- sweeps -----------------------------------------------------------------

def preset(name="500 MW subcritical (typical)"):
    return PRESETS[name][1]


def test_sweep_leaves_out_impossible_points():
    # The preset reheats at 39.7 bar, so boiler pressures at or below that are impossible.
    points = sweeps.sweep(preset(), "boiler_pressure_bar", [20.0, 30.0, 100.0, 200.0])
    assert [p.value for p in points] == [100.0, 200.0]


def test_efficiency_rises_with_steam_temperature_and_falls_with_condenser_pressure():
    by_temperature = sweeps.sweep(preset(), "main_steam_temp_c", sweeps.main_steam_temp_values())
    assert len(by_temperature) > 10
    assert all(b.efficiency > a.efficiency for a, b in zip(by_temperature, by_temperature[1:]))
    by_vacuum = sweeps.sweep(preset(), "condenser_pressure_bar", sweeps.condenser_pressure_values())
    assert len(by_vacuum) > 10
    assert all(b.efficiency < a.efficiency for a, b in zip(by_vacuum, by_vacuum[1:]))


def test_heater_count_sweep_covers_zero_to_eight():
    points = sweeps.sweep(preset(), "n_heaters", sweeps.heater_count_values())
    assert [p.value for p in points] == list(range(9))
    assert all(b.efficiency > a.efficiency for a, b in zip(points, points[1:]))


def test_reheat_pressure_has_an_interior_optimum():
    """The efficiency must peak somewhere inside the range, not at either end."""
    for inputs in (preset(), preset("660 MW supercritical (typical)")):
        points = sweeps.sweep(inputs, "reheat_pressure_bar", sweeps.reheat_pressure_values(inputs))
        best = max(range(len(points)), key=lambda i: points[i].efficiency)
        assert 0 < best < len(points) - 1


def test_ideal_reheat_optimum_is_near_a_quarter_of_boiler_pressure():
    """Textbook rule of thumb for the ideal reheat cycle without regeneration:
    the best reheat pressure is roughly one quarter of the boiler pressure."""
    inputs = CycleInputs(**SUBCRITICAL, **REHEAT_SUB, **IDEAL)
    points = sweeps.sweep(inputs, "reheat_pressure_bar", np.linspace(5.0, 110.0, 106))
    best = max(points, key=lambda p: p.efficiency)
    assert 0.20 < best.value / inputs.boiler_pressure_bar < 0.30


# --- plant estimate -----------------------------------------------------------

def test_plant_estimate_follows_its_definition():
    result = solve_cycle(preset())
    plant = estimate_plant(result, rating_mw=500.0, boiler_efficiency=0.87,
                           generator_efficiency=0.985, auxiliary_fraction=0.06)
    assert plant.gross_efficiency == pytest.approx(result.efficiency * 0.87 * 0.985)
    assert plant.net_efficiency == pytest.approx(plant.gross_efficiency * 0.94)
    assert plant.gross_heat_rate_kcal_per_kwh == pytest.approx(
        result.heat_rate_kcal_per_kwh / (0.87 * 0.985))
    assert plant.net_heat_rate_kcal_per_kwh > plant.gross_heat_rate_kcal_per_kwh
    # 500 MW = flow x net work x generator efficiency
    flow_kg_per_s = plant.main_steam_flow_t_per_h * 1000 / 3600
    assert flow_kg_per_s * result.work_net * 0.985 / 1000 == pytest.approx(500.0)
    # A 500 MW unit takes roughly 1500 t/h of main steam.
    assert 1300 < plant.main_steam_flow_t_per_h < 1700


def test_perfect_boiler_and_generator_give_back_the_cycle_heat_rate():
    result = solve_cycle(preset())
    plant = estimate_plant(result, 500.0, 1.0, 1.0, 0.0)
    assert plant.net_heat_rate_kcal_per_kwh == pytest.approx(result.heat_rate_kcal_per_kwh)
    assert plant.net_efficiency == pytest.approx(result.efficiency)


# --- figures ----------------------------------------------------------------

def test_dome_is_a_closed_curve_peaking_at_the_critical_point():
    s, T = plots.saturation_dome(20.0)
    assert T.max() == pytest.approx(steam.CRITICAL_TEMPERATURE_C)
    assert T[0] == pytest.approx(20.0) and T[-1] == pytest.approx(20.0)
    assert np.all(np.diff(s) > 0)          # liquid line then vapour line: entropy keeps rising


def test_subcritical_boiler_isobar_has_a_flat_boiling_step():
    result = solve_cycle(CycleInputs(**SUBCRITICAL, **REAL))
    boiler = next(p for p in result.paths if p.name == "Boiler")
    s, T = plots.isobar_between(boiler.start, boiler.end)
    T_sat = steam.saturation_temperature(166.7)
    on_the_step = [t for t in T if abs(t - T_sat) < 1e-6]
    assert len(on_the_step) > 5                       # many points at the boiling temperature
    assert s[0] == pytest.approx(boiler.start.s) and s[-1] == pytest.approx(boiler.end.s)
    assert all(b >= a - 1e-9 for a, b in zip(T, T[1:]))   # temperature never falls during heating


def test_supercritical_boiler_isobar_passes_above_the_dome():
    """At supercritical pressure there is no boiling step: wherever the heating line is over
    the dome's entropy range, it is hotter than the dome."""
    result = solve_cycle(CycleInputs(**SUPERCRITICAL, **REHEAT_SUPER, **REAL))
    boiler = next(p for p in result.paths if p.name == "Boiler")
    s, T = plots.isobar_between(boiler.start, boiler.end)
    assert all(b > a for a, b in zip(T, T[1:]))            # strictly rising: no flat step
    dome_s, dome_T = plots.saturation_dome(20.0)
    for s_i, T_i in zip(s, T):
        if dome_s[0] < s_i < dome_s[-1]:
            assert T_i > np.interp(s_i, dome_s, dome_T)


@pytest.mark.parametrize("name", PRESETS)
@pytest.mark.parametrize("model", [OPEN_HEATERS, CLOSED_HEATERS])
def test_ts_diagram_shows_every_state_point(name, model):
    import dataclasses
    result = solve_cycle(dataclasses.replace(PRESETS[name][1], heater_model=model))
    figure = plots.ts_diagram(result)
    markers = next(trace for trace in figure.data if trace.name == "State points")
    assert len(markers.x) == len(result.state_points)
    assert list(markers.text) == [str(p.number) for p in result.state_points]
    assert "p = " in markers.hovertext[0] and "h = " in markers.hovertext[0]
    names = {trace.name for trace in figure.data}
    assert "Saturation dome" in names
    # Every line drawn starts and ends at a real state of the cycle.
    assert len(figure.data) == len(result.paths) + 2


def test_sensitivity_chart_marks_the_optimum():
    inputs = preset()
    points = sweeps.sweep(inputs, "reheat_pressure_bar", sweeps.reheat_pressure_values(inputs))
    figure = plots.sensitivity_chart(points, "Reheat pressure (bar)", inputs.reheat_pressure_bar,
                                     mark_maximum=True)
    optimum = next(trace for trace in figure.data if trace.name == "Optimum")
    assert optimum.y[0] == pytest.approx(100 * max(p.efficiency for p in points))
