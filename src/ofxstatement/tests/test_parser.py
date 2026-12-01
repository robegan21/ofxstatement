import io
from textwrap import dedent
from unittest import TestCase
from decimal import Decimal
from datetime import datetime
from typing import Iterable, Optional

from ofxstatement.parser import CsvStatementParser, StatementParser
from ofxstatement.statement import StatementLine, InvestStatementLine


class InvestmentParserTest(TestCase):
    def test_separate_bank_and_investment_hooks(self) -> None:
        class MixedParser(StatementParser[str]):
            def split_records(self) -> Iterable[str]:
                return ["bank", "investment", "skip"]

            def parse_record(self, line: str) -> Optional[StatementLine]:
                if line == "bank":
                    return StatementLine(
                        "bank", datetime(2026, 1, 1), amount=Decimal("1")
                    )
                return None

            def parse_invest_record(self, line: str) -> Optional[InvestStatementLine]:
                if line == "investment":
                    return InvestStatementLine(
                        "investment",
                        datetime(2026, 1, 1),
                        trntype="INVBANKTRAN",
                        trntype_detailed="INT",
                        amount=Decimal("1"),
                    )
                return None

        parser = MixedParser()
        statement = parser.parse()
        self.assertEqual([line.id for line in statement.lines], ["bank"])
        self.assertEqual([line.id for line in statement.invest_lines], ["investment"])
        self.assertEqual(parser.cur_record, 3)

    def test_investment_only_parser_can_reuse_generic_parse(self) -> None:
        class InvestParser(StatementParser[str]):
            def split_records(self) -> Iterable[str]:
                return ["investment"]

            def parse_invest_record(self, line: str) -> Optional[InvestStatementLine]:
                return InvestStatementLine(
                    "1",
                    datetime(2026, 1, 1),
                    trntype="INVBANKTRAN",
                    trntype_detailed="INT",
                    amount=Decimal("1"),
                )

        statement = InvestParser().parse()
        self.assertEqual(len(statement.invest_lines), 1)
        self.assertFalse(statement.lines)


class AmountParserTest(TestCase):
    def test_legacy_decimal_behavior_is_unchanged(self) -> None:
        parser = StatementParser[str]()
        self.assertEqual(parser.parse_decimal("1 234,56"), Decimal("1234.56"))
        self.assertEqual(parser.parse_decimal("1,234"), Decimal("1.234"))
        self.assertEqual(parser.parse_float("1 234,56"), Decimal("1234.56"))

    def test_explicit_amount_formats(self) -> None:
        parser = StatementParser[str]()
        for value, decimal, grouping, expected in [
            ("1,234", ".", ",", "1234"),
            ("-1,234.56", ".", ",", "-1234.56"),
            ("1.234,56", ",", ".", "1234.56"),
            ("1 234,56", ",", " ", "1234.56"),
            ("1\u202f234,56", ",", "\u202f", "1234.56"),
            ("1'234.56", ".", "'", "1234.56"),
            ("1234.5600", ".", None, "1234.5600"),
            (" +.50 ", ".", None, "0.50"),
            ("0", ".", None, "0"),
        ]:
            with self.subTest(value=value):
                self.assertEqual(
                    parser.parse_amount(
                        value, decimal_separator=decimal, thousands_separator=grouping
                    ),
                    Decimal(expected),
                )

    def test_amount_rejects_invalid_or_ambiguous_formats(self) -> None:
        parser = StatementParser[str]()
        for value in ["1,234", "NaN", "Infinity", "1e3", "$12.00", "(12.00)", "", "."]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                parser.parse_amount(value)
        for value in ["12,34.56", "1,23,456", "1.234,56", "1,,234"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                parser.parse_amount(value, thousands_separator=",")

    def test_amount_rejects_invalid_separator_configuration(self) -> None:
        parser = StatementParser[str]()
        for decimal, grouping in [
            ("", None),
            (" ", None),
            ("1", None),
            (".", "."),
            (".", ""),
            (".", "+"),
        ]:
            with (
                self.subTest(decimal=decimal, grouping=grouping),
                self.assertRaises(ValueError),
            ):
                parser.parse_amount(
                    "12", decimal_separator=decimal, thousands_separator=grouping
                )

    def test_plugin_can_opt_in_without_changing_csv_mapping(self) -> None:
        class USParser(CsvStatementParser):
            mappings = {"date": 0, "amount": 1, "id": 2}

            def parse_decimal(self, value: str) -> Decimal:
                return self.parse_amount(value, thousands_separator=",")

        parser = USParser(io.StringIO('2026-01-01,"1,234",txn1\n'))
        self.assertEqual(parser.parse().lines[0].amount, Decimal("1234"))


class CsvStatementParserTest(TestCase):
    def test_simple_csv_parser(self) -> None:
        # Test generic CsvStatementParser

        # Lets define some sample csv to parse and write it to file-like object
        csv = dedent("""
            "2012-01-18","Microsoft","Windows XP",243.32,"1001"
            "2012-02-14","Google","Adwords",23.54,"1002"
            """)
        f = io.StringIO(csv)

        # Create and configure csv parser:
        parser = CsvStatementParser(f)
        parser.mappings = {"date": 0, "payee": 1, "memo": 2, "amount": 3, "id": 4}

        # And parse csv:
        statement = parser.parse()
        self.assertEqual(len(statement.lines), 2)
        self.assertEqual(statement.lines[0].amount, Decimal("243.32"))
        self.assertEqual(statement.lines[1].payee, "Google")
