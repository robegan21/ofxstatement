from unittest import TestCase
import xml.dom.minidom
from xml.etree import ElementTree as ET
from decimal import Decimal

from datetime import datetime

from ofxstatement.statement import Statement, InvestStatementLine
from ofxstatement import ofx
from ofxstatement.exceptions import ValidationError

SIMPLE_OFX = """
OFXHEADER:100
DATA:OFXSGML
VERSION:102
SECURITY:NONE
ENCODING:UNICODE
CHARSET:NONE
COMPRESSION:NONE
OLDFILEUID:NONE
NEWFILEUID:NONE

<OFX>
    <SIGNONMSGSRSV1>
        <SONRS>
            <STATUS>
                <CODE>0</CODE>
                <SEVERITY>INFO</SEVERITY>
            </STATUS>
            <DTSERVER>20210501000000</DTSERVER>
            <LANGUAGE>ENG</LANGUAGE>
        </SONRS>
    </SIGNONMSGSRSV1>
    <INVSTMTMSGSRSV1>
        <INVSTMTTRNRS>
            <TRNUID>0</TRNUID>
            <STATUS>
                <CODE>0</CODE>
                <SEVERITY>INFO</SEVERITY>
            </STATUS>
            <INVSTMTRS>
                <DTASOF>20210501000000</DTASOF>
                <CURDEF>LTL</CURDEF>
                <INVACCTFROM>
                    <BROKERID>BROKERID</BROKERID>
                    <ACCTID>ACCID</ACCTID>
                </INVACCTFROM>
                <INVTRANLIST>
                    <DTSTART/>
                    <DTEND>20210501</DTEND>
                    <BUYSTOCK>
                        <INVBUY>
                            <INVTRAN>
                                <FITID>3</FITID>
                                <DTTRADE>20210101</DTTRADE>
                                <MEMO>Sample 3</MEMO>
                            </INVTRAN>
                            <SECID>
                                <UNIQUEID>AAPL</UNIQUEID>
                                <UNIQUEIDTYPE>TICKER</UNIQUEIDTYPE>
                            </SECID>
                            <UNITS>3.00000</UNITS>
                            <UNITPRICE>138.28000</UNITPRICE>
                            <FEES>1.24000</FEES>
                            <TOTAL>-416.08</TOTAL>
                            <SUBACCTSEC>OTHER</SUBACCTSEC>
                            <SUBACCTFUND>OTHER</SUBACCTFUND>
                        </INVBUY>
                        <BUYTYPE>BUY</BUYTYPE>
                    </BUYSTOCK>
                    <SELLSTOCK>
                        <INVSELL>
                            <INVTRAN>
                                <FITID>4</FITID>
                                <DTTRADE>20210101</DTTRADE>
                                <MEMO>Sample 4</MEMO>
                            </INVTRAN>
                            <SECID>
                                <UNIQUEID>MSFT</UNIQUEID>
                                <UNIQUEIDTYPE>TICKER</UNIQUEIDTYPE>
                            </SECID>
                            <UNITS>-5.00000</UNITS>
                            <UNITPRICE>225.63000</UNITPRICE>
                            <FEES>0.28000</FEES>
                            <TOTAL>1127.87</TOTAL>
                            <SUBACCTSEC>OTHER</SUBACCTSEC>
                            <SUBACCTFUND>OTHER</SUBACCTFUND>
                        </INVSELL>
                        <SELLTYPE>SELL</SELLTYPE>
                    </SELLSTOCK>
                    <INCOME>
                        <INVTRAN>
                            <FITID>5</FITID>
                            <DTTRADE>20210101</DTTRADE>
                            <MEMO>Sample 5</MEMO>
                        </INVTRAN>
                        <SECID>
                            <UNIQUEID>MSFT</UNIQUEID>
                            <UNIQUEIDTYPE>TICKER</UNIQUEIDTYPE>
                        </SECID>
                        <INCOMETYPE>DIV</INCOMETYPE>
                        <TOTAL>0.79</TOTAL>
                        <SUBACCTSEC>OTHER</SUBACCTSEC>
                        <SUBACCTFUND>OTHER</SUBACCTFUND>
                        <WITHHOLDING>0.50000</WITHHOLDING>
                    </INCOME>
                    <TRANSFER>
                        <INVTRAN>
                            <FITID>7</FITID>
                            <DTTRADE>20210103</DTTRADE>
                            <MEMO>Journaled Shares</MEMO>
                        </INVTRAN>
                        <SECID>
                            <UNIQUEID>MSFT</UNIQUEID>
                            <UNIQUEIDTYPE>TICKER</UNIQUEIDTYPE>
                        </SECID>
                        <SUBACCTSEC>OTHER</SUBACCTSEC>
                        <UNITS>4.00000</UNITS>
                        <TFERACTION>IN</TFERACTION>
                        <UNITPRICE>225.63000</UNITPRICE>
                    </TRANSFER>
                    <INVEXPENSE>
                        <INVTRAN>
                            <FITID>8</FITID>
                            <DTTRADE>20250101</DTTRADE>
                            <MEMO>NRA Tax Adj</MEMO>
                        </INVTRAN>
                        <SECID>
                            <UNIQUEID>AAPL</UNIQUEID>
                            <UNIQUEIDTYPE>TICKER</UNIQUEIDTYPE>
                        </SECID>
                        <TOTAL>-0.29</TOTAL>
                        <SUBACCTSEC>OTHER</SUBACCTSEC>
                        <SUBACCTFUND>OTHER</SUBACCTFUND>
                    </INVEXPENSE>
                    <INVBANKTRAN>
                        <STMTTRN>
                            <TRNTYPE>INT</TRNTYPE>
                            <DTPOSTED>20210102</DTPOSTED>
                            <TRNAMT>0.45</TRNAMT>
                            <FITID>6</FITID>
                            <MEMO>Bank Interest</MEMO>
                        </STMTTRN>
                        <SUBACCTFUND>OTHER</SUBACCTFUND>
                    </INVBANKTRAN>
                </INVTRANLIST>
            </INVSTMTRS>
        </INVSTMTTRNRS>
    </INVSTMTMSGSRSV1>
    <SECLISTMSGSRSV1>
        <SECLIST>
            <STOCKINFO>
                <SECINFO>
                    <SECID>
                        <UNIQUEID>AAPL</UNIQUEID>
                        <UNIQUEIDTYPE>TICKER</UNIQUEIDTYPE>
                    </SECID>
                    <SECNAME>AAPL</SECNAME>
                    <TICKER>AAPL</TICKER>
                </SECINFO>
            </STOCKINFO>
            <STOCKINFO>
                <SECINFO>
                    <SECID>
                        <UNIQUEID>MSFT</UNIQUEID>
                        <UNIQUEIDTYPE>TICKER</UNIQUEIDTYPE>
                    </SECID>
                    <SECNAME>MSFT</SECNAME>
                    <TICKER>MSFT</TICKER>
                </SECINFO>
            </STOCKINFO>
        </SECLIST>
    </SECLISTMSGSRSV1>
</OFX>
"""


def prettyPrint(xmlstr: str) -> str:
    headers, sep, payload = xmlstr.partition("\r\n\r\n")
    dom = xml.dom.minidom.parseString(payload)
    pretty_payload = dom.toprettyxml(indent="    ", newl="\r\n").replace(
        '<?xml version="1.0" ?>\r\n', ""
    )
    return headers + sep + pretty_payload


class OfxInvestLinesWriterTest(TestCase):
    def test_investment_cash_movements_follow_security_transactions(self) -> None:
        statement = Statement("bank", "account", "USD")
        for id, kind in [
            ("cash-1", "INVBANKTRAN"),
            ("stock-1", "BUYSTOCK"),
            ("cash-2", "INVBANKTRAN"),
            ("stock-2", "BUYSTOCK"),
        ]:
            line = InvestStatementLine(
                id,
                datetime(2026, 1, 1),
                trntype=kind,
                trntype_detailed="CREDIT" if kind == "INVBANKTRAN" else "BUY",
                security_id=None if kind == "INVBANKTRAN" else "SYNTH",
                amount=Decimal("1"),
            )
            line.units, line.unit_price = Decimal("1"), Decimal("1")
            statement.invest_lines.append(line)
        root = ET.fromstring(ofx.OfxWriter(statement).toxml().split("\r\n\r\n", 1)[1])
        self.assertEqual(
            [node.text for node in root.findall(".//FITID")],
            ["stock-1", "stock-2", "cash-1", "cash-2"],
        )
        self.assertEqual(
            [line.id for line in statement.invest_lines],
            ["cash-1", "stock-1", "cash-2", "stock-2"],
        )

    def test_investment_balances_require_all_mandatory_values(self) -> None:
        for cash, margin, short in [
            (None, None, None),
            ("10", None, None),
            ("10", "0", None),
            (None, "0", "0"),
        ]:
            with self.subTest(cash=cash, margin=margin, short=short):
                statement = Statement("bank", "account", "USD")
                statement.end_balance = None if cash is None else Decimal(cash)
                statement.margin_balance = None if margin is None else Decimal(margin)
                statement.short_balance = None if short is None else Decimal(short)
                statement.invest_lines.append(
                    InvestStatementLine(
                        "1",
                        datetime(2026, 1, 1),
                        trntype="INVBANKTRAN",
                        trntype_detailed="CREDIT",
                        amount=Decimal("1"),
                    )
                )
                root = ET.fromstring(
                    ofx.OfxWriter(statement).toxml().split("\r\n\r\n", 1)[1]
                )
                self.assertIsNone(root.find(".//INVBAL"))

    def test_complete_investment_balances_preserve_signed_values(self) -> None:
        statement = Statement("bank", "account", "USD")
        statement.end_balance = Decimal("10.25")
        statement.margin_balance = Decimal("-5.50")
        statement.short_balance = Decimal("0")
        statement.invest_lines.append(
            InvestStatementLine(
                "1",
                datetime(2026, 1, 1),
                trntype="INVBANKTRAN",
                trntype_detailed="CREDIT",
                amount=Decimal("1"),
            )
        )
        root = ET.fromstring(ofx.OfxWriter(statement).toxml().split("\r\n\r\n", 1)[1])
        balance = root.find(".//INVBAL")
        assert balance is not None
        self.assertEqual(
            [(node.tag, node.text) for node in balance],
            [
                ("AVAILCASH", "10.25"),
                ("MARGINBALANCE", "-5.50"),
                ("SHORTBALANCE", "0.00"),
            ],
        )

    def test_investment_elements_follow_ofx_order(self) -> None:
        # OFX 1.6 DTD: INVBUY/INVSELL precede BUYTYPE/SELLTYPE;
        # units and price precede fees, total and subaccounts.
        for kind, detail, tags, inner in [
            ("BUYSTOCK", "BUY", ["INVBUY", "BUYTYPE"], "INVBUY"),
            ("BUYMF", "BUY", ["INVBUY", "BUYTYPE"], "INVBUY"),
            ("SELLSTOCK", "SELL", ["INVSELL", "SELLTYPE"], "INVSELL"),
            ("SELLMF", "SELL", ["INVSELL", "SELLTYPE"], "INVSELL"),
            ("BUYDEBT", None, ["INVBUY"], "INVBUY"),
            ("SELLDEBT", None, ["INVSELL"], "INVSELL"),
            (
                "INCOME",
                "DIV",
                [
                    "INVTRAN",
                    "SECID",
                    "INCOMETYPE",
                    "TOTAL",
                    "SUBACCTSEC",
                    "SUBACCTFUND",
                    "WITHHOLDING",
                ],
                None,
            ),
            (
                "INVEXPENSE",
                None,
                ["INVTRAN", "SECID", "TOTAL", "SUBACCTSEC", "SUBACCTFUND"],
                None,
            ),
            (
                "TRANSFER",
                "IN",
                ["INVTRAN", "SECID", "SUBACCTSEC", "UNITS", "TFERACTION", "UNITPRICE"],
                None,
            ),
        ]:
            with self.subTest(kind=kind):
                statement = Statement("bank", "account", "USD")
                line = InvestStatementLine(
                    "stable-id",
                    datetime(2026, 1, 1),
                    trntype=kind,
                    trntype_detailed=detail,
                    security_id="SYNTH",
                    amount=None if kind == "TRANSFER" else Decimal("10"),
                )
                if inner or kind == "TRANSFER":
                    line.units, line.unit_price = Decimal("1"), Decimal("10")
                if inner or kind == "INCOME":
                    line.fees = Decimal("0.25")
                statement.invest_lines.append(line)
                root = ET.fromstring(
                    ofx.OfxWriter(statement).toxml().split("\r\n\r\n", 1)[1]
                )
                transaction = root.find(".//INVTRANLIST/" + kind)
                assert transaction is not None
                self.assertEqual([child.tag for child in transaction], tags)
                if inner:
                    envelope = transaction.find(inner)
                    assert envelope is not None
                    self.assertEqual(
                        [child.tag for child in envelope],
                        [
                            "INVTRAN",
                            "SECID",
                            "UNITS",
                            "UNITPRICE",
                            "FEES",
                            "TOTAL",
                            "SUBACCTSEC",
                            "SUBACCTFUND",
                        ],
                    )
                self.assertEqual(root.findtext(".//FITID"), "stable-id")
                self.assertEqual(
                    [child.tag for child in root],
                    ["SIGNONMSGSRSV1", "INVSTMTMSGSRSV1", "SECLISTMSGSRSV1"],
                )

    def test_investment_balance_date_is_independent_of_period(self) -> None:
        statement = Statement()
        statement.end_date = datetime(2026, 2, 1)
        statement.balance_date = datetime(2026, 2, 5)
        statement.invest_lines.append(
            InvestStatementLine(
                "1",
                datetime(2026, 1, 31),
                trntype="INVBANKTRAN",
                trntype_detailed="INT",
                amount=Decimal("1"),
            )
        )
        xml = ofx.OfxWriter(statement).toxml()
        self.assertIn("<DTEND>20260201</DTEND>", xml)
        self.assertEqual(xml.count("<DTASOF>20260205000000</DTASOF>"), 1)

    def test_cusip_does_not_imply_debt(self) -> None:
        statement = Statement("bank", "account", "USD")
        line = InvestStatementLine(
            "1",
            datetime(2026, 1, 1),
            trntype="BUYSTOCK",
            trntype_detailed="BUY",
            security_id="123456ABC",
            amount=Decimal("-10"),
            security_id_type="CUSIP",
        )
        line.units = Decimal("1")
        line.unit_price = Decimal("10")
        line.assert_valid()
        statement.invest_lines.append(line)
        xml = ofx.OfxWriter(statement).toxml()
        self.assertIn("<STOCKINFO>", xml)
        self.assertNotIn("<DEBTINFO>", xml)
        self.assertIn("<UNIQUEIDTYPE>CUSIP</UNIQUEIDTYPE>", xml)
        self.assertNotIn("<TICKER>", xml)

    def test_debt_requires_metadata_and_rejects_conflicts(self) -> None:
        statement = Statement("bank", "account", "USD")
        first = InvestStatementLine(security_id="bond", security_type="DEBT")
        statement.invest_lines.append(first)
        with self.assertRaises(ValidationError):
            ofx.OfxWriter(statement).toxml()
        first.par_value = Decimal("1000")
        first.debt_type = "COUPON"
        second = InvestStatementLine(
            security_id="bond",
            security_type="DEBT",
            par_value=Decimal("100"),
            debt_type="ZERO",
        )
        statement.invest_lines.append(second)
        with self.assertRaisesRegex(ValidationError, "Conflicting"):
            ofx.OfxWriter(statement).toxml()

    def test_ofxWriter(self) -> None:
        # Create sample statement:
        statement = Statement("BID", "ACCID", "LTL")
        statement.broker_id = "BROKERID"
        statement.end_date = datetime(2021, 5, 1)

        invest_line = InvestStatementLine(
            "3",
            datetime(2021, 1, 1),
            "Sample 3",
            "BUYSTOCK",
            "BUY",
            "AAPL",
            Decimal("-416.08"),
        )
        invest_line.units = Decimal("3")
        invest_line.unit_price = Decimal("138.28")
        invest_line.fees = Decimal("1.24")
        invest_line.assert_valid()
        statement.invest_lines.append(invest_line)

        invest_line = InvestStatementLine(
            "4",
            datetime(2021, 1, 1),
            "Sample 4",
            "SELLSTOCK",
            "SELL",
            "MSFT",
            Decimal("1127.87"),
        )
        invest_line.units = Decimal("-5")
        invest_line.unit_price = Decimal("225.63")
        invest_line.fees = Decimal("0.28")
        invest_line.assert_valid()
        statement.invest_lines.append(invest_line)

        invest_line = InvestStatementLine(
            "5",
            datetime(2021, 1, 1),
            "Sample 5",
            "INCOME",
            "DIV",
            "MSFT",
            Decimal("0.79"),
        )
        invest_line.fees = Decimal("0.5")
        invest_line.assert_valid()
        statement.invest_lines.append(invest_line)

        invest_line = InvestStatementLine(
            "6", datetime(2021, 1, 2), "Bank Interest", "INVBANKTRAN", "INT"
        )
        invest_line.amount = Decimal("0.45")
        invest_line.assert_valid()
        statement.invest_lines.append(invest_line)

        invest_line = InvestStatementLine(
            "7", datetime(2021, 1, 3), "Journaled Shares", "TRANSFER", "IN"
        )
        invest_line.security_id = "MSFT"
        invest_line.units = Decimal("4")
        invest_line.unit_price = Decimal("225.63")
        invest_line.assert_valid()
        statement.invest_lines.append(invest_line)

        invest_line = InvestStatementLine(
            "8",
            datetime(2025, 1, 1),
            "NRA Tax Adj",
            "INVEXPENSE",
            None,
            "AAPL",
            Decimal("-0.29"),
        )
        invest_line.assert_valid()
        statement.invest_lines.append(invest_line)

        # Create writer:
        writer = ofx.OfxWriter(statement)

        # Set the generation time so it is always predictable
        writer.genTime = datetime(2021, 5, 1, 0, 0, 0)

        assert prettyPrint(writer.toxml()) == SIMPLE_OFX.lstrip().replace("\n", "\r\n")

    def test_cusip_writes_debtinfo_and_cusip_type(self) -> None:
        statement = Statement("BID", "ACCID", "USD")
        statement.broker_id = "BROKERID"
        statement.end_date = datetime(2024, 1, 1)

        cusip_line = InvestStatementLine(
            "1",
            datetime(2023, 12, 15),
            "Bond purchase",
            "BUYDEBT",
            None,
            "123456ABC",
            Decimal("-1000"),
            security_id_type="CUSIP",
            security_type="DEBT",
            par_value=Decimal("1000"),
            debt_type="COUPON",
        )
        cusip_line.units = Decimal("10")
        cusip_line.unit_price = Decimal("100")
        cusip_line.assert_valid()
        statement.invest_lines.append(cusip_line)

        stock_line = InvestStatementLine(
            "2",
            datetime(2023, 12, 20),
            "Stock purchase",
            "BUYSTOCK",
            "BUY",
            "ABCDEFGHI",
            Decimal("-200"),
        )
        stock_line.units = Decimal("1")
        stock_line.unit_price = Decimal("200")
        stock_line.assert_valid()
        statement.invest_lines.append(stock_line)

        writer = ofx.OfxWriter(statement)
        writer.genTime = datetime(2024, 1, 1, 0, 0, 0)

        _, _, payload = writer.toxml().partition("\r\n\r\n")
        dom = xml.dom.minidom.parseString(payload)

        def get_text(node, tag_name: str) -> str:
            elems = node.getElementsByTagName(tag_name)
            return (
                elems[0].firstChild.nodeValue if elems and elems[0].firstChild else ""
            )

        # Security list should wrap CUSIP in DEBTINFO with UNIQUEIDTYPE CUSIP
        debt_infos = dom.getElementsByTagName("DEBTINFO")
        assert len(debt_infos) == 1
        assert get_text(debt_infos[0], "UNIQUEID") == "123456ABC"
        assert get_text(debt_infos[0], "UNIQUEIDTYPE") == "CUSIP"
        assert not debt_infos[0].getElementsByTagName("TICKER")

        stock_infos = dom.getElementsByTagName("STOCKINFO")
        assert len(stock_infos) == 1
        assert get_text(stock_infos[0], "UNIQUEID") == "ABCDEFGHI"
        assert get_text(stock_infos[0], "UNIQUEIDTYPE") == "TICKER"
        assert get_text(stock_infos[0], "TICKER") == "ABCDEFGHI"

        # Transaction SECID blocks should also carry the correct id type
        secid_nodes = dom.getElementsByTagName("SECID")
        secids = {
            get_text(node, "UNIQUEID"): get_text(node, "UNIQUEIDTYPE")
            for node in secid_nodes
        }
        assert secids["123456ABC"] == "CUSIP"
        assert secids["ABCDEFGHI"] == "TICKER"
