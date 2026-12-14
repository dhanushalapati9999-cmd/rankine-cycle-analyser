"""Smoke test of the Streamlit app, using Streamlit's own test harness (AppTest).

It runs app.py without a browser and checks that the page builds, shows
results, and turns bad inputs into a message instead of an exception.
"""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")


@pytest.fixture(scope="module")
def first_run():
    return AppTest.from_file(APP, default_timeout=120).run()


def metric(app, label):
    return next(m.value for m in app.metric if m.label == label)


def number_input(app, label):
    return next(n for n in app.number_input if n.label == label)


def test_app_starts_and_shows_results(first_run):
    assert not first_run.exception
    assert not first_run.error
    assert first_run.title[0].value == "Rankine cycle analyser"
    efficiency = float(metric(first_run, "Cycle thermal efficiency").rstrip(" %"))
    assert 40.0 < efficiency < 50.0
    assert "kcal/kWh" in metric(first_run, "Cycle heat rate")
    assert "kg/kWh" in metric(first_run, "Steam rate")
    assert len(first_run.dataframe) >= 4          # states, heaters, pumps, energy balance


def test_app_says_it_shows_cycle_not_plant_efficiency(first_run):
    notice = " ".join(info.value for info in first_run.info)
    assert "cycle" in notice and "boiler efficiency" in notice and "auxiliary power" in notice
    assert "IAPWS-95" in notice


def test_app_starts_on_a_preset_labelled_typical(first_run):
    preset = first_run.selectbox[0]
    assert "typical" in preset.value
    assert number_input(first_run, "Boiler pressure (bar)").value == pytest.approx(166.7)


@pytest.mark.parametrize("preset", [
    "210 MW subcritical (typical)", "660 MW supercritical (typical)",
    "800 MW supercritical (typical)",
])
def test_every_preset_loads(preset):
    app = AppTest.from_file(APP, default_timeout=120).run()
    app.selectbox[0].select(preset).run()
    assert not app.exception
    assert not app.error
    assert 40.0 < float(metric(app, "Cycle thermal efficiency").rstrip(" %")) < 52.0


def test_both_heater_models_and_no_heaters_run():
    app = AppTest.from_file(APP, default_timeout=120).run()
    app.radio[0].set_value("open").run()
    assert not app.exception and not app.error
    app.slider[2].set_value(0).run()              # number of feedwater heaters
    assert not app.exception and not app.error
    app.checkbox[0].uncheck().run()               # reheat off
    assert not app.exception and not app.error


def test_editing_an_input_switches_the_preset_to_custom():
    app = AppTest.from_file(APP, default_timeout=120).run()
    number_input(app, "Main-steam temperature (°C)").set_value(560.0).run()
    assert not app.exception
    assert app.selectbox[0].value == "Custom"


def test_reheat_pressure_above_boiler_pressure_gives_a_message_not_a_crash():
    app = AppTest.from_file(APP, default_timeout=120).run()
    number_input(app, "Reheat pressure (bar)").set_value(200.0).run()
    assert not app.exception
    assert len(app.error) == 1
    assert "Reheat pressure" in app.error[0].value
    assert len(app.metric) == 0                   # no results are shown for impossible inputs


def test_main_steam_below_saturation_gives_a_message_not_a_crash():
    app = AppTest.from_file(APP, default_timeout=120).run()
    number_input(app, "Main-steam temperature (°C)").set_value(300.0).run()
    assert not app.exception
    assert len(app.error) == 1
    assert "saturation" in app.error[0].value


def test_wet_exhaust_gives_a_warning():
    app = AppTest.from_file(APP, default_timeout=120).run()
    app.checkbox[0].uncheck().run()               # reheat off: exhaust becomes much wetter
    assert not app.exception and not app.error
    assert float(metric(app, "Turbine-exit dryness fraction")) < 0.88
    assert any("dryness fraction" in warning.value for warning in app.warning)


def test_if97_cross_check_can_be_selected():
    app = AppTest.from_file(APP, default_timeout=120).run()
    reference = float(metric(app, "Cycle thermal efficiency").rstrip(" %"))
    app.selectbox[1].select("IF97").run()
    assert not app.exception and not app.error
    assert float(metric(app, "Cycle thermal efficiency").rstrip(" %")) == pytest.approx(reference, abs=0.02)
    assert "IF97" in " ".join(info.value for info in app.info)
