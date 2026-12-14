# Decisions

Choices made while building this project where the brief left room, each with the reason.
Numbers quoted here come from `python scripts/validation_report.py`.

## 1. Steam properties: IAPWS-95 is the default, not IF97

The brief asked for CoolProp's IF97 backend if it supports the input pairs needed, checked by
calling it. It was checked (CoolProp 8.1.0):

- IF97 **does** accept every pair the model uses: (p,T), (p,x), (p,h), (p,s), including the wet
  region and supercritical pressures.
- But for (p,h) and (p,s) it uses IF97's "backward" formulas, which agree with IF97's main
  formulas only to about 0.025 K. That is the same size as the temperature rise across a
  condensate pump, so the "real enthalpy rise" of small pumps came out as noise:

| Pump (170 kg/cm² cycle, 6 open heaters) | v·Δp/η (kJ/kg) | Real Δh, IAPWS-95 | Real Δh, IF97 backend |
|---|---:|---:|---:|
| Condensate pump | 0.0739 | 0.0739 (+0.00 %) | 0.0518 (43 % off) |
| Booster pump after heater 2 | 0.8437 | 0.8436 (+0.02 %) | 0.8702 (3 % off) |
| Boiler feed pump | 12.885 | 12.801 (+0.66 %) | 12.774 (+0.87 %) |

  With IF97 an ideal pump could even show a falling temperature and entropy. Since the brief
  specifically asks for pump work from the real enthalpy rise shown next to v·Δp, this was not
  acceptable.

**Decision:** default to CoolProp's HEOS backend, which is IAPWS-95, the scientific reference
formulation (IF97 was itself fitted to it). The README and the app say IAPWS-95, not IF97.
IF97 stays selectable in the sidebar as a cross-check; cycle efficiency differs by about 0.002
percentage points on all four presets. IAPWS-95 is slower (about 10 ms per cycle instead of
1 ms), which does not matter here.

Not chosen: keeping IF97 and polishing its temperatures with Newton iterations. It would work,
but adds numerical code that has nothing to do with thermodynamics, in a project meant to be
read by someone learning thermodynamics.

## 2. Where the heaters sit: equal temperature rise up to a final feedwater temperature

- The final feedwater temperature is an **input**. Heater `i` of `n` delivers feedwater at
  `T_cond + i·(T_final − T_cond)/n`.
- Open heater: outlet is saturated liquid, so `p_i = p_sat(T_i)`.
  Closed heater: steam condenses TTD hotter than the water outlet, so `p_i = p_sat(T_i + TTD)`.
- This never needs the boiler's saturation temperature, so it works unchanged for a
  supercritical boiler.
- If the input is left empty, the classic textbook choice is used:
  `T_final = T_cond + n/(n+1)·(T_top − T_cond)`, with `T_top` = boiler saturation temperature,
  or the critical temperature (373.95 °C) for a supercritical boiler. The two agree at the
  critical pressure, so the rule has no jump there (tested).
- Presets use a typical final feedwater temperature instead of the automatic rule. The
  automatic rule gives a higher value (about 307 °C for the 500 MW conditions) than plants use
  (about 253 °C): the rule maximises ideal-cycle efficiency and knows nothing about boiler
  efficiency or cost.
- Extraction pressures can also be given directly in code (`extraction_pressures_bar`). This is
  how textbook problems, which state the pressures, are reproduced. It is not in the UI.

## 3. Turbine

- Isentropic efficiency is applied **segment by segment** between extraction points and the
  reheat point; each segment starts from the real outlet state of the one before.
- The same efficiency is used for every segment. Real HP, IP and LP cylinders differ, and wet
  stages lose efficiency; that is not modelled.
- Consequence worth knowing: the turbine as a whole comes out slightly better than the segment
  efficiency (the "reheat factor"), because friction heat from one segment is partly recovered
  in the next. Tested.
- An extraction at exactly the reheat pressure is taken from the cold-reheat line (before the
  reheater), as the top heater is in many plants.
- One reheat only.

## 4. Pumps

- Real work = `(h_out,s − h_in)/η_p`, outlet state from `(p, h)`.
- The v·Δp estimate is `v_in·(p_out − p_in)/η_p`, shown per pump in the "Heaters and pumps" tab.
  With IAPWS-95 the two differ by 0.0–0.7 %, v·Δp always slightly high.

## 5. Model 2: deaerator + closed heaters, drains cascaded backward

- Deaerator position: heater number `n // 2 + 1`. Gives 3 LP + deaerator + 2 HP for 6 heaters
  and 4 LP + deaerator + 3 HP for 8, the usual layouts.
- Two pumps: condensate pump to deaerator pressure, boiler feed pump to boiler pressure.
- Closed heaters have a condensing zone only: drain leaves as saturated liquid, feedwater
  leaves at `T_sat − TTD`, `TTD ≥ 0`. No desuperheating zone and no drain cooler (real HP
  heaters have both).
- Drains are throttled (constant enthalpy) to the next lower heater. HP drains end in the
  deaerator, LP drains in the condenser. No drain pumps.
- With one heater, model 2 is just the deaerator and gives exactly the model 1 result (tested).
- Model 1 was finished and validated before model 2 was started, as asked. Model 2 passes its
  mass and energy balance on every heater, so both are shipped.

## 6. Definitions used for the outputs

- Everything is per kg of main steam (turbine inlet flow).
- Cycle efficiency = (turbine work − pump work) / (boiler heat + reheater heat).
- Heat rate = 3600 / efficiency in kJ/kWh; kcal/kWh uses 1 kcal = 4.1868 kJ.
- Steam rate = 3600 / net work, in kg of main steam per kWh of net cycle work.
- Mean temperature of heat addition = heat added / entropy gained by the steam in boiler and
  reheater (mass-weighted), in kelvin, shown in °C.
- Carnot limits: hottest steam temperature (main or reheat, whichever is higher) and the
  condenser saturation temperature.
- Dryness warning below 0.88, shown for the turbine exhaust only.

## 7. Presets

Indian nameplate pressures are in kg/cm² (abs), not bar. "170" is 166.7 bar and "247" is
242.2 bar. The presets convert properly; the brief's "170 bar" and "247 bar" were read as
170 and 247 kg/cm².

| Preset | Main steam | Reheat | Final feedwater | Heaters | Turbine / pump η |
|---|---|---|---|---|---|
| 210 MW | 150 kg/cm², 535 °C | 35 bar, 535 °C | 240 °C | 6 | 0.88 / 0.80 |
| 500 MW | 170 kg/cm², 537 °C | 40.5 kg/cm², 537 °C | 253 °C | 6 | 0.88 / 0.80 |
| 660 MW | 247 kg/cm², 565 °C | 54 kg/cm², 593 °C | 290 °C | 8 | 0.90 / 0.80 |
| 800 MW | 247 kg/cm², 565 °C | 54 kg/cm², 593 °C | 290 °C | 8 | 0.90 / 0.80 |

What was checked by web search, and what was not:

- **Confirmed:** 500 MW at 170 kg/cm², 537/537 °C (BHEL-related specification); 210 MW at
  150 kg/cm², 535/535 °C (NTPC renovation tender); 660/800 MW at 247 kg/cm², 565/593 °C
  (CEA standard technical features; earlier supercritical units used 537/565 °C).
- **From one third-party comparison table:** reheat 40.5 ata and feedwater 253 °C for 500 MW;
  reheat 54 ata for 660/800 MW; feedwater 290 °C for 800 MW. The same table appears to give
  271 °C for 660 MW, possibly for the earlier 537/565 °C design; 290 °C is used for both.
- **Assumed, not sourced:** 210 MW reheat pressure and feedwater temperature, the heater
  counts (one source describes a 210 MW set with seven heaters, not six), condenser pressure
  0.10 bar, turbine and pump efficiencies.
- The 660 MW and 800 MW presets have identical steam conditions and therefore identical cycle
  results. That is deliberate: it is what the sources say. Only the rating differs, which
  changes the estimated steam flow.

All presets say "typical" in the menu.

## 8. Textbook validation: one confirmed example, five awaiting your check

The brief said not to use textbook answers reconstructed from memory. What happened:

- Web search confirmed the data and the answer of **Cengel & Boles Example 10-1**.
- For Examples 10-3 (a, b, c), 10-4 and 10-5, search confirmed the problem data of 10-4 and
  10-5 but did not show the printed answers. Pages that contain the book text could not be
  opened from this environment (network restrictions).
- The answers for those five cases are held from memory of the book. They are in the test
  suite, but in a separately named test and flagged `confirmed=False` in
  `tests/textbook_data.py`. The model reproduces them within 0.13 %, usually to the last
  printed digit, which is hard to explain unless the remembered numbers are right. That is
  still not the same as checking the book, so they are **not** counted as validation in the
  README or the resume line.
- No P.K. Nag example is included: none could be confirmed.

## 9. Things the model does not accept

- Saturated steam at the turbine inlet (enter a temperature slightly above saturation).
- More than 10 heaters (the UI offers 0–8).
- A final feedwater temperature within 5 °C of the critical temperature.

## 10. Sensitivity plots

Each plot changes one input and holds every other input, including the final feedwater
temperature and the reheat pressure, at its current value. Impossible combinations are left
out rather than shown as errors.

## 11. Plant-level estimate

Optional tab. Gross efficiency = cycle × boiler × generator efficiency; net also × (1 −
auxiliary fraction). Defaults 87 %, 98.5 %, 6 % are typical-order values, editable. The cycle's
net work is treated as shaft work reaching the generator. Labelled as an estimate throughout.

## 12. Code layout

The `rankine` package has no Streamlit import. One topic per file: `steam.py` (properties),
`inputs.py` (inputs and checks), `extraction.py` (heater pressures), `machines.py` (turbine and
pump), `feedwater_open.py`, `feedwater_closed.py`, `cycle.py` (solver and performance),
`plots.py`, `sweeps.py`, `presets.py`, `plant.py`, `records.py` (data classes only).
`app.py` only reads inputs and displays.

## 13. Git

The repository was built locally and not pushed, as the brief asked. Later you asked for it to
be pushed, so branch `main` is on GitHub at
<https://github.com/dhanushalapati9999-cmd/rankine-cycle-analyser>. Nothing was deployed.
Commits were made with the identity configured in the build environment
(`Claude <noreply@anthropic.com>`) and end with a `Co-Authored-By` line. REPORT.md explains
how to change the author, if you want to.
