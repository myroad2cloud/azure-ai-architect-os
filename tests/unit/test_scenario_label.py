"""The scenario label keeps the decimal point in a number: "productivity factor 0.70" must not become "0"."""

import pytest

from engines.workbench.estimate import changed_input


@pytest.mark.parametrize(
    ("note", "label"),
    [
        ("productivity factor 0.70. capacity too low", "productivity factor 0.70"),
        ("productivity factor 0.70", "productivity factor 0.70"),
        ("landing zone ready four weeks late. no capacity in week 24", "landing zone ready four weeks late"),
        (
            "cost rates +5%; baseline schedule repriced, price is recalculated at target margin",
            "cost rates +5%; baseline schedule repriced, price is recalculated at target margin",
        ),
        ("quantities +10%. ", "quantities +10%"),
    ],
)
def test_first_sentence_keeps_decimal_numbers(note, label):
    assert changed_input(note) == label
