"""Settings shared by all tests."""

import pytest

from rankine import steam


@pytest.fixture(autouse=True)
def default_property_backend():
    """Every test starts and ends with the default steam-property formulation,
    so a test that switches formulation cannot affect the tests after it."""
    steam.set_backend(steam.BACKEND_IAPWS95)
    yield
    steam.set_backend(steam.BACKEND_IAPWS95)
