"""Zero-value bank entries can carry notes without inventing a cash movement."""

from datetime import datetime
from decimal import Decimal
from xml.etree import ElementTree

import pytest

from ofxstatement.exceptions import ValidationError
from ofxstatement.ofx import OfxWriter
from ofxstatement.statement import InvestStatementLine, Statement


@pytest.mark.parametrize("amount", ["-2.50", "0", "2.50"])
def test_investment_bank_entries_preserve_signed_and_zero_amounts(amount: str) -> None:
    line = InvestStatementLine(
        id="synthetic-note",
        date=datetime(2040, 1, 2),
        memo="SYNTHETIC REVIEW: manual adjustment needed",
        trntype="INVBANKTRAN",
        amount=Decimal(amount),
    )
    line.trntype_detailed = "OTHER"
    line.assert_valid()
    statement = Statement(account_id="SYNTHETIC", currency="USD")
    statement.broker_id = "SYNTHETIC"
    statement.start_date = statement.end_date = line.date
    statement.invest_lines = [line]
    xml = OfxWriter(statement).toxml()
    root = ElementTree.fromstring(xml[xml.index("<OFX>") :])
    bank = root.find(".//INVBANKTRAN/STMTTRN")
    assert bank is not None
    assert bank.findtext("TRNAMT") == format(Decimal(amount), ".2f")
    assert bank.findtext("MEMO") == line.memo
    assert bank.findtext("FITID") == line.id
    assert bank.findtext("TRNTYPE") == "OTHER"


def test_investment_bank_entries_still_require_an_amount() -> None:
    line = InvestStatementLine(
        id="synthetic-note",
        date=datetime(2040, 1, 2),
        trntype="INVBANKTRAN",
    )
    line.trntype_detailed = "OTHER"
    with pytest.raises(ValidationError):
        line.assert_valid()
