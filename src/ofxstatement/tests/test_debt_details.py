"""Standard OFX debt metadata must not change legacy transaction output."""

from datetime import datetime
from decimal import Decimal
from xml.etree import ElementTree

import pytest

from ofxstatement.exceptions import ValidationError
from ofxstatement.ofx import OfxWriter
from ofxstatement.statement import InvestStatementLine, Statement


def debt(trntype: str = "BUYDEBT") -> InvestStatementLine:
    line = InvestStatementLine(
        "synthetic-id",
        datetime(2040, 1, 2),
        "SYNTHETIC",
        trntype,
        security_id="000000042",
        amount=Decimal("-2025"),
        security_id_type="CUSIP",
        security_type="DEBT",
        par_value=Decimal("100"),
        debt_type="COUPON",
    )
    line.units = Decimal("2000")
    line.unit_price = Decimal("101.25")
    if trntype == "SELLDEBT":
        line.units = -line.units
        line.amount = Decimal("2025")
    return line


def document(line: InvestStatementLine) -> ElementTree.Element:
    statement = Statement(account_id="SYNTHETIC", currency="USD")
    statement.broker_id = "SYNTHETIC"
    statement.start_date = statement.end_date = line.date
    statement.invest_lines = [line]
    xml = OfxWriter(statement).toxml()
    return ElementTree.fromstring(xml[xml.index("<OFX>") :])


@pytest.mark.parametrize(
    "trntype,inner", [("BUYDEBT", "INVBUY"), ("SELLDEBT", "INVSELL")]
)
def test_accrued_interest_is_outside_trade_total(trntype: str, inner: str) -> None:
    line = debt(trntype)
    setattr(line, "accrued_interest", Decimal("8.00"))
    before = line.amount
    root = document(line)
    transaction = root.find(".//" + trntype)
    assert transaction is not None
    assert transaction.findtext("ACCRDINT") == "8.00"
    assert transaction.find(inner + "/ACCRDINT") is None
    total = transaction.findtext(inner + "/TOTAL")
    assert total is not None and Decimal(total) == before
    assert line.amount == before


def test_debt_sale_reason_and_settlement_date() -> None:
    line = debt("SELLDEBT")
    setattr(line, "debt_sell_reason", "MATURITY")
    setattr(line, "date_settle", datetime(2040, 1, 5))
    root = document(line)
    assert root.findtext(".//SELLDEBT/SELLREASON") == "MATURITY"
    assert root.findtext(".//INVTRAN/DTSETTLE") == "20400105"


def test_default_debt_output_retains_legacy_omissions() -> None:
    root = document(debt())
    assert root.find(".//ACCRDINT") is None
    assert root.find(".//SELLREASON") is None
    assert root.find(".//DTSETTLE") is None


@pytest.mark.parametrize(
    "field,value",
    [
        ("accrued_interest", Decimal("NaN")),
        ("accrued_interest", Decimal("sNaN")),
        ("accrued_interest", Decimal("Infinity")),
        ("accrued_interest", Decimal("-1")),
        ("debt_sell_reason", "INVALID"),
        ("date_settle", "not a datetime"),
    ],
)
def test_invalid_optional_debt_fields_fail_validation(
    field: str, value: object
) -> None:
    line = debt("SELLDEBT")
    setattr(line, field, value)
    with pytest.raises(ValidationError):
        line.assert_valid()
    with pytest.raises(ValidationError):
        document(line)


def test_debt_only_fields_are_not_silently_dropped_on_stock_transactions() -> None:
    line = debt()
    line.trntype, line.trntype_detailed = "BUYSTOCK", "BUY"
    setattr(line, "accrued_interest", Decimal("8"))
    with pytest.raises(ValidationError):
        line.assert_valid()
    with pytest.raises(ValidationError):
        document(line)
