"""The two steam-property formulations must give the same cycle, to engineering accuracy."""

import pytest

from rankine import solve_cycle, steam
from rankine.presets import PRESETS


@pytest.mark.parametrize("name", PRESETS)
def test_preset_efficiency_is_the_same_with_if97_and_iapws95(name):
    _, inputs, _ = PRESETS[name]
    iapws95 = solve_cycle(inputs)
    steam.set_backend(steam.BACKEND_IF97)
    try:
        if97 = solve_cycle(inputs)
    finally:
        steam.set_backend(steam.BACKEND_IAPWS95)
    assert iapws95.backend == steam.BACKEND_IAPWS95
    assert if97.backend == steam.BACKEND_IF97
    # Within 0.01 percentage points of efficiency and 0.1 % on net work.
    assert if97.efficiency == pytest.approx(iapws95.efficiency, abs=1e-4)
    assert if97.work_net == pytest.approx(iapws95.work_net, rel=1e-3)
    assert abs(if97.energy_balance_error) < 1e-8


def test_unknown_backend_is_rejected():
    with pytest.raises(ValueError):
        steam.set_backend("steam tables")
    assert steam.get_backend() == steam.BACKEND_IAPWS95
