"""Worked examples from Cengel & Boles, "Thermodynamics: An Engineering Approach",
chapter 10 "Vapor and Combined Power Cycles" (example numbers as in the 7th-9th editions).

HOW FAR EACH EXAMPLE HAS BEEN CONFIRMED - please read
-----------------------------------------------------
confirmed = True   The given data and the published answer were checked
                   against copies of the textbook text found by web search
                   while this project was built.
confirmed = False  The numbers below were written down from memory of the
                   book.  Web search confirmed the problem data but did not
                   show the printed answers.  The model reproduces them
                   closely, which suggests they are right, but they have NOT
                   been checked against the book.  Check them against your
                   own copy before quoting them as a validation.

Each published value is stored exactly as the book prints it.  Enthalpies and
heats are in kJ/kg, efficiency in percent.
"""

from rankine import CycleInputs


def _state(result, description):
    return next(p.state for p in result.state_points if p.description.startswith(description))


# How to read each published quantity out of a solved cycle.
EXTRACT = {
    "h pump inlet": lambda r: r.pumps[0].inlet.h,
    "h pump outlet": lambda r: r.pumps[0].outlet.h,
    "h heater outlet": lambda r: r.heaters[0].feedwater_out.h,
    "h boiler inlet": lambda r: r.pumps[-1].outlet.h,
    "h main steam": lambda r: _state(r, "Main steam").h,
    "h cold reheat": lambda r: _state(r, "Cold reheat").h,
    "h hot reheat": lambda r: _state(r, "Hot reheat").h,
    "h extraction": lambda r: _state(r, "Extraction to heater 1").h,
    "h exhaust": lambda r: r.exhaust.h,
    "x exhaust": lambda r: r.exhaust_dryness,
    "extraction fraction y": lambda r: r.extraction_fractions[1],
    "q_in": lambda r: r.heat_in,
    "q_out": lambda r: r.heat_out,
    "efficiency %": lambda r: 100 * r.efficiency,
}

EXAMPLES = [
    dict(
        name="Example 10-1: simple ideal Rankine cycle",
        given="3 MPa, 350 degC at turbine inlet; condenser 75 kPa; ideal turbine and pump",
        confirmed=True,
        inputs=CycleInputs(30.0, 350.0, 0.75),
        published={
            "h pump inlet": 384.44, "h pump outlet": 387.47, "h main steam": 3116.1,
            "x exhaust": 0.8861, "h exhaust": 2403.0,
            "q_in": 2728.6, "q_out": 2018.6, "efficiency %": 26.0,
        },
    ),
    dict(
        name="Example 10-3 (a): effect of condenser pressure",
        given="3 MPa, 350 degC; condenser 10 kPa; ideal",
        confirmed=False,
        inputs=CycleInputs(30.0, 350.0, 0.10),
        published={
            "h pump inlet": 191.81, "h pump outlet": 194.83, "h main steam": 3116.1,
            "x exhaust": 0.8128, "h exhaust": 2136.1,
            "q_in": 2921.3, "q_out": 1944.3, "efficiency %": 33.4,
        },
    ),
    dict(
        name="Example 10-3 (b): effect of superheat",
        given="3 MPa, 600 degC; condenser 10 kPa; ideal",
        confirmed=False,
        inputs=CycleInputs(30.0, 600.0, 0.10),
        published={
            "h main steam": 3682.8, "x exhaust": 0.915, "h exhaust": 2380.3,
            "q_in": 3488.0, "q_out": 2188.5, "efficiency %": 37.3,
        },
    ),
    dict(
        name="Example 10-3 (c): effect of boiler pressure",
        given="15 MPa, 600 degC; condenser 10 kPa; ideal",
        confirmed=False,
        inputs=CycleInputs(150.0, 600.0, 0.10),
        published={
            "h pump outlet": 206.95, "h main steam": 3583.1,
            "x exhaust": 0.804, "h exhaust": 2115.3,
            "q_in": 3376.2, "q_out": 1923.5, "efficiency %": 43.0,
        },
    ),
    dict(
        name="Example 10-4: ideal reheat Rankine cycle",
        given="15 MPa, 600 degC; reheat at 4 MPa to 600 degC; condenser 10 kPa; ideal "
              "(the book finds the 4 MPa from a 10.4 % exhaust-moisture limit)",
        confirmed=False,
        inputs=CycleInputs(150.0, 600.0, 0.10, reheat=True, reheat_pressure_bar=40.0,
                           reheat_temp_c=600.0),
        published={
            # The book also gives 375.5 degC at the cold-reheat point (model: 374.7 degC).
            # It is left out of the percentage comparison because a percentage of a
            # Celsius temperature has no meaning; the small difference comes from the
            # book interpolating linearly in its superheated-steam table.
            "h cold reheat": 3155.0, "h hot reheat": 3674.9,
            "x exhaust": 0.896, "h exhaust": 2335.1,
            "q_in": 3896.1, "q_out": 2143.3, "efficiency %": 45.0,
        },
    ),
    dict(
        name="Example 10-5: ideal regenerative cycle, one open feedwater heater",
        given="15 MPa, 600 degC; extraction to one open heater at 1.2 MPa; condenser 10 kPa; ideal",
        confirmed=False,
        inputs=CycleInputs(150.0, 600.0, 0.10, n_heaters=1, extraction_pressures_bar=(12.0,)),
        published={
            "h pump outlet": 193.01, "h heater outlet": 798.33, "h boiler inlet": 814.03,
            "h main steam": 3583.1, "h extraction": 2860.2, "h exhaust": 2115.3,
            "extraction fraction y": 0.2270,
            "q_in": 2769.1, "q_out": 1486.9, "efficiency %": 46.3,
        },
    ),
]


def compare(example, result):
    """Rows of (quantity, published, computed, deviation in percent of the published value)."""
    rows = []
    for quantity, published in example["published"].items():
        computed = EXTRACT[quantity](result)
        rows.append((quantity, published, computed, 100 * (computed - published) / published))
    return rows
