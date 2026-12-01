from unittest import TestCase
import xml.dom.minidom
from decimal import Decimal

from datetime import datetime, timezone, timedelta

from ofxstatement.statement import Statement, StatementLine, BankAccount, Currency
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
            <DTSERVER>20120303000000</DTSERVER>
            <LANGUAGE>ENG</LANGUAGE>
        </SONRS>
    </SIGNONMSGSRSV1>
    <BANKMSGSRSV1>
        <STMTTRNRS>
            <TRNUID>0</TRNUID>
            <STATUS>
                <CODE>0</CODE>
                <SEVERITY>INFO</SEVERITY>
            </STATUS>
            <STMTRS>
                <CURDEF>LTL</CURDEF>
                <BANKACCTFROM>
                    <BANKID>BID</BANKID>
                    <BRANCHID>BRID</BRANCHID>
                    <ACCTID>ACCID</ACCTID>
                    <ACCTTYPE>CHECKING</ACCTTYPE>
                </BANKACCTFROM>
                <BANKTRANLIST>
                    <DTSTART/>
                    <DTEND/>
                    <STMTTRN>
                        <TRNTYPE>CHECK</TRNTYPE>
                        <DTPOSTED>20120212013025.200[-2.5]</DTPOSTED>
                        <TRNAMT>15.40</TRNAMT>
                        <FITID>1</FITID>
                        <MEMO>Sample 1</MEMO>
                    </STMTTRN>
                    <STMTTRN>
                        <TRNTYPE>CHECK</TRNTYPE>
                        <DTPOSTED>20120212104000</DTPOSTED>
                        <TRNAMT>25.00</TRNAMT>
                        <FITID>2</FITID>
                        <BANKACCTTO>
                            <BANKID>SNORAS</BANKID>
                            <BRANCHID>VNO</BRANCHID>
                            <ACCTID>LT1232</ACCTID>
                            <ACCTTYPE>CHECKING</ACCTTYPE>
                        </BANKACCTTO>
                        <MEMO>Sample 2</MEMO>
                        <CURRENCY>
                            <CURSYM>USD</CURSYM>
                        </CURRENCY>
                        <ORIGCURRENCY>
                            <CURSYM>EUR</CURSYM>
                            <CURRATE>3.4543</CURRATE>
                        </ORIGCURRENCY>
                    </STMTTRN>
                </BANKTRANLIST>
                <LEDGERBAL>
                    <BALAMT/>
                    <DTASOF/>
                </LEDGERBAL>
            </STMTRS>
        </STMTTRNRS>
    </BANKMSGSRSV1>
</OFX>
"""


def prettyPrint(xmlstr: str) -> str:
    headers, sep, payload = xmlstr.partition("\r\n\r\n")
    dom = xml.dom.minidom.parseString(payload)
    pretty_payload = dom.toprettyxml(indent="    ", newl="\r\n").replace(
        '<?xml version="1.0" ?>\r\n', ""
    )
    return headers + sep + pretty_payload


class OfxWriterTest(TestCase):
    def test_balance_date_is_independent_of_statement_period(self) -> None:
        statement = Statement()
        statement.end_date = datetime(2026, 2, 1)
        statement.balance_date = datetime(2026, 2, 5)
        statement.lines.append(
            StatementLine("1", datetime(2026, 1, 31), amount=Decimal("1"))
        )
        xml = ofx.OfxWriter(statement).toxml()
        self.assertIn("<DTEND>20260201</DTEND>", xml)
        self.assertIn("<DTASOF>20260205000000</DTASOF>", xml)

    def test_rejects_nonfinite_amounts(self) -> None:
        for amount in ["NaN", "sNaN", "Infinity", "-Infinity"]:
            with self.subTest(amount=amount), self.assertRaises(ValidationError):
                statement = Statement()
                statement.lines.append(StatementLine("1", amount=Decimal(amount)))
                ofx.OfxWriter(statement).toxml()

    def test_rejects_invalid_xml_text_in_both_output_modes(self) -> None:
        for invalid in ["\x00", "\x01", "\ud800", "\ufffe"]:
            for pretty in [False, True]:
                with self.subTest(invalid=repr(invalid), pretty=pretty):
                    statement = Statement()
                    statement.lines.append(StatementLine("1", memo=invalid))
                    with self.assertRaises(ValidationError):
                        ofx.OfxWriter(statement).toxml(pretty=pretty)

    def test_escapes_xml_text_without_rejecting_valid_whitespace(self) -> None:
        statement = Statement()
        statement.lines.append(StatementLine("1", memo="<injected>&\t\n\r"))
        xml = ofx.OfxWriter(statement).toxml()
        self.assertIn("&lt;injected&gt;&amp;", xml)
        self.assertNotIn("<injected>", xml)

    def test_ofxWriter(self) -> None:
        # Create sample statement:
        statement = Statement(
            bank_id="BID", branch_id="BRID", account_id="ACCID", currency="LTL"
        )
        statement.lines.append(
            StatementLine(
                "1",
                datetime(
                    2012, 2, 12, 1, 30, 25, 200950, timezone(timedelta(hours=-2.5))
                ),
                "Sample 1",
                Decimal("15.4"),
            )
        )
        line = StatementLine(
            "2", datetime(2012, 2, 12, 10, 40, 0), "Sample 2", Decimal("25.0")
        )
        line.payee = ""
        line.bank_account_to = BankAccount("SNORAS", "LT1232")
        line.bank_account_to.branch_id = "VNO"
        line.currency = Currency("USD")
        line.orig_currency = Currency("EUR", Decimal("3.4543"))
        statement.lines.append(line)

        # Create writer:
        writer = ofx.OfxWriter(statement)

        # Set the generation time so it is always predictable
        writer.genTime = datetime(2012, 3, 3, 0, 0, 0)

        assert prettyPrint(writer.toxml()) == SIMPLE_OFX.lstrip().replace("\n", "\r\n")

    def test_ofxWriter_pretty(self) -> None:
        # GIVEN
        statement = Statement("BID", "ACCID", "LTL")
        writer = ofx.OfxWriter(statement)
        writer.genTime = datetime(2021, 9, 3, 0, 0, 0)

        # WHEN
        xml = writer.toxml(pretty=True)

        # THEN
        expected = [
            "OFXHEADER:100",
            "DATA:OFXSGML",
            "VERSION:102",
            "SECURITY:NONE",
            "ENCODING:UNICODE",
            "CHARSET:NONE",
            "COMPRESSION:NONE",
            "OLDFILEUID:NONE",
            "NEWFILEUID:NONE",
            "",
            "<OFX>",
            "  <SIGNONMSGSRSV1>",
            "    <SONRS>",
            "      <STATUS>",
            "        <CODE>0</CODE>",
            "        <SEVERITY>INFO</SEVERITY>",
            "      </STATUS>",
            "      <DTSERVER>20210903000000</DTSERVER>",
            "      <LANGUAGE>ENG</LANGUAGE>",
            "    </SONRS>",
            "  </SIGNONMSGSRSV1>",
            "</OFX>",
            "",
        ]

        assert xml.split("\r\n") == expected
