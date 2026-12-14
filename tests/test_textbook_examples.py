"""Comparison with worked examples from Cengel & Boles.

See tests/textbook_data.py for the data and, importantly, for which examples
have been confirmed against the book and which are still to be confirmed.

Tolerance: the book rounds enthalpies to 5 significant figures and
efficiencies to 0.1 percentage points, and its steam tables differ from
IAPWS-95 in the last printed digit.  0.15 % covers that.
"""

import pytest

from rankine import solve_cycle
from tests.textbook_data import EXAMPLES, compare

TOLERANCE_PERCENT = 0.15

confirmed = [e for e in EXAMPLES if e["confirmed"]]
unconfirmed = [e for e in EXAMPLES if not e["confirmed"]]


@pytest.mark.parametrize("example", confirmed, ids=[e["name"] for e in confirmed])
def test_confirmed_textbook_example(example):
    result = solve_cycle(example["inputs"])
    for quantity, published, computed, deviation in compare(example, result):
        assert abs(deviation) < TOLERANCE_PERCENT, (
            f"{quantity}: published {published}, computed {computed:.4f}")


@pytest.mark.parametrize("example", unconfirmed, ids=[e["name"] for e in unconfirmed])
def test_textbook_example_with_answers_still_to_be_confirmed(example):
    """Reference values recalled from the book, not yet checked against it (see textbook_data.py)."""
    result = solve_cycle(example["inputs"])
    for quantity, published, computed, deviation in compare(example, result):
        assert abs(deviation) < TOLERANCE_PERCENT, (
            f"{quantity}: reference {published}, computed {computed:.4f}")


def test_reheat_example_meets_its_moisture_limit():
    """Example 10-4 chooses the reheat pressure so that exhaust moisture is 10.4 %."""
    example = next(e for e in EXAMPLES if "10-4" in e["name"])
    result = solve_cycle(example["inputs"])
    assert 100 * (1 - result.exhaust_dryness) == pytest.approx(10.4, abs=0.05)
