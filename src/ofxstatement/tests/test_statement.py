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
