from typing import Set
import unittest
import subprocess
import sys
from textwrap import dedent
from datetime import datetime
from decimal import Decimal

from ofxstatement import statement
from ofxstatement.exceptions import ValidationError


class StatementTests(unittest.TestCase):
    def test_reconciliation_rejects_nonfinite_values_before_arithmetic(self) -> None:
        for value in ["NaN", "sNaN", "Infinity"]:
            for field in [
                "start_balance",
                "end_balance",
                "margin_balance",
                "short_balance",
            ]:
                with self.subTest(value=value, field=field):
                    stmt = statement.Statement()
                    stmt.start_balance = stmt.end_balance = Decimal("0")
                    setattr(stmt, field, Decimal(value))
                    with self.assertRaisesRegex(ValidationError, "Non-finite"):
                        stmt.assert_valid()
            stmt = statement.Statement()
            stmt.lines = [statement.StatementLine("1", amount=Decimal(value))]
            with self.assertRaisesRegex(ValidationError, "Non-finite"):
                stmt.assert_valid()

    def test_debt_par_value_must_be_finite_and_positive(self) -> None:
        for value in ["NaN", "sNaN", "Infinity", "0", "-1"]:
            with self.subTest(value=value), self.assertRaises(ValidationError):
                statement.InvestStatementLine(
                    security_type="DEBT", par_value=Decimal(value), debt_type="COUPON"
                ).assert_valid_security()

    def test_legacy_transaction_ids_remain_unchanged(self) -> None:
        line = statement.StatementLine(
            date=datetime(2020, 3, 25), memo="123", amount=Decimal("12.43")
        )
        expected = "7876e9f2fa810e3ed8b2ac42c1295c2725ccaf61"
        self.assertEqual(statement.generate_transaction_id(line), expected)
        self.assertEqual(statement.generate_transaction_id(line, version=1), expected)
        ids: Set[str] = set()
        self.assertEqual(statement.generate_unique_transaction_id(line, ids), expected)
        self.assertEqual(
            statement.generate_unique_transaction_id(line, ids), expected + "1-1"
        )

    def test_versioned_transaction_ids_disambiguate_fields_and_payees(self) -> None:
        first = statement.StatementLine(
            date=datetime(2026, 1, 1), memo="A1", amount=Decimal("23")
        )
        second = statement.StatementLine(
            date=first.date, memo="A", amount=Decimal("123")
        )
        self.assertEqual(
            statement.generate_transaction_id(first),
            statement.generate_transaction_id(second),
        )
        first_id = statement.generate_transaction_id(first, version=2)
        self.assertNotEqual(
            first_id, statement.generate_transaction_id(second, version=2)
        )
        self.assertEqual(first_id, statement.generate_transaction_id(first, version=2))
        first.payee = "Another payee"
        self.assertNotEqual(
            first_id, statement.generate_transaction_id(first, version=2)
        )

    def test_versioned_unique_ids_match_the_supplied_set(self) -> None:
        line = statement.StatementLine(date=datetime(2026, 1, 1))
        ids: Set[str] = set()
        generated = [
            statement.generate_unique_transaction_id(line, ids, version=2)
            for _ in range(3)
        ]
        self.assertEqual(ids, set(generated))
        self.assertTrue(generated[1].endswith("-1"))
        self.assertTrue(generated[2].endswith("-2"))
        with self.assertRaises(ValueError):
            statement.generate_transaction_id(line, version=3)

    def strict_statement(self) -> statement.Statement:
        stmt = statement.Statement("bank", "account", "USD")
        stmt.start_date = stmt.end_date = datetime(2026, 1, 1)
        stmt.lines = [
            statement.StatementLine("1", stmt.start_date, amount=Decimal("1"))
        ]
        return stmt

    def test_strict_validation_detects_incomplete_records_and_duplicates(self) -> None:
        stmt = self.strict_statement()
        statement.validate_statement(stmt)
        stmt.lines.append(
            statement.StatementLine("1", stmt.start_date, amount=Decimal("2"))
        )
        with self.assertRaisesRegex(ValidationError, "Duplicate"):
            statement.validate_statement(stmt)
        stmt.lines.pop()
        stmt.lines[0].date = None
        with self.assertRaisesRegex(ValidationError, "date"):
            statement.validate_statement(stmt)
        stmt.lines[0].date = stmt.start_date
        stmt.lines[0].amount = None
        with self.assertRaisesRegex(ValidationError, "amount"):
            statement.validate_statement(stmt)

    def test_strict_validation_requires_fitid_not_only_check_number(self) -> None:
        stmt = self.strict_statement()
        stmt.lines[0].id = None
        stmt.lines[0].check_no = "check"
        stmt.lines[0].assert_valid()  # Legacy plugins retain their existing contract.
        with self.assertRaisesRegex(ValidationError, "FITID"):
            statement.validate_statement(stmt)

    def test_strict_balance_reconciliation_does_not_allow_large_relative_error(
        self,
    ) -> None:
        stmt = self.strict_statement()
        stmt.lines[0].amount = Decimal("0")
        stmt.start_balance = Decimal("100000000")
        stmt.end_balance = Decimal("100000000.01")
        stmt.assert_valid()  # Preserve the old tolerance outside strict mode.
        with self.assertRaisesRegex(ValidationError, "Exact balance"):
            statement.validate_statement(stmt)
        stmt.end_balance = stmt.start_balance
        statement.validate_statement(stmt)

    def test_strict_balance_reconciliation_checks_empty_bank_statements(self) -> None:
        stmt = self.strict_statement()
        stmt.lines.clear()
        stmt.start_balance = Decimal("100000000")
        stmt.end_balance = Decimal("100000000.01")
        stmt.assert_valid()  # Legacy tolerance remains unchanged.
        with self.assertRaisesRegex(ValidationError, "Exact balance"):
            statement.validate_statement(stmt)
        stmt.end_balance = stmt.start_balance
        statement.validate_statement(stmt)

    def test_strict_bank_reconciliation_does_not_apply_to_investment_only_data(
        self,
    ) -> None:
        stmt = self.strict_statement()
        stmt.lines.clear()
        stmt.invest_lines.append(
            statement.InvestStatementLine(
                "investment",
                stmt.start_date,
                trntype="INVBANKTRAN",
                trntype_detailed="INT",
                amount=Decimal("1"),
            )
        )
        stmt.start_balance = Decimal("100")
        stmt.end_balance = Decimal("101")
        statement.validate_statement(stmt)

    def test_validation_errors_remain_assertion_errors(self) -> None:
        account = statement.BankAccount("bank", "account", "invalid")
        with self.assertRaises(ValidationError) as error:
            account.assert_valid()
        self.assertIsInstance(error.exception, AssertionError)
        self.assertIs(error.exception.obj, account)

    def test_validation_survives_python_optimization(self) -> None:
        code = dedent("""
            from ofxstatement.statement import StatementLine, BankAccount
            from ofxstatement.exceptions import ValidationError
            for obj in (StatementLine(), BankAccount("bank", "account", "invalid")):
                try:
                    obj.assert_valid()
                except ValidationError:
                    continue
                raise SystemExit("invalid data accepted under python -O")
        """)
        subprocess.run(
            [sys.executable, "-O", "-c", code], check=True, capture_output=True
        )

    def test_buydebt_line_validation(self) -> None:
        line = statement.InvestStatementLine(
            "bond-purchase",
            datetime(2026, 1, 1),
            trntype="BUYDEBT",
            security_id="TEST",
            amount=Decimal("-1000"),
        )
        line.units = Decimal("10")
        line.unit_price = Decimal("100")
        line.assert_valid()
        line.trntype_detailed = "BUY"
        with self.assertRaises(AssertionError):
            line.assert_valid()

    def test_generate_transaction_id_idempotent(self) -> None:
        # GIVEN
        stl = statement.StatementLine(
            "one", datetime(2020, 3, 25), memo="123", amount=Decimal("12.43")
        )
        tid1 = statement.generate_transaction_id(stl)

        # WHEN
        # Subsequent calls with the same data generates exactly the same
        # transaction id
        tid2 = statement.generate_transaction_id(stl)

        # THEN
        self.assertEqual(tid1, tid2)

    def test_generate_transaction_id_identifying(self) -> None:
        # GIVEN
        stl = statement.StatementLine(
            "one", datetime(2020, 3, 25), memo="123", amount=Decimal("12.43")
        )
        tid1 = statement.generate_transaction_id(stl)

        # WHEN
        # Different data generates different transaction id
        stl.amount = Decimal("1.01")
        tid2 = statement.generate_transaction_id(stl)

        # THEN
        self.assertNotEqual(tid1, tid2)

    def test_generate_unique_transaction_id(self) -> None:
        # GIVEN
        stl = statement.StatementLine("one", datetime(2020, 3, 25))
        txnids: Set[str] = set()

        # WHEN
        tid1 = statement.generate_unique_transaction_id(stl, txnids)
        tid2 = statement.generate_unique_transaction_id(stl, txnids)

        self.assertNotEqual(tid1, tid2)

        self.assertTrue(tid2.endswith("-1"))
        self.assertEqual(len(txnids), 2)

    def test_transfer_line_validation(self) -> None:
        line = statement.InvestStatementLine("id", datetime(2020, 3, 25))
        line.trntype = "TRANSFER"
        line.trntype_detailed = "IN"
        line.security_id = "ABC"
        line.units = Decimal(2)
        line.assert_valid()
        with self.assertRaises(AssertionError):
            line.security_id = None
            line.assert_valid()
        line.security_id = "ABC"
        with self.assertRaises(AssertionError):
            line.units = None
            line.assert_valid()
        line.units = Decimal(2)
        with self.assertRaises(AssertionError):
            line.trntype_detailed = "DETAIL"
            line.assert_valid()

    def test_invbank_line_validation(self) -> None:
        line = statement.InvestStatementLine("id", datetime(2020, 3, 25))
        line.trntype = "INVBANKTRAN"
        line.trntype_detailed = "INT"
        line.amount = Decimal(1)
        line.assert_valid()
        with self.assertRaises(AssertionError):
            line.amount = None
            line.assert_valid()
        line.amount = Decimal(1)
        with self.assertRaises(AssertionError):
            line.trntype_detailed = "BLAH"
            line.assert_valid()

    def test_income_line_validation(self) -> None:
        line = statement.InvestStatementLine("id", datetime(2020, 3, 25))
        line.trntype = "INCOME"
        line.trntype_detailed = "INTEREST"
        line.amount = Decimal(1)
        line.security_id = "AAPL"
        line.assert_valid()
        with self.assertRaises(AssertionError):
            line.amount = None
            line.assert_valid()
        line.amount = Decimal(1)
        with self.assertRaises(AssertionError):
            line.trntype_detailed = "BLAH"
            line.assert_valid()
        line.trntype_detailed = "INTEREST"
        with self.assertRaises(AssertionError):
            line.security_id = None
            line.assert_valid()

    def test_buy_line_validation(self) -> None:
        line = statement.InvestStatementLine("id", datetime(2020, 3, 25))
        line.trntype = "BUYSTOCK"
        line.trntype_detailed = "BUY"
        line.amount = Decimal(1)
        line.security_id = "AAPL"
        line.units = Decimal(3)
        line.unit_price = Decimal(1.1)
        line.assert_valid()

        with self.assertRaises(AssertionError):
            line.amount = None
            line.assert_valid()
        line.amount = Decimal(1)

        with self.assertRaises(AssertionError):
            line.trntype_detailed = "BLAH"
            line.assert_valid()
        line.trntype_detailed = "INTEREST"

        with self.assertRaises(AssertionError):
            line.security_id = None
            line.assert_valid()
        line.security_id = "AAPL"

        with self.assertRaises(AssertionError):
            line.units = None
            line.assert_valid()
        line.units = Decimal(3)

        with self.assertRaises(AssertionError):
            line.unit_price = None
            line.assert_valid()

    def test_invexpense_line_validation(self) -> None:
        line = statement.InvestStatementLine("id", datetime(2020, 3, 25))
        line.trntype = "INVEXPENSE"
        line.amount = Decimal(1)
        line.security_id = "AAPL"
        line.assert_valid()
        with self.assertRaises(AssertionError):
            line.amount = None
            line.assert_valid()
        line.amount = Decimal(1)
        with self.assertRaises(AssertionError):
            line.trntype_detailed = "SOMETHING"
            line.assert_valid()
        line.trntype_detailed = None
        with self.assertRaises(AssertionError):
            line.security_id = None
            line.assert_valid()
