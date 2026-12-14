"""Rankine cycle analyser - Streamlit user interface.

Run with:   streamlit run app.py

This file only collects inputs, calls the physics in the `rankine` package and
displays the results.  There is no thermodynamics in this file.
"""

import dataclasses

import CoolProp
import pandas as pd
import streamlit as st

from rankine import CLOSED_HEATERS, OPEN_HEATERS, CycleInputs, InputError, solve_cycle, steam
from rankine import plots, sweeps
from rankine.plant import estimate_plant
from rankine.presets import PRESETS

CUSTOM = "Custom"
DEFAULT_PRESET = "500 MW subcritical (typical)"
DRYNESS_WARNING_LIMIT = 0.88

MODEL_LABELS = {
    OPEN_HEATERS: "All open heaters (textbook model)",
    CLOSED_HEATERS: "Deaerator + closed heaters (drains cascaded backward)",
}
BACKEND_LABELS = {
    steam.BACKEND_IAPWS95: "IAPWS-95 (default)",
    steam.BACKEND_IF97: "IAPWS-IF97 (cross-check)",
}

st.set_page_config(page_title="Rankine cycle analyser", layout="wide")


# ---------------------------------------------------------------------------
# Presets and input widgets
# ---------------------------------------------------------------------------

def widget_values(inputs: CycleInputs, rating_mw: float) -> dict:
    """Translate a set of cycle inputs into values for the sidebar widgets."""
    return {
        "boiler_pressure": inputs.boiler_pressure_bar,
        "main_temp": inputs.main_steam_temp_c,
        "condenser_pressure": inputs.condenser_pressure_bar,
        "reheat_on": inputs.reheat,
        "reheat_pressure": inputs.reheat_pressure_bar,
        "reheat_temp": inputs.reheat_temp_c,
        "turbine_eff": int(round(100 * inputs.turbine_efficiency)),
        "pump_eff": int(round(100 * inputs.pump_efficiency)),
        "n_heaters": inputs.n_heaters,
        "heater_model": inputs.heater_model,
        "set_feedwater_temp": inputs.final_feedwater_temp_c is not None,
        "feedwater_temp": inputs.final_feedwater_temp_c or 250.0,
        "ttd": inputs.ttd_c,
        # Not a widget key: remembered so the plant-estimate tab can start from it.
        "preset_rating_mw": rating_mw,
    }


def load_preset() -> None:
    """Called when the preset menu changes: copy the preset into the widgets."""
    name = st.session_state.preset
    if name != CUSTOM:
        rating_mw, inputs, _ = PRESETS[name]
        st.session_state.update(widget_values(inputs, rating_mw))


def mark_custom() -> None:
    """Called when any input is edited by hand: the values are no longer a preset."""
    st.session_state.preset = CUSTOM


def sidebar_inputs() -> CycleInputs:
    """Draw the sidebar and return the inputs it describes."""
    if "boiler_pressure" not in st.session_state:       # first run of the session
        st.session_state.preset = DEFAULT_PRESET
        load_preset()
        st.session_state.backend = steam.BACKEND_IAPWS95

    side = st.sidebar
    side.header("Inputs")
    side.selectbox("Preset (typical Indian units)", [CUSTOM] + list(PRESETS), key="preset",
                   on_change=load_preset,
                   help="Typical values for the class of unit, not data for any specific plant.")
    if st.session_state.preset != CUSTOM:
        side.caption(PRESETS[st.session_state.preset][2])

    side.subheader("Boiler and condenser")
    side.number_input("Boiler pressure (bar)", 5.0, 350.0, step=1.0, format="%.1f",
                      key="boiler_pressure", on_change=mark_custom,
                      help="Critical pressure of water is 220.64 bar. 1 kg/cm² = 0.981 bar.")
    side.number_input("Main-steam temperature (°C)", 150.0, 700.0, step=1.0, format="%.1f",
                      key="main_temp", on_change=mark_custom)
    side.number_input("Condenser pressure (bar)", 0.02, 2.0, step=0.01, format="%.3f",
                      key="condenser_pressure", on_change=mark_custom)

    side.subheader("Reheat")
    side.checkbox("Reheat", key="reheat_on", on_change=mark_custom)
    reheat_off = not st.session_state.reheat_on
    side.number_input("Reheat pressure (bar)", 0.5, 300.0, step=1.0, format="%.1f",
                      key="reheat_pressure", on_change=mark_custom, disabled=reheat_off)
    side.number_input("Reheat temperature (°C)", 150.0, 700.0, step=1.0, format="%.1f",
                      key="reheat_temp", on_change=mark_custom, disabled=reheat_off)

    side.subheader("Turbine and pumps")
    side.slider("Turbine isentropic efficiency (%)", 50, 100, key="turbine_eff",
                on_change=mark_custom,
                help="Applied to each turbine segment between extraction points.")
    side.slider("Pump isentropic efficiency (%)", 50, 100, key="pump_eff", on_change=mark_custom)

    side.subheader("Feedwater heating")
    side.slider("Number of feedwater heaters", 0, 8, key="n_heaters", on_change=mark_custom)
    side.radio("Heater model", list(MODEL_LABELS), format_func=MODEL_LABELS.get,
               key="heater_model", on_change=mark_custom)
    side.checkbox("Set final feedwater temperature", key="set_feedwater_temp",
                  on_change=mark_custom,
                  help="If not ticked, the equal-temperature-rise textbook rule chooses it.")
    side.number_input("Final feedwater temperature (°C)", 50.0, 365.0, step=1.0, format="%.1f",
                      key="feedwater_temp", on_change=mark_custom,
                      disabled=not st.session_state.set_feedwater_temp)
    side.number_input("Terminal temperature difference, TTD (°C)", 0.0, 10.0, step=0.5,
                      format="%.1f", key="ttd", on_change=mark_custom,
                      disabled=st.session_state.heater_model != CLOSED_HEATERS,
                      help="Closed heaters only: steam saturation temperature minus "
                           "feedwater outlet temperature.")

    side.subheader("Steam properties")
    side.selectbox("Formulation", list(BACKEND_LABELS), format_func=BACKEND_LABELS.get,
                   key="backend")

    state = st.session_state
    return CycleInputs(
        boiler_pressure_bar=state.boiler_pressure,
        main_steam_temp_c=state.main_temp,
        condenser_pressure_bar=state.condenser_pressure,
        reheat=state.reheat_on,
        reheat_pressure_bar=state.reheat_pressure if state.reheat_on else None,
        reheat_temp_c=state.reheat_temp if state.reheat_on else None,
        turbine_efficiency=state.turbine_eff / 100.0,
        pump_efficiency=state.pump_eff / 100.0,
        n_heaters=state.n_heaters,
        heater_model=state.heater_model,
        final_feedwater_temp_c=state.feedwater_temp if state.set_feedwater_temp else None,
        ttd_c=state.ttd,
    )


# ---------------------------------------------------------------------------
# Cached calculations (re-used until an input changes)
# ---------------------------------------------------------------------------

@st.cache_data(show_spinner=False)
def cached_ts_diagram(inputs_as_dict: dict, backend: str):
    steam.set_backend(backend)
    return plots.ts_diagram(solve_cycle(CycleInputs(**inputs_as_dict)))


@st.cache_data(show_spinner=False)
def cached_sweep(inputs_as_dict: dict, backend: str, field_name: str, values: tuple):
    steam.set_backend(backend)
    return sweeps.sweep(CycleInputs(**inputs_as_dict), field_name, values)


# ---------------------------------------------------------------------------
# Sections of the page
# ---------------------------------------------------------------------------

def show_headline_numbers(result) -> None:
    exhaust = result.exhaust
    dryness_text = "superheated" if result.exhaust_dryness is None else f"{result.exhaust_dryness:.3f}"

    row = st.columns(4)
    row[0].metric("Cycle thermal efficiency", f"{100 * result.efficiency:.2f} %",
                  help="Net work / heat added to the steam. Not plant efficiency.")
    row[1].metric("Cycle heat rate", f"{result.heat_rate_kcal_per_kwh:,.0f} kcal/kWh",
                  help=f"= {result.heat_rate_kj_per_kwh:,.0f} kJ/kWh (1 kcal = 4.1868 kJ)")
    row[2].metric("Steam rate", f"{result.steam_rate_kg_per_kwh:.3f} kg/kWh",
                  help="Main steam needed per kWh of net cycle work.")
    row[3].metric("Turbine-exit dryness fraction", dryness_text,
                  help=f"Exhaust at {exhaust.p:g} bar, {exhaust.T:.1f} °C.")

    row = st.columns(4)
    row[0].metric("Carnot efficiency (same limits)", f"{100 * result.carnot_efficiency:.2f} %",
                  help=f"Between {result.max_temp_c:.0f} °C and {result.min_temp_c:.1f} °C.")
    row[1].metric("Mean temperature of heat addition", f"{result.mean_temp_heat_addition_c:.1f} °C",
                  help="Heat added / entropy gained in the boiler and reheater.")
    row[2].metric("Back-work ratio", f"{100 * result.back_work_ratio:.2f} %",
                  help="Pump work / turbine work.")
    row[3].metric("Net work", f"{result.work_net:,.1f} kJ/kg",
                  help="Per kg of main steam.")

    if result.exhaust_dryness is not None and result.exhaust_dryness < DRYNESS_WARNING_LIMIT:
        st.warning(
            f"Turbine-exit dryness fraction is {result.exhaust_dryness:.3f}, below about "
            f"{DRYNESS_WARNING_LIMIT}. That is {100 * (1 - result.exhaust_dryness):.0f} % moisture: "
            "water droplets at this level erode the last-stage blades and lower turbine "
            "efficiency. Reheat, a higher steam temperature or a lower boiler pressure would "
            "dry the exhaust."
        )


def show_energy_balance(result) -> None:
    table = pd.DataFrame({
        "Quantity": ["Heat added in boiler", "Heat added in reheater", "Total heat added",
                     "Heat rejected in condenser", "Turbine work", "Pump work",
                     "Net work"],
        "kJ per kg of main steam": [result.heat_boiler, result.heat_reheat, result.heat_in,
                                    result.heat_out, result.work_turbine, result.work_pump,
                                    result.work_net],
    })
    st.dataframe(table, hide_index=True, width="stretch",
                 column_config={"kJ per kg of main steam": st.column_config.NumberColumn(format="%.2f")})
    st.caption(
        f"First-law check: heat added − heat rejected − net work = "
        f"{result.energy_balance_error:.1e} kJ/kg (should be zero apart from rounding)."
    )


def show_state_table(result) -> None:
    table = pd.DataFrame([{
        "No.": point.number,
        "Location": point.description,
        "p (bar)": point.state.p,
        "T (°C)": point.state.T,
        "h (kJ/kg)": point.state.h,
        "s (kJ/kg·K)": point.state.s,
        "x": "" if point.state.x is None else f"{point.state.x:.4f}",
        "Phase": point.state.phase,
        "Flow (kg/kg)": point.mass,
    } for point in result.state_points])
    st.dataframe(table, hide_index=True, width="stretch", height=38 * (len(table) + 1),
                 column_config={
                     "p (bar)": st.column_config.NumberColumn(format="%.3f"),
                     "T (°C)": st.column_config.NumberColumn(format="%.2f"),
                     "h (kJ/kg)": st.column_config.NumberColumn(format="%.2f"),
                     "s (kJ/kg·K)": st.column_config.NumberColumn(format="%.4f"),
                     "x": st.column_config.TextColumn(
                         help="Dryness fraction; empty outside the wet region."),
                     "Flow (kg/kg)": st.column_config.NumberColumn(
                         format="%.4f", help="Flow arriving at this point, per kg of main steam."),
                 })


def show_heaters_and_pumps(result) -> None:
    if result.heaters:
        st.markdown(f"**Feedwater heaters** — final feedwater temperature "
                    f"{result.final_feedwater_temp_c:.1f} °C")
        table = pd.DataFrame([{
            "Heater": heater.number,
            "Type": heater.kind,
            "Extraction pressure (bar)": heater.pressure_bar,
            "Steam saturation T (°C)": steam.saturation_temperature(heater.pressure_bar),
            "Feedwater in (°C)": heater.feedwater_in.T,
            "Feedwater out (°C)": heater.feedwater_out.T,
            "Extraction fraction (kg/kg)": heater.extraction_fraction,
        } for heater in result.heaters])
        st.dataframe(table, hide_index=True, width="stretch", column_config={
            "Extraction pressure (bar)": st.column_config.NumberColumn(format="%.3f"),
            "Steam saturation T (°C)": st.column_config.NumberColumn(format="%.1f"),
            "Feedwater in (°C)": st.column_config.NumberColumn(format="%.1f"),
            "Feedwater out (°C)": st.column_config.NumberColumn(format="%.1f"),
            "Extraction fraction (kg/kg)": st.column_config.NumberColumn(
                format="%.4f", help="kg of steam extracted per kg of main steam."),
        })
        total = sum(result.extraction_fractions.values())
        st.caption(f"Total extracted: {total:.4f} kg per kg of main steam; "
                   f"{1 - total:.4f} kg reaches the condenser as exhaust steam.")
    else:
        st.info("No feedwater heaters in this cycle.")

    st.markdown("**Pumps** — real enthalpy rise compared with the v·Δp estimate")
    table = pd.DataFrame([{
        "Pump": pump.name,
        "Flow (kg/kg)": pump.mass,
        "From (bar)": pump.inlet.p,
        "To (bar)": pump.outlet.p,
        "Work, real Δh (kJ/kg)": pump.work,
        "Work, v·Δp/η (kJ/kg)": pump.work_v_dp,
        "Difference (%)": 100 * (pump.work_v_dp / pump.work - 1),
    } for pump in result.pumps])
    st.dataframe(table, hide_index=True, width="stretch", column_config={
        "Flow (kg/kg)": st.column_config.NumberColumn(format="%.4f"),
        "From (bar)": st.column_config.NumberColumn(format="%.3f"),
        "To (bar)": st.column_config.NumberColumn(format="%.3f"),
        "Work, real Δh (kJ/kg)": st.column_config.NumberColumn(format="%.3f"),
        "Work, v·Δp/η (kJ/kg)": st.column_config.NumberColumn(format="%.3f"),
        "Difference (%)": st.column_config.NumberColumn(format="%+.2f"),
    })
    st.caption(
        "Work is per kg of water through each pump. v·Δp uses the inlet specific volume and "
        "treats water as incompressible, so it is slightly high for hot, high-pressure water. "
        f"Total pump work per kg of main steam: {result.work_pump:.3f} kJ (real), "
        f"{result.work_pump_v_dp:.3f} kJ (v·Δp)."
    )


def show_sensitivity(inputs: CycleInputs, backend: str) -> None:
    st.caption("Each chart changes one input and keeps every other input at its current value. "
               "Combinations that are not physically possible are left out. The y-axes do not "
               "start at zero.")
    as_dict = dataclasses.asdict(inputs)

    def chart(field_name, values, x_title, current, **options):
        points = cached_sweep(as_dict, backend, field_name, tuple(float(v) for v in values))
        if len(points) < 2:
            st.info(f"Not enough valid points to plot against {x_title.lower()}.")
            return
        st.plotly_chart(plots.sensitivity_chart(points, x_title, current, **options),
                        width="stretch")

    left, right = st.columns(2)
    with left:
        st.markdown("**Boiler pressure**")
        chart("boiler_pressure_bar", sweeps.boiler_pressure_values(), "Boiler pressure (bar)",
              inputs.boiler_pressure_bar)
    with right:
        st.markdown("**Main-steam temperature**")
        chart("main_steam_temp_c", sweeps.main_steam_temp_values(), "Main-steam temperature (°C)",
              inputs.main_steam_temp_c)

    left, right = st.columns(2)
    with left:
        st.markdown("**Reheat pressure**")
        if inputs.reheat:
            chart("reheat_pressure_bar", sweeps.reheat_pressure_values(inputs),
                  "Reheat pressure (bar)", inputs.reheat_pressure_bar, mark_maximum=True)
            st.caption(
                "The optimum is a thermodynamic one for this model only, and the curve is "
                "nearly flat around it. Without feedwater heating it falls near one quarter "
                "of the boiler pressure (the textbook rule); feedwater heating moves it "
                "higher. The model leaves out things that matter when a real reheat "
                "pressure is chosen, such as the cost of the reheater and the loss of "
                "low-pressure turbine efficiency as the exhaust gets wetter."
            )
            if inputs.n_heaters > 0:
                st.caption("Small kinks appear where the reheat pressure crosses a heater's "
                           "extraction pressure: that heater switches between steam taken "
                           "before the reheater and hotter steam taken after it.")
        else:
            st.info("Switch reheat on to see the effect of reheat pressure.")
    with right:
        st.markdown("**Condenser pressure**")
        chart("condenser_pressure_bar", sweeps.condenser_pressure_values(),
              "Condenser pressure (bar)", inputs.condenser_pressure_bar)

    st.markdown("**Number of feedwater heaters**")
    chart("n_heaters", sweeps.heater_count_values(), "Number of feedwater heaters",
          inputs.n_heaters, whole_numbers=True)
    if inputs.final_feedwater_temp_c is None:
        st.caption("The final feedwater temperature follows the automatic rule, so it rises "
                   "as heaters are added.")
    else:
        st.caption(f"The final feedwater temperature is held at "
                   f"{inputs.final_feedwater_temp_c:.0f} °C for every heater count.")


def show_plant_estimate(result) -> None:
    st.markdown(
        "The numbers above are for the **steam cycle only**. A power station also loses energy "
        "in the boiler (flue gas, unburnt fuel), in the generator, and uses part of its own "
        "output for auxiliaries (fans, mills, pumps). This tab applies those three losses as "
        "simple factors. It is a rough estimate, not a plant heat balance."
    )
    columns = st.columns(4)
    rating = columns[0].number_input("Unit rating, gross (MW)", 1.0, 2000.0,
                                     st.session_state.preset_rating_mw, step=10.0)
    boiler = columns[1].number_input("Boiler efficiency (%)", 50.0, 100.0, 87.0, step=0.5)
    generator = columns[2].number_input("Generator efficiency (%)", 90.0, 100.0, 98.5, step=0.1)
    auxiliary = columns[3].number_input("Auxiliary power (% of gross)", 0.0, 15.0, 6.0, step=0.5)

    plant = estimate_plant(result, rating, boiler / 100, generator / 100, auxiliary / 100)
    columns = st.columns(4)
    columns[0].metric("Estimated gross unit heat rate",
                      f"{plant.gross_heat_rate_kcal_per_kwh:,.0f} kcal/kWh",
                      help="Fuel heat per kWh at the generator terminals.")
    columns[1].metric("Estimated net unit heat rate",
                      f"{plant.net_heat_rate_kcal_per_kwh:,.0f} kcal/kWh",
                      help="Fuel heat per kWh sent out, after auxiliary power.")
    columns[2].metric("Estimated net plant efficiency", f"{100 * plant.net_efficiency:.1f} %")
    columns[3].metric("Estimated main-steam flow", f"{plant.main_steam_flow_t_per_h:,.0f} t/h",
                      help="For the rated gross output.")
    st.caption(
        "Estimate = cycle efficiency × boiler efficiency × generator efficiency × "
        "(1 − auxiliary fraction). The cycle's net work (turbine minus pumps) is treated as "
        "shaft work reaching the generator. Boiler efficiency is whatever basis you enter "
        "(Indian practice quotes it on the higher heating value of the coal)."
    )


def show_model_notes(result) -> None:
    st.markdown(f"""
**What is calculated**

A steady-flow Rankine cycle per kg of main steam, with optional single reheat and 0–8
regenerative feedwater heaters. Steam properties: {steam.BACKEND_DESCRIPTION[result.backend]},
CoolProp {CoolProp.__version__}.

**Assumptions**

- No pressure drop in the boiler, reheater, condenser, heaters or pipes.
- No heat loss from the turbine, pumps, heaters or pipes.
- Condensate leaves the condenser as saturated liquid (no sub-cooling).
- The turbine isentropic efficiency is applied to each segment between extraction points;
  the same value is used for every segment, wet or dry.
- Heater pressures follow from an equal feedwater temperature rise per heater between the
  condenser temperature and the final feedwater temperature.
- *All open heaters:* each heater delivers saturated liquid at its own pressure, with a pump
  after every heater.
- *Deaerator + closed heaters:* closed heaters have a condensing zone only (no desuperheating
  or drain-cooling zone); drains leave as saturated liquid and are throttled to the next lower
  heater; HP drains end in the deaerator, LP drains in the condenser.
- Kinetic and potential energy changes are neglected.

**Not included**

Boiler efficiency, generator and mechanical losses, auxiliary power, gland-steam and leakage
flows, make-up water, turbine exhaust (leaving) loss, part-load behaviour. The efficiency
shown is therefore the **cycle** efficiency and is higher than the efficiency of a real unit
with the same steam conditions.
""")


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------

def main() -> None:
    st.title("Rankine cycle analyser")
    st.caption("Steam power cycle with reheat and regenerative feedwater heating")

    inputs = sidebar_inputs()
    backend = st.session_state.backend
    steam.set_backend(backend)

    try:
        result = solve_cycle(inputs)
    except InputError as error:
        st.error(f"These inputs do not describe a possible cycle. {error}")
        return
    except Exception as error:   # the property library could not evaluate a state
        st.error("The steam properties could not be calculated for these inputs. "
                 f"Please change them and try again. (Details: {error})")
        return

    st.info(
        "The efficiency shown is the **cycle** efficiency: net work of the steam cycle divided "
        "by the heat given to the steam. It leaves out boiler efficiency, generator losses and "
        "auxiliary power, so it is higher than plant efficiency. "
        f"Steam properties: {steam.BACKEND_DESCRIPTION[backend]}."
    )
    show_headline_numbers(result)

    tabs = st.tabs(["T-s diagram", "State points", "Heaters and pumps", "Energy balance",
                    "Sensitivity", "Plant-level estimate", "Model and assumptions"])
    with tabs[0]:
        st.plotly_chart(cached_ts_diagram(dataclasses.asdict(inputs), backend), width="stretch")
        st.caption(
            "Hover over a numbered point for its properties; the numbers match the State points "
            "tab. Constant-pressure heating and condensing lines follow the real isobars. Pump, "
            "turbine and valve lines join their end states with straight lines. With "
            "regeneration the flow differs from line to line, so areas on this diagram do not "
            "represent heat or work per kg of main steam."
        )
    with tabs[1]:
        show_state_table(result)
    with tabs[2]:
        show_heaters_and_pumps(result)
    with tabs[3]:
        show_energy_balance(result)
    with tabs[4]:
        show_sensitivity(inputs, backend)
    with tabs[5]:
        show_plant_estimate(result)
    with tabs[6]:
        show_model_notes(result)


main()
