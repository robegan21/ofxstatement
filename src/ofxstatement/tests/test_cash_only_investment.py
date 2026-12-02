"""Cash-only investment files must not contain an empty security aggregate."""

from datetime import datetime
from decimal import Decimal
from xml.etree import ElementTree

import pytest

from ofxstatement.ofx import OfxWriter
from ofxstatement.statement import InvestStatementLine, Statement


@pytest.mark.parametrize("pretty", [False, True])
@pytest.mark.parametrize("amount", ["0", "-2.50"])
def test_cash_only_investment_omits_security_list(pretty: bool, amount: str) -> None:
    line = InvestStatementLine(
        id="synthetic-cash",
        date=datetime(2040, 1, 2),
        trntype="INVBANKTRAN",
        amount=Decimal(amount),
    )
    line.trntype_detailed = "OTHER"
    statement = Statement(account_id="SYNTHETIC", currency="USD")
    statement.broker_id = "SYNTHETIC"
    statement.start_date = statement.end_date = line.date
    statement.invest_lines = [line]
    xml = OfxWriter(statement).toxml(pretty=pretty)
    root = ElementTree.fromstring(xml[xml.index("<OFX>") :])
    assert root.find("SECLISTMSGSRSV1") is None
    assert root.find(".//SECLIST") is None
    assert root.findtext(".//INVBANKTRAN/STMTTRN/TRNAMT") == format(
        Decimal(amount), ".2f"
    )
