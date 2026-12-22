from datetime import datetime
from decimal import Decimal

import pytest

from etl import fonte


@pytest.mark.parametrize("texto, esperado", [
    ("1.234,56", Decimal("1234.56")),
    ("10", Decimal("10")),
    (" 0,05 ", Decimal("0.05")),
    ("", None),
    ("abc", None),
])
def test_decimal(texto, esperado):
    assert fonte.decimal(texto) == esperado


@pytest.mark.parametrize("texto, esperado", [
    ("31/12/2025", datetime(2025, 12, 31)),
    ("01/02/2025 13:45:00", datetime(2025, 2, 1, 13, 45)),
    ("2025-02-01T13:45:00", datetime(2025, 2, 1, 13, 45)),
    ("31/02/2025", None),
    ("", None),
])
def test_data(texto, esperado):
    assert fonte.data(texto) == esperado
