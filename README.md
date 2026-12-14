# Rankine cycle analyser

A steam power cycle calculator with reheat and regenerative feedwater heating, as a Streamlit
app. It solves the cycle state by state, reports efficiency, heat rate (kJ/kWh and kcal/kWh),
steam rate and turbine-exit dryness, draws the T-s diagram and shows how efficiency responds
to the main design choices.

The efficiency it reports is the **cycle** efficiency (net cycle work / heat given to the
steam). It is not plant efficiency: boiler efficiency, generator losses and auxiliary power
are outside the cycle.

![T-s diagram, supercritical preset](docs/screenshots/ts-660mw-supercritical.png)

## Run it

Needs Python 3.10 or newer. The first run creates a virtual environment inside the project
folder and installs the dependencies there (nothing is installed globally); later runs start
straight away.

**Windows** (Command Prompt or PowerShell, in the project folder):

```bat
run.bat
```

**macOS / Linux:**

```bash
./run.sh
```

The app opens in the browser at http://localhost:8501. Stop it with Ctrl+C.

To run the tests (after the first run has created `.venv`):

```bat
.venv\Scripts\python -m pytest
```

```bash
.venv/bin/python -m pytest
```

Developed and tested on Linux with Python 3.13, CoolProp 8.1.0, Streamlit 1.68.0, Plotly 7.2.0,
NumPy 2.5.5 (exact versions in `requirements-lock.txt`). `run.sh` was tested from a clean copy;
`run.bat` could not be tested in the build environment.

## What it does

**Inputs:** boiler pressure, main-steam temperature, reheat on/off with reheat pressure and
temperature, condenser pressure, turbine and pump isentropic efficiency, number of feedwater
heaters (0–8), heater model, final feedwater temperature (or an automatic rule), terminal
temperature difference.

**Outputs:** cycle thermal efficiency; heat rate in kJ/kWh and kcal/kWh; steam rate; turbine-exit
dryness fraction with a warning below 0.88; back-work ratio; mean temperature of heat addition;
Carnot efficiency between the same temperature limits; extraction mass fractions; a table of
every state point (p, T, h, s, x); pump work from the real enthalpy rise next to the v·Δp
estimate; an energy-balance table with its closure error.

**Plots:** T-s diagram with the saturation dome, real isobar shapes and labelled state points
(subcritical and supercritical); efficiency against boiler pressure, main-steam temperature,
reheat pressure, condenser pressure and number of heaters.

**Presets:** typical steam conditions of Indian 210 MW and 500 MW subcritical and 660 MW and
800 MW supercritical units. These are typical values for the class of unit, not data for any
particular plant ([DECISIONS.md](DECISIONS.md) lists what was sourced and what was assumed).

![Sensitivity plots](docs/screenshots/sensitivity.png)

## The model

Everything is calculated per kg of main steam. Steam properties come from **IAPWS-95** through
CoolProp (its `HEOS` backend). IAPWS-IF97 can be selected as a cross-check; it is not the
default because CoolProp's IF97 backward equations are too coarse for small pump work
(details in DECISIONS.md, section 1). On the four presets the two formulations agree within
0.003 percentage points of efficiency.

**Turbine.** Cut into segments at each extraction and at the reheat point. For each segment

    h_out = h_in − η_t · (h_in − h_out,s)        h_out,s = h(p_out, s_in)

and the next segment starts from the real outlet state.

**Pumps.** `w = (h_out,s − h_in) / η_p`, compared in the app with `v·Δp / η_p`.

**Heater placement.** The feedwater temperature rise from condenser temperature to the final
feedwater temperature is shared equally between the heaters. Extraction pressure follows from
the heater outlet temperature: `p_sat(T)` for an open heater, `p_sat(T + TTD)` for a closed one.
The final feedwater temperature is an input, so the rule works for a supercritical boiler,
which has no saturation temperature.

**Two feedwater-heater models.**

1. *All open heaters* (the textbook model). Each heater mixes extraction steam with feedwater
   and delivers saturated liquid at its own pressure; a pump follows every heater.
   `y_i = m_out (h_out − h_in) / (h_ext − h_in)`, solved from the top heater down.
2. *Deaerator + closed heaters.* One open heater (the deaerator) in the middle; low-pressure
   closed heaters below it and high-pressure closed heaters above it; two pumps. Closed-heater
   feedwater leaves at `T_sat − TTD`; drains leave as saturated liquid and are throttled to the
   next lower heater, ending in the deaerator (HP) and the condenser (LP).

**Performance.**

    η = (w_turbine − w_pump) / (q_boiler + q_reheat)
    heat rate = 3600 / η  kJ/kWh          1 kcal = 4.1868 kJ
    steam rate = 3600 / w_net  kg/kWh
    T_mean = q_in / Σ(m·Δs)  over boiler and reheater
    η_Carnot = 1 − T_condenser / T_max

### Assumptions

- No pressure drop in boiler, reheater, condenser, heaters or piping.
- No heat loss from turbine, pumps, heaters or piping.
- Condensate leaves the condenser as saturated liquid.
- One turbine isentropic efficiency for every segment, wet or dry; one pump efficiency for
  every pump.
- Closed heaters: condensing zone only (no desuperheating zone, no drain cooler), TTD ≥ 0.
- Kinetic and potential energy changes neglected.

### Not included

Boiler efficiency, generator and mechanical losses, auxiliary power (these enter only in the
optional "Plant-level estimate" tab, as simple factors), gland-steam and leakage flows, make-up,
turbine leaving loss, part-load operation, double reheat.

## Validation

1854 automated tests (`pytest`), all passing. What they establish:

| Check | Scope | Result |
|---|---|---|
| First law: heat in − heat out = net work | 116 configurations × 2 property formulations | closes within 1e-8 kJ/kg (values of order 1000 kJ/kg) |
| Mass and energy balance on every heater | all 108 configurations with heaters, both heater models | within 1e-9 kJ/kg and 1e-12 kg |
| Entropy book-keeping around the cycle; no adiabatic component loses entropy | same 116 × 2 | closes within 1e-9 kJ/kg·K |
| Zero heaters, no reheat, ideal machines = hand-calculated simple Rankine cycle | 3 sets of steam conditions | equal to 9 significant figures |
| One ideal open heater = hand calculation from the heater balance | 1 case | equal to 7 significant figures |
| Efficiency below Carnot, and below `1 − T_cond/T_mean` | all configurations | holds |
| Each added heater raises efficiency, by less each time | no reheat, automatic placement, 0–8 heaters | holds |
| Random inputs never crash | 1500 random input sets | each one solves or gives a clear message |
| App starts and handles bad inputs | Streamlit AppTest, 12 tests | passes |

The 116 configurations cover subcritical and supercritical pressure, with and without reheat,
0–8 heaters, both heater models, ideal and real machines.

One qualification, stated because it is true: with reheat, every added heater still raises
efficiency, but the gain does not shrink at every single step. When an extraction point moves
from one side of the reheater to the other, the value of that heater changes.

**Textbook comparison.** Cengel & Boles, *Thermodynamics: An Engineering Approach*, Example 10-1
(simple ideal Rankine cycle: 3 MPa, 350 °C, condenser 75 kPa):

| Quantity | Book | Model | Deviation |
|---|---:|---:|---:|
| h, pump inlet (kJ/kg) | 384.44 | 384.44 | −0.001 % |
| h, pump outlet | 387.47 | 387.47 | −0.000 % |
| h, turbine inlet | 3116.1 | 3116.06 | −0.001 % |
| x, turbine exit | 0.8861 | 0.8861 | +0.005 % |
| h, turbine exit | 2403.0 | 2403.02 | +0.001 % |
| q_in | 2728.6 | 2728.59 | −0.000 % |
| q_out | 2018.6 | 2018.58 | −0.001 % |
| Thermal efficiency | 26.0 % | 26.02 % | +0.08 % (book rounds to 0.1) |

Five further cases from the same chapter (Examples 10-3 a/b/c, 10-4 reheat, 10-5 one open
heater) are in the test suite and agree within 0.13 %, but their reference answers have not
yet been checked against a copy of the book, so they are not claimed as validation here. They
are marked as such in `tests/textbook_data.py`.

The closed-heater model has no textbook comparison. Its support is the balance checks above
and its agreement with the open-heater model in the cases where the two must coincide.

`python scripts/validation_report.py` reprints every number in this section from the code.

## Results for the typical-unit presets

| Preset | Cycle efficiency | Cycle heat rate (kcal/kWh) | Steam rate (kg/kWh) | Exhaust dryness |
|---|---:|---:|---:|---:|
| 210 MW subcritical (150 kg/cm², 535/535 °C, 6 heaters) | 44.40 % | 1937 | 2.875 | 0.927 |
| 500 MW subcritical (170 kg/cm², 537/537 °C, 6 heaters) | 44.94 % | 1913 | 2.913 | 0.920 |
| 660 MW supercritical (247 kg/cm², 565/593 °C, 8 heaters) | 48.02 % | 1791 | 2.776 | 0.915 |
| 800 MW supercritical (same steam conditions as 660 MW) | 48.02 % | 1791 | 2.776 | 0.915 |

Deaerator + closed-heater model, turbine efficiency 0.88 (subcritical) or 0.90 (supercritical),
pump efficiency 0.80, condenser 0.10 bar. These are cycle figures under the assumptions above;
a real unit's turbine-cycle heat rate is higher.

At the 500 MW conditions, with the same machine efficiencies:

| Cycle | Efficiency |
|---|---:|
| No reheat, no feedwater heating | 37.10 % |
| Reheat only | 39.08 % |
| Six heaters only | 43.85 % |
| Reheat and six heaters | 44.94 % |

## Limitations

- It is a design-point thermodynamic model, not a plant heat balance. See "Assumptions" and
  "Not included".
- The optimum reheat pressure shown in the sensitivity plot is a thermodynamic optimum of this
  model. Without feedwater heating it falls near a quarter of the boiler pressure, the textbook
  rule; with feedwater heating to a fixed temperature it moves higher and the curve is flat.
  Real reheat pressures are also set by things the model leaves out.
- The reheat-pressure curve has small kinks where the reheat pressure crosses an extraction
  pressure.
- Close to the critical point (boiler pressure within a few bar of 220.64 bar, or steam only
  slightly above 374 °C at supercritical pressure) properties change very steeply and results
  are sensitive to the inputs.
- Saturated steam at the turbine inlet is not accepted; enter a temperature slightly above
  saturation.
- Preset values are typical, partly assumed, and not those of any specific unit.

## Project layout

```
app.py                     Streamlit interface: inputs, tables, charts (no physics)
rankine/
  steam.py                 steam properties (the only file that calls CoolProp)
  inputs.py                the inputs and the checks on them
  extraction.py            heater pressures from the equal-temperature-rise rule
  machines.py              turbine expansion and pump compression
  feedwater_open.py        heater model 1: all open heaters
  feedwater_closed.py      heater model 2: deaerator + closed heaters
  cycle.py                 solves the cycle; heat, work and performance figures
  plots.py, sweeps.py      T-s diagram, sensitivity studies
  presets.py, plant.py     typical-unit presets, plant-level estimate
  records.py               data classes
tests/                     pytest suite
scripts/
  validation_report.py     reprints the numbers quoted in this README
  solve_one_cycle.py       solve one cycle in the terminal (for checking textbook problems)
DECISIONS.md               choices made, and why
```

## References

- Y. A. Cengel, M. A. Boles, *Thermodynamics: An Engineering Approach*, chapter 10.
- IAPWS, *Revised Release on the IAPWS Formulation 1995 for the Thermodynamic Properties of
  Ordinary Water Substance for General and Scientific Use*.
- I. H. Bell et al., "Pure and Pseudo-pure Fluid Thermophysical Property Evaluation and the
  Open-Source Thermophysical Property Library CoolProp", *Ind. Eng. Chem. Res.* 53 (2014).
- Central Electricity Authority (India), *Standard Technical Features of BTG System for
  Supercritical 660/800 MW Thermal Units* (steam parameters of the supercritical presets).
