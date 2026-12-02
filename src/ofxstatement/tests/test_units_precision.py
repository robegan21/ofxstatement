"""Plugins may preserve fractional units without changing the default format."""

from datetime import datetime
from decimal import Decimal

import pytest

from ofxstatement.exceptions import ValidationError
from ofxstatement.ofx import OfxWriter
from ofxstatement.statement import InvestStatementLine, Statement


def trade():
    line = InvestStatementLine(
        "synthetic",
        datetime(2040, 1, 2),
        trntype="BUYSTOCK",
        trntype_detailed="BUY",
        security_id="SYNTH",
        amount=Decimal("-12.34"),
    )
    line.units = Decimal("0.12345678")
    line.unit_price = Decimal("99.954")
    return line


def xml(line):
    statement = Statement(account_id="SYNTH", currency="USD")
    statement.invest_lines = [line]
    return OfxWriter(statement).toxml()


def test_plugin_can_preserve_eight_decimal_units():
    line = trade()
    setattr(line, "units_precision", 8)
    line.assert_valid()
    assert "<UNITS>0.12345678</UNITS>" in xml(line)
    assert "<TOTAL>-12.34</TOTAL>" in xml(line)


def test_default_units_format_remains_five_decimals():
    assert "<UNITS>0.12346</UNITS>" in xml(trade())


@pytest.mark.parametrize("precision", [-1, 19, True, "8", 1.5])
def test_invalid_precision_is_rejected_by_validation_and_writer(precision):
    line = trade()
    setattr(line, "units_precision", precision)
    with pytest.raises(ValidationError):
        line.assert_valid()
    with pytest.raises(ValidationError):
        xml(line)
