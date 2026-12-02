"""Employer-plan units can use named OTHER securities without fake tickers."""

from datetime import datetime
from decimal import Decimal
from xml.etree import ElementTree

import pytest

from ofxstatement.exceptions import ValidationError
from ofxstatement.ofx import OfxWriter
from ofxstatement.statement import InvestStatementLine, Statement


def investment(kind="BUYOTHER", name="Synthetic plan fund"):
    line = InvestStatementLine(
        id="synthetic-other",
        date=datetime(2040, 1, 2),
        trntype=kind,
        trntype_detailed="SELL" if kind == "SELLOTHER" else "BUY",
        security_id="SYNTHETIC_PLAN_ID",
        amount=Decimal("100") if kind == "SELLOTHER" else Decimal("-100"),
    )
    line.security_id_type = "OTHER"
    line.security_type = "OTHER"
    setattr(line, "security_name", name)
    line.units = Decimal("-4") if kind == "SELLOTHER" else Decimal("4")
    line.unit_price = Decimal("25")
    return line


def document(lines):
    statement = Statement(account_id="SYNTHETIC", currency="USD")
    statement.broker_id = "SYNTHETIC"
    statement.start_date = statement.end_date = datetime(2040, 1, 2)
    statement.invest_lines = lines
    xml = OfxWriter(statement).toxml()
    return ElementTree.fromstring(xml[xml.index("<OFX>") :])


@pytest.mark.parametrize(
    "kind,inner,detail",
    [("BUYOTHER", "INVBUY", "BUYTYPE"), ("SELLOTHER", "INVSELL", "SELLTYPE")],
)
def test_other_trades_use_named_other_security(kind, inner, detail):
    line = investment(kind)
    line.assert_valid()
    root = document([line])
    assert root.findtext(f".//{kind}/{inner}/SECID/UNIQUEIDTYPE") == "OTHER"
    assert root.findtext(f".//{kind}/{detail}") == line.trntype_detailed
    assert root.findtext(".//OTHERINFO/SECINFO/SECNAME") == "Synthetic plan fund"
    assert root.find(".//TICKER") is None
    assert root.find(".//STOCKINFO") is None


def test_security_name_is_separate_from_identifier_for_existing_types():
    line = investment("BUYSTOCK")
    line.security_type, line.security_id_type = "STOCK", "TICKER"
    root = document([line])
    assert root.findtext(".//SECINFO/SECNAME") == "Synthetic plan fund"
    assert root.findtext(".//SECINFO/TICKER") == "SYNTHETIC_PLAN_ID"


@pytest.mark.parametrize("name", ["", " ", "x" * 121, 123])
def test_invalid_security_names_fail(name):
    line = investment("BUYSTOCK", name)
    line.security_type = "STOCK"
    with pytest.raises(ValidationError):
        line.assert_valid()


def test_conflicting_nonempty_security_names_are_rejected():
    first, second = investment("BUYSTOCK"), investment("BUYSTOCK", "Different fund")
    first.security_type = second.security_type = "STOCK"
    second.id = "synthetic-second"
    with pytest.raises(ValidationError):
        document([first, second])


def test_missing_security_name_can_be_filled_without_mutating_transactions():
    first, second = investment("BUYSTOCK", None), investment("BUYSTOCK")
    first.security_type = second.security_type = "STOCK"
    second.id = "synthetic-second"
    root = document([first, second])
    assert root.findtext(".//SECINFO/SECNAME") == "Synthetic plan fund"
    assert getattr(first, "security_name") is None
    assert len(root.findall(".//STOCKINFO")) == 1
