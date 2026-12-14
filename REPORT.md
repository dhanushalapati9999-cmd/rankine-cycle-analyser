# Report for Dhanush

## Status

**Everything in the brief is built and all 1854 tests pass. Nothing is unfinished.**
Three things are not fully verified, and you should know them before you rely on the project:

1. **Textbook validation rests on one confirmed example, not several.** Cengel & Boles
   Example 10-1 is confirmed. Five more cases match within 0.13 %, but their reference answers
   come from memory of the book and could not be checked against the text. You need to check
   them against your copy (table below). Until then the resume line must not say "examples".
2. **`run.bat` has never been run.** The project was built on Linux. `run.sh` was tested from a
   clean copy (it created the environment, started the app and passed all tests). The Windows
   script is short and standard, but untested.
3. **Preset values are partly assumed.** Main-steam pressure and temperatures are sourced. The
   210 MW reheat pressure and feedwater temperature, all heater counts and all machine
   efficiencies are representative assumptions. The app labels every preset "typical".

Two things differ from what you asked for, both on purpose:

- **The steam properties are IAPWS-95, not IF97.** IF97 was tested as you asked. It accepts
  every input pair, but its accuracy was too coarse for pump work (see DECISIONS.md section 1).
  The README and app say IAPWS-95.
- **"170 bar" and "247 bar" are really 170 and 247 kg/cm²**, which are 166.7 and 242.2 bar.
  The presets use the converted values.

## How to get the project onto your computer

This session ran on a cloud machine, not on your laptop. At your request the project was
pushed to your GitHub repository, branch `main`:

<https://github.com/dhanushalapati9999-cmd/rankine-cycle-analyser>

```bash
git clone https://github.com/dhanushalapati9999-cmd/rankine-cycle-analyser.git
```

It was also sent to you in the conversation as `rankine-cycle-analyser.zip`, made before this
note was added. Neither copy contains the virtual environment, which cannot be moved between
computers. In the project folder:

- Windows: double-click `run.bat`, or run `run.bat` in a terminal opened in the folder.
- macOS / Linux: `./run.sh`

The first run creates `.venv` inside the folder and installs the packages (a few minutes).
You need Python 3.10 or newer; on Windows tick "Add Python to PATH" when installing it.

## What was built

- `rankine/` — the physics, with no Streamlit code. About 1500 lines including comments.
- `app.py` — the Streamlit app: sidebar inputs, headline figures, seven tabs (T-s diagram, state
  points, heaters and pumps, energy balance, sensitivity, plant-level estimate, model notes).
- Two feedwater-heater models: all open heaters, and deaerator + closed heaters with drains
  cascaded backward and a TTD input. Both pass their balance checks, so both are shipped.
- `tests/` — 1854 pytest tests. `scripts/validation_report.py` reprints every number in this
  report. `scripts/solve_one_cycle.py` solves one cycle in the terminal.
- Six git commits on branch `main`, pushed to GitHub when you asked for it. Nothing was
  deployed.

Suggested reading order for learning the thermodynamics: `steam.py` → `machines.py` →
`extraction.py` → `feedwater_open.py` → `cycle.py` → `feedwater_closed.py`. Each file starts
with an explanation of the physics it contains.

## Validation results

All figures below were produced by the code (`python scripts/validation_report.py`).

### Balance and limiting-case tests

| Test | Cases | Result |
|---|---|---|
| Heat in − heat out = net work | 116 configurations, with IAPWS-95 and with IF97 | largest error below 1e-8 kJ/kg |
| Mass balance on each heater | 108 configurations with heaters | below 1e-12 kg/kg |
| Energy balance on each heater | same | below 1e-9 kJ/kg |
| Entropy changes sum to zero around the cycle | 116 × 2 | below 1e-9 kJ/kg·K |
| No turbine segment, pump or heater loses entropy | 116 × 2 | holds |
| Simple ideal cycle = hand calculation | 3 conditions | efficiency equal to 9 significant figures |
| One ideal open heater = hand calculation | 1 | equal to 7 significant figures |
| Simple ideal cycle efficiency = 1 − T_cond/T_mean | 1 | equal to 7 significant figures |
| Efficiency < Carnot | 116 × 1 | holds |
| Heaters: rising efficiency, shrinking gains | no reheat, automatic rule, 3 conditions × ideal/real | holds |
| Heaters with reheat: rising efficiency | 4 cases, 0–8 heaters | holds; gains do **not** shrink at every step |
| Ideal reheat optimum near ¼ of boiler pressure | 1 | found at 0.247 (41 bar of 166.7 bar) |
| Model 2 with one heater = model 1 | 1 | identical |
| 1500 random input sets | — | every one solves or raises a clear input error |
| Streamlit AppTest | 12 tests | app starts; bad inputs give a message |

The first-law test is a real check, not a tautology: heat added, heat rejected and work are
summed from different components with different mass flows, so they agree only if the flows
and heater balances are all consistent.

### Textbook example, confirmed

Cengel & Boles Example 10-1 (3 MPa, 350 °C, condenser 75 kPa, ideal): largest deviation
**0.081 %**, and that is the efficiency, which the book rounds to 26.0 % (model 26.02 %).
Every enthalpy agrees within 0.005 %. Full table in README.md.

### Textbook examples for you to confirm

Example numbers are as in the 7th–9th editions, chapter 10. If your copy prints the same
"Book" values, change `confirmed=False` to `confirmed=True` for that example in
`tests/textbook_data.py`. If it prints something different, correct the number there and run
`pytest` again.

**Example 10-3** (ideal, condenser 10 kPa): (a) 3 MPa, 350 °C; (b) 3 MPa, 600 °C; (c) 15 MPa, 600 °C

| Quantity | (a) book / model | (b) book / model | (c) book / model |
|---|---|---|---|
| h turbine inlet (kJ/kg) | 3116.1 / 3116.06 | 3682.8 / 3682.83 | 3583.1 / 3583.13 |
| x turbine exit | 0.8128 / 0.8128 | 0.915 / 0.9149 | 0.804 / 0.8041 |
| h turbine exit | 2136.1 / 2136.08 | 2380.3 / 2380.19 | 2115.3 / 2115.24 |
| q_in | 2921.3 / 2921.24 | 3488.0 / 3488.01 | 3376.2 / 3376.23 |
| q_out | 1944.3 / 1944.27 | 2188.5 / 2188.38 | 1923.5 / 1923.43 |
| Efficiency | 33.4 % / 33.44 % | 37.3 % / 37.26 % | 43.0 % / 43.03 % |

**Example 10-4** (ideal reheat: 15 MPa, 600 °C, reheat at 4 MPa to 600 °C, condenser 10 kPa;
the book finds 4 MPa from a 10.4 % moisture limit)

| Quantity | Book | Model |
|---|---:|---:|
| h after HP turbine | 3155.0 | 3153.87 |
| T after HP turbine | 375.5 °C | 374.7 °C |
| h after reheater | 3674.9 | 3674.87 |
| x turbine exit | 0.896 | 0.8962 |
| h turbine exit | 2335.1 | 2335.62 |
| q_in / q_out | 3896.1 / 2143.3 | 3897.22 / 2143.81 |
| Efficiency | 45.0 % | 44.99 % |

**Example 10-5** (ideal, one open heater: 15 MPa, 600 °C, extraction at 1.2 MPa, condenser 10 kPa)

| Quantity | Book | Model |
|---|---:|---:|
| h after condensate pump | 193.01 | 193.01 |
| h leaving heater | 798.33 | 798.33 |
| h entering boiler | 814.03 | 813.98 |
| h extraction steam | 2860.2 | 2858.78 |
| Extracted fraction y | 0.2270 | 0.2271 |
| q_in / q_out | 2769.1 / 1486.9 | 2769.16 / 1486.68 |
| Efficiency | 46.3 % | 46.31 % |

Largest deviation across these five cases: 0.13 % (again an efficiency rounded by the book).

**Not validated against any book:** the closed-heater model, reheat with regeneration together,
and non-ideal machines. Cengel's Example 10-6 (one open and one closed heater with reheat)
pumps the closed heater's drain forward, which this model does not do, so it cannot be used.
No P.K. Nag example is included because none could be confirmed. To check one from your own
copy, type its data into `scripts/solve_one_cycle.py`.

### Plausibility against real units (not a validation)

| Preset | Model cycle heat rate | Estimated gross unit heat rate | Estimated main steam |
|---|---:|---:|---:|
| 210 MW | 1937 kcal/kWh | 2260 kcal/kWh | 613 t/h |
| 500 MW | 1913 kcal/kWh | 2233 kcal/kWh | 1479 t/h |
| 660 MW | 1791 kcal/kWh | 2090 kcal/kWh | 1860 t/h |
| 800 MW | 1791 kcal/kWh | 2090 kcal/kWh | 2254 t/h |

Estimates use boiler efficiency 87 % and generator efficiency 98.5 %. The cycle heat rates
are lower (better) than real design turbine-cycle heat rates, as expected from a model with
no pressure drops and no leakage or leaving losses. I did not find a sourced design heat rate
to put beside them, so no percentage comparison is claimed.

## Resume line

Your draft, with what the code supports:

- "up to N feed heaters": N = 8 in the app.
- "at 170 bar / 537 °C": the 500 MW figure is 170 kg/cm², which is 166.7 bar.
- X and Y: 37.1 % and 44.9 % (same turbine 0.88 and pump 0.80 efficiencies in both).
- "validated against textbook examples within Z %": only one example is confirmed, so the
  plural is not yet true.

**Use this now:**

> Developed a Rankine cycle analyser (Python, CoolProp, Streamlit) with reheat and up to 8
> feedwater heaters; at typical 500 MW conditions (170 kg/cm², 537/537 °C) reheat plus
> six-heater regeneration raised cycle efficiency from 37.1 % to 44.9 %; reproduces a
> Cengel & Boles worked example within 0.1 % and closes the energy balance across 116
> test configurations.

**After you confirm the five cases above against your book**, the last part can become:
"validated against six Cengel & Boles worked cases within 0.15 %".

Say "cycle efficiency" in the line. 44.9 % is not a plant efficiency, and an interviewer from
a power company will know that a 500 MW unit does not reach it.

## Decisions (full reasons in DECISIONS.md)

| Decision | Why |
|---|---|
| IAPWS-95 by default, IF97 as cross-check | IF97 backward equations gave 43 % error on condensate-pump work |
| Final feedwater temperature is an input; equal temperature rise per heater | Works for supercritical boilers, which have no saturation temperature |
| Automatic rule uses the critical temperature above the critical pressure | Keeps the rule continuous across 220.64 bar |
| One turbine efficiency for every segment | Simplest defensible choice; the reheat-factor effect is tested and documented |
| Deaerator at heater `n//2 + 1`; drains to deaerator and condenser | Gives the usual 3 LP + D + 2 HP and 4 LP + D + 3 HP layouts |
| Closed heaters: condensing zone only, TTD ≥ 0 | Keeps the heater balance a single clear equation |
| Presets in kg/cm² converted to bar, labelled "typical" | Indian nameplate convention; values partly assumed |
| 660 MW and 800 MW presets identical | Same steam conditions in the sources |
| Five textbook cases kept but flagged unconfirmed | Could not verify the printed answers |
| Saturated steam at turbine inlet not accepted | (p, T) cannot fix a state on the saturation line |

## Known limitations

- No pressure drops, heat losses, leakage flows or leaving loss; one efficiency for the whole
  turbine. The result is a cycle efficiency, higher than any real unit's.
- Closed heaters have no desuperheating zone or drain cooler.
- The reheat-pressure optimum is purely thermodynamic. For the 660 MW preset the model puts it
  near 111 bar, far above the 53 bar plants use; the curve is flat (0.3 percentage points
  between the two) and the model has no cost or wetness penalty. Expect a question on this.
- The reheat-pressure curve has kinks where the reheat pressure crosses an extraction pressure.
- Results near the critical point are sensitive to the inputs.
- Tested only on Linux, Python 3.13, with the package versions in `requirements-lock.txt`.

## Things that were tried and did not work

- **IF97 as the property backend.** It ran and gave the right efficiency, but pump work and
  entropy of ideal pumps were visibly wrong at the fourth significant figure and worse.
- **Confirming the textbook answers online.** Search engines returned the problem statements;
  the pages holding the worked solutions could not be opened from the build machine.
- **A test that heater gains always shrink.** It failed with reheat (for example the 6th
  heater on the 170 kg/cm² reheat cycle with automatic placement gains more than the 5th).
  The model is right and the expectation was too strong, so the test now requires shrinking
  gains only without reheat, and rising efficiency in all cases.

## Notes on the git history

The commits are authored as `Claude <noreply@anthropic.com>`, the identity configured on
the build machine, and each message ends with a `Co-Authored-By: Claude` line. Your name and
e-mail were not put into the history. To make yourself the author, run these in your clone:

```bash
git config user.name "Your Name"
```

```bash
git config user.email "your-github-email@example.com"
```

```bash
git rebase --root --exec "git commit --amend --no-edit --reset-author"
```

That changes the author and keeps the messages, including the `Co-Authored-By` lines. Whether
to keep those lines is your decision. Because the commits are already on GitHub, the rewritten
history then has to replace the old one:

```bash
git push --force-with-lease origin main
```

## Questions an interviewer is likely to ask

- Why is 45 % so much higher than a real 500 MW unit's efficiency? (Cycle against plant:
  the "Plant-level estimate" tab gives about 36 % net with typical loss factors.)
- Which steam tables? (IAPWS-95 through CoolProp; why not IF97 is in DECISIONS.md.)
- How are extraction pressures chosen, and what happens above the critical pressure?
- Why does adding a heater help, and why does each one help less?
- Why is the model's best reheat pressure higher than the plant's?
- What does TTD do to efficiency? (About 0.04 percentage points per °C on the 500 MW preset.)
