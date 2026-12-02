"""Statement model"""

from typing import List, Optional, Union
from datetime import datetime
from decimal import Decimal as D
from hashlib import sha1, sha256
import json
from pprint import pformat
from math import isclose, isfinite
from itertools import chain

from ofxstatement import exceptions

# See section 11.4.4.3 of the OFX spec v2.3
STMTTRN_TRNTYPES = [
    "CREDIT",  # Generic credit
    "DEBIT",  # Generic debit
    "INT",  # Interest earned or paid
    "DIV",  # Dividend
    "FEE",  # FI fee
    "SRVCHG",  # Service charge
    "DEP",  # Deposit
    "ATM",  # ATM debit or credit
    "POS",  # Point of sale debit or credit
    "XFER",  # Transfer
    "CHECK",  # Check
    "PAYMENT",  # Electronic payment
    "CASH",  # Cash withdrawal
    "DIRECTDEP",  # Direct deposit
    "DIRECTDEBIT",  # Merchant initiated debit
    "REPEATPMT",  # Repeating payment/standing order
    "OTHER",  # Other
]

# See section 13.9.2.4.4 of the OFX spec v2.3
INVEST_TRANSACTION_TYPES = [
    "BUYDEBT",
    "BUYMF",
    "BUYOTHER",
    "BUYSTOCK",
    "INCOME",
    "INVEXPENSE",
    "INVBANKTRAN",
    "SELLDEBT",
    "SELLMF",
    "SELLOTHER",
    "SELLSTOCK",
    "TRANSFER",
]

# Buy/sell/income types from section 13.9.2.4.2 of the OFX spec v2.3
INVEST_TRANSACTION_BUYTYPES = [
    "BUY",
    "BUYTOCOVER",  # end short sale
]

INVEST_TRANSACTION_SELLTYPES = [
    "SELL",
    "SELLSHORT",  # open short sale
]

INVEST_TRANSACTION_TFERACTION = [
    "IN",
    "OUT",
]
INVEST_TRANSACTION_INCOMETYPES = [
    "CGLONG",
    "CGSHORT",
    "DIV",
    "INTEREST",
    "MISC",
]

ACCOUNT_TYPE = [
    "CHECKING",  # Checking
    "SAVINGS",  # Savings
    "MONEYMRKT",  # Money Market
    "CREDITLINE",  # Line of credit
]


# Inspired by "How to print instances of a class using print()?"
# on stackoverflow.com
class Printable:
    def __repr__(self) -> str:  # pragma: no cover
        # do not set width to 1 because that makes the output really ugly
        return "<" + type(self).__name__ + "> " + pformat(vars(self), indent=4)


class Statement(Printable):
    """Statement object containing statement items"""

    lines: List["StatementLine"]
    invest_lines: List["InvestStatementLine"]

    currency: Optional[str] = None
    bank_id: Optional[str] = None
    branch_id: Optional[str] = None
    broker_id: Optional[str] = None
    account_id: Optional[str] = None
    # Type of account, must be one of ACCOUNT_TYPE
    account_type: Optional[str] = None

    start_balance: Optional[D] = None
    start_date: Optional[datetime] = None

    end_balance: Optional[D] = None
    # Optional investment balances; unknown values must not be inferred as zero.
    margin_balance: Optional[D] = None
    short_balance: Optional[D] = None
    end_date: Optional[datetime] = None
    # Actual as-of time of end_balance, if different from the statement period.
    balance_date: Optional[datetime] = None

    def __init__(
        self,
        bank_id: Optional[str] = None,
        account_id: Optional[str] = None,
        currency: Optional[str] = None,
        account_type: str = "CHECKING",
        branch_id: Optional[str] = None,
    ) -> None:
        self.lines = []
        self.invest_lines = []
        self.bank_id = bank_id
        self.branch_id = branch_id
        self.account_id = account_id
        self.currency = currency
        self.account_type = account_type

    def assert_valid(self) -> None:
        values = chain(
            (
                self.start_balance,
                self.end_balance,
                self.margin_balance,
                self.short_balance,
            ),
            (line.amount for line in self.lines),
        )
        for value in values:
            if value is not None and not (
                value.is_finite() if isinstance(value, D) else isfinite(value)
            ):
                raise exceptions.ValidationError("Non-finite balance or amount", self)
        if not (self.start_balance is None or self.end_balance is None):
            total_amount = sum(
                [sl.amount for sl in self.lines if sl.amount is not None], D(0)
            )

            msg = (
                "Start balance ({0}) plus the total amount ({1}) "
                "should be equal to the end balance ({2})".format(
                    self.start_balance, total_amount, self.end_balance
                )
            )
            if not isclose(self.start_balance + total_amount, self.end_balance):
                raise exceptions.ValidationError(msg, self)


class StatementLine(Printable):
    """Statement line data."""

    id: Optional[str]
    # Date transaction was posted to account
    date: Optional[datetime]
    memo: Optional[str]

    # Amount of transaction
    amount: Optional[D]

    # additional fields
    payee: Optional[str]

    # Date user initiated transaction, if known
    date_user: Optional[datetime]

    # Check (or other reference) number
    check_no: Optional[str]

    # Reference number that uniquely identifies the transaction. Can be used in
    # addition to or instead of a check_no
    refnum: Optional[str]

    # Transaction type, must be one of STMTTRN_TRNTYPES
    trntype: Optional[str] = "CHECK"

    # Optional BankAccount instance
    bank_account_to: Optional["BankAccount"] = None

    # Currency this line is expressed in (if different from statement
    # currency). Available since 0.7.2
    currency: Optional["Currency"] = None

    # Original amount and the original (foreign) currency. Available since 0.7.2
    orig_currency: Optional["Currency"] = None

    def __init__(
        self,
        id: Optional[str] = None,
        date: Optional[datetime] = None,
        memo: Optional[str] = None,
        amount: Optional[D] = None,
    ) -> None:
        self.id = id
        self.date = date
        self.memo = memo
        self.amount = amount

        self.date_user = None
        self.payee = None
        self.check_no = None
        self.refnum = None

    def __str__(self) -> str:  # pragma: no cover
        return """
        ID: %s, date: %s, amount: %s, payee: %s
        memo: %s
        check no.: %s
        """ % (
            self.id,
            self.date,
            self.amount,
            self.payee,
            self.memo,
            self.check_no,
        )

    def assert_valid(self) -> None:
        """Ensure that fields have valid values"""
        if not (self.trntype in STMTTRN_TRNTYPES):
            raise exceptions.ValidationError(
                "trntype %s is not valid, must be one of %s"
                % (
                    self.trntype,
                    STMTTRN_TRNTYPES,
                ),
                self,
            )

        if self.bank_account_to:
            self.bank_account_to.assert_valid()

        if not (self.id or self.check_no or self.refnum):
            raise exceptions.ValidationError(
                "Invalid value: id or check_no or refnum", self
            )


class Currency(Printable):
    """CURRENCY and ORIGCURRENCY aggregates from OFX

    See section 5.2 from OFX spec version 2.2.
    """

    # ISO-4217 3-letter currency identifier
    symbol: str
    # Ratio of statement currency to `symbol` currency
    rate: Optional[D]

    def __init__(self, symbol: str, rate: Optional[D] = None) -> None:
        self.symbol = symbol
        self.rate = rate


class InvestStatementLine(Printable):
    """Invest statement line data."""

    id: Optional[str]
    # Date transaction was posted to account
    date: Optional[datetime]
    memo: Optional[str]

    # ID or ticker of underlying security
    security_id: Optional[str]
    # Explicit metadata supplied by plugins; never inferred from ID length.
    security_id_type: str = "TICKER"
    security_type: str = "STOCK"
    security_name: Optional[str] = None
    par_value: Optional[D] = None
    debt_type: Optional[str] = None
    # Transaction type, must be one of INVEST_TRANSACTION_TYPES
    trntype: Optional[str]
    # More detailed information about transaction, must be one of INVEST_TRANSACTION_TYPES_DETAILED
    trntype_detailed: Optional[str]

    # Amount of transaction
    amount: Optional[D]
    fees: Optional[D] = None
    # Standard debt details; amount/TOTAL excludes accrued_interest.
    accrued_interest: Optional[D] = None
    debt_sell_reason: Optional[str] = None
    date_settle: Optional[datetime] = None
    unit_price: Optional[D] = None  # required for buy/sell transactions
    units: Optional[D] = None  # required for buy/sell transactions
    units_precision: Optional[int] = None

    def __init__(
        self,
        id: Optional[str] = None,
        date: Optional[datetime] = None,
        memo: Optional[str] = None,
        trntype: Optional[str] = None,
        trntype_detailed: Optional[str] = None,
        security_id: Optional[str] = None,
        amount: Optional[D] = None,
        *,
        security_id_type: str = "TICKER",
        security_type: str = "STOCK",
        security_name: Optional[str] = None,
        par_value: Optional[D] = None,
        debt_type: Optional[str] = None,
        accrued_interest: Optional[D] = None,
        debt_sell_reason: Optional[str] = None,
        date_settle: Optional[datetime] = None,
        units_precision: Optional[int] = None,
    ) -> None:
        self.id = id
        self.date = date
        self.memo = memo
        self.trntype = trntype
        self.trntype_detailed = trntype_detailed
        self.security_id = security_id
        self.amount = amount
        self.security_id_type = security_id_type
        self.security_type = security_type
        self.security_name = security_name
        self.par_value = par_value
        self.debt_type = debt_type
        self.accrued_interest = accrued_interest
        self.debt_sell_reason = debt_sell_reason
        self.date_settle = date_settle
        self.units_precision = units_precision

    def __str__(self) -> str:
        return """
            ID: %s, date: %s, trntype: %s, trntype_detailed: %s, security_id: %s, units: %s, unit_price: %s, amount: %s, fees: %s
            memo: %s
            """ % (
            self.id,
            self.date,
            self.trntype,
            self.trntype_detailed,
            self.security_id,
            self.units,
            self.unit_price,
            self.amount,
            self.fees,
            self.memo,
        )

    def assert_valid(self) -> None:
        """Ensure that fields have valid values"""
        self.assert_valid_security()
        self.assert_valid_debt_details()
        self.assert_valid_units_precision()
        # Every transaction needs an ID and date
        if not (self.id):
            raise exceptions.ValidationError("Invalid value: id", self)
        if not (self.date):
            raise exceptions.ValidationError("Invalid value: date", self)

        # Each transaction type has slightly different requirements
        if self.trntype == "BUYDEBT":
            self.assert_valid_buydebt()
        elif self.trntype in ("BUYMF", "BUYSTOCK", "BUYOTHER"):
            self.assert_valid_buystock()
        elif self.trntype == "INCOME":
            self.assert_valid_income()
        elif self.trntype == "INVBANKTRAN":
            self.assert_valid_invbanktran()
        elif self.trntype == "INVEXPENSE":
            self.assert_valid_invexpense()
        elif self.trntype == "SELLDEBT":
            self.assert_valid_selldebt()
        elif self.trntype in ("SELLMF", "SELLSTOCK", "SELLOTHER"):
            self.assert_valid_sellstock()
        elif self.trntype == "TRANSFER":
            self.assert_valid_transfer()
        else:
            raise exceptions.ValidationError(
                "trntype %s is not valid, must be one of %s"
                % (
                    self.trntype,
                    INVEST_TRANSACTION_TYPES,
                ),
                self,
            )

    def assert_valid_units_precision(self) -> None:
        if self.units_precision is not None and (
            type(self.units_precision) is not int or not 0 <= self.units_precision <= 18
        ):
            raise exceptions.ValidationError("Invalid units precision", self)

    def assert_valid_debt_details(self) -> None:
        if self.accrued_interest is not None:
            finite = (
                self.accrued_interest.is_finite()
                if isinstance(self.accrued_interest, D)
                else isfinite(self.accrued_interest)
            )
            if (
                self.trntype not in ("BUYDEBT", "SELLDEBT")
                or not finite
                or self.accrued_interest < 0
            ):
                raise exceptions.ValidationError(
                    "Accrued interest requires a debt trade and a finite nonnegative amount",
                    self,
                )
        if self.debt_sell_reason is not None and (
            self.trntype != "SELLDEBT"
            or self.debt_sell_reason not in ("SELL", "CALL", "MATURITY")
        ):
            raise exceptions.ValidationError("Invalid debt sell reason", self)
        if self.date_settle is not None and not isinstance(self.date_settle, datetime):
            raise exceptions.ValidationError("Invalid settlement date", self)

    def assert_valid_security(self) -> None:
        if not self.security_id_type:
            raise exceptions.ValidationError("Missing security identifier type", self)
        if self.security_type not in ("STOCK", "DEBT", "OTHER"):
            raise exceptions.ValidationError("Unsupported security type", self)
        if self.security_name is not None and (
            not isinstance(self.security_name, str)
            or not self.security_name.strip()
            or len(self.security_name) > 120
        ):
            raise exceptions.ValidationError("Invalid security name", self)
        if self.par_value is not None:
            finite = (
                self.par_value.is_finite()
                if isinstance(self.par_value, D)
                else isfinite(self.par_value)
            )
            if not finite or self.par_value <= 0:
                raise exceptions.ValidationError(
                    "Debt par_value must be positive and finite", self
                )
        if self.security_type == "DEBT" and (
            self.par_value is None or self.debt_type not in ("COUPON", "ZERO")
        ):
            raise exceptions.ValidationError(
                "Debt securities require par_value and debt_type", self
            )

    def assert_valid_buydebt(self):
        if not (self.trntype_detailed is None):
            raise exceptions.ValidationError(
                f"trntype_detailed '{self.trntype_detailed}' should be empty for {self.trntype}",
                self,
            )
        self.assert_valid_invbuy()

    def assert_valid_buystock(self):
        if not (self.trntype_detailed in INVEST_TRANSACTION_BUYTYPES):
            raise exceptions.ValidationError(
                "trntype_detailed %s is not valid, must be one of %s"
                % (
                    self.trntype_detailed,
                    INVEST_TRANSACTION_BUYTYPES,
                ),
                self,
            )
        self.assert_valid_invbuy()

    def assert_valid_income(self):
        if not (self.trntype_detailed in INVEST_TRANSACTION_INCOMETYPES):
            raise exceptions.ValidationError(
                "trntype_detailed %s is not valid, must be one of %s"
                % (
                    self.trntype_detailed,
                    INVEST_TRANSACTION_INCOMETYPES,
                ),
                self,
            )
        if not (self.security_id):
            raise exceptions.ValidationError("Invalid value: security_id", self)
        if not (self.amount):
            raise exceptions.ValidationError("Invalid value: amount", self)

    def assert_valid_invbanktran(self):
        if not (self.trntype_detailed in STMTTRN_TRNTYPES):
            raise exceptions.ValidationError(
                "trntype_detailed %s is not valid for INVBANKTRAN, must be one of %s"
                % (
                    self.trntype_detailed,
                    STMTTRN_TRNTYPES,
                ),
                self,
            )
        if self.amount is None:
            raise exceptions.ValidationError("Invalid value: amount", self)

    def assert_valid_invexpense(self):
        if not (self.trntype_detailed is None):
            raise exceptions.ValidationError(
                f"trntype_detailed '{self.trntype_detailed}' should be empty for {self.trntype}",
                self,
            )
        if not (self.security_id):
            raise exceptions.ValidationError("Invalid value: security_id", self)
        if not (self.amount):
            raise exceptions.ValidationError("Invalid value: amount", self)

    def assert_valid_selldebt(self):
        if not (self.trntype_detailed is None):
            raise exceptions.ValidationError(
                f"trntype_detailed '{self.trntype_detailed}' should be empty for {self.trntype}",
                self,
            )
        self.assert_valid_invsell()

    def assert_valid_sellstock(self):
        if not (self.trntype_detailed in INVEST_TRANSACTION_SELLTYPES):
            raise exceptions.ValidationError(
                "trntype_detailed %s is not valid, must be one of %s"
                % (
                    self.trntype_detailed,
                    INVEST_TRANSACTION_SELLTYPES,
                ),
                self,
            )
        self.assert_valid_invsell()

    def assert_valid_transfer(self):
        if not (self.trntype_detailed in INVEST_TRANSACTION_TFERACTION):
            raise exceptions.ValidationError(
                "trntype_detailed %s is not valid, must be one of %s"
                % (
                    self.trntype_detailed,
                    INVEST_TRANSACTION_TFERACTION,
                ),
                self,
            )
        if not (self.security_id):
            raise exceptions.ValidationError("Invalid value: security_id", self)
        if not (self.units):
            raise exceptions.ValidationError("Invalid value: units", self)

    def assert_valid_invbuy(self):
        if not (self.security_id):
            raise exceptions.ValidationError("Invalid value: security_id", self)
        if not (self.units):
            raise exceptions.ValidationError("Invalid value: units", self)
        if not (self.unit_price):
            raise exceptions.ValidationError("Invalid value: unit_price", self)
        if not (self.amount):
            raise exceptions.ValidationError("Invalid value: amount", self)

    def assert_valid_invsell(self):
        if not (self.security_id):
            raise exceptions.ValidationError("Invalid value: security_id", self)
        if not (self.units):
            raise exceptions.ValidationError("Invalid value: units", self)
        if not (self.unit_price):
            raise exceptions.ValidationError("Invalid value: unit_price", self)
        if not (self.amount):
            raise exceptions.ValidationError("Invalid value: amount", self)


class BankAccount(Printable):
    """Structure corresponding to BANKACCTTO and BANKACCTFROM elements from OFX

    Open Financial Exchange uses the Banking Account aggregate to identify an
    account at an FI. The aggregate contains enough information to uniquely
    identify an account for the purposes of statement.
    """

    # Routing and transit number
    bank_id: str
    # Bank identifier for international banks
    branch_id: Optional[str] = None
    # Account number
    acct_id: str
    # Type of account, must be one of ACCOUNT_TYPE
    acct_type: str
    # Checksum for international banks
    acct_key: Optional[str] = None

    def __init__(self, bank_id: str, acct_id: str, acct_type: str = "CHECKING") -> None:
        self.bank_id = bank_id
        self.acct_id = acct_id
        self.acct_type = acct_type

        self.branch_id = None
        self.acct_key = None

    def assert_valid(self) -> None:
        if not (self.acct_type in ACCOUNT_TYPE):
            raise exceptions.ValidationError(
                "acct_type must be one of %s" % ACCOUNT_TYPE, self
            )


def validate_statement(stmt: Statement) -> None:
    """Opt into complete records, unique FITIDs and exact bank reconciliation.

    Keep this separate from assert_valid(): historical plugins may omit some
    metadata, use check/reference numbers instead of FITIDs, or rely on the
    legacy floating-point balance tolerance.
    """
    for field in ("account_id", "currency", "start_date", "end_date"):
        if not getattr(stmt, field):
            raise exceptions.ValidationError("Missing statement %s" % field, stmt)
    if not isinstance(stmt.start_date, datetime) or not isinstance(
        stmt.end_date, datetime
    ):
        raise exceptions.ValidationError("Invalid statement dates", stmt)

    seen = set()
    for line in chain[Union[StatementLine, InvestStatementLine]](
        stmt.lines, stmt.invest_lines
    ):
        line.assert_valid()
        if not line.id:
            raise exceptions.ValidationError("Missing transaction FITID", line)
        if line.id in seen:
            raise exceptions.ValidationError("Duplicate transaction FITID", line)
        seen.add(line.id)
        if not isinstance(line.date, datetime):
            raise exceptions.ValidationError(
                "Missing or invalid transaction date", line
            )
        if isinstance(line, StatementLine) and line.amount is None:
            raise exceptions.ValidationError("Missing transaction amount", line)

    if (
        (stmt.lines or not stmt.invest_lines)
        and stmt.start_balance is not None
        and stmt.end_balance is not None
    ):
        # Decimal(str(...)) also supports legacy plugins providing finite floats
        # without introducing new binary rounding error during summation.
        amounts = [D(str(line.amount)) for line in stmt.lines]
        balances = [D(str(stmt.start_balance)), D(str(stmt.end_balance))]
        if not all(value.is_finite() for value in amounts + balances):
            raise exceptions.ValidationError("Non-finite balance or amount", stmt)
        if balances[0] + sum(amounts, D(0)) != balances[1]:
            raise exceptions.ValidationError(
                "Exact balance reconciliation failed", stmt
            )


def generate_transaction_id(stmt_line: StatementLine, *, version: int = 1) -> str:
    """Generate pseudo-unique id for given statement line.

    This function can be used in statement parsers when real transaction id is
    not available in source statement. Version 1 preserves historical FITIDs.
    Version 2 uses delimited fields and includes the payee and references;
    plugins must explicitly choose it and plan migration of already imported IDs.
    """
    if stmt_line.date is None:
        raise exceptions.ValidationError("Invalid value: date is not None", stmt_line)
    if version == 2:
        fields = (
            stmt_line.date.isoformat(),
            stmt_line.memo,
            str(stmt_line.amount) if stmt_line.amount is not None else None,
            stmt_line.payee,
            stmt_line.check_no,
            stmt_line.refnum,
            stmt_line.trntype,
        )
        data = json.dumps(fields, ensure_ascii=False, separators=(",", ":"))
        return sha256(("ofxstatement:2:" + data).encode("utf8")).hexdigest()
    if version != 1:
        raise ValueError("Unsupported transaction ID version")
    h = sha1()
    h.update(stmt_line.date.strftime("%Y-%m-%d %H:%M:%S").encode("utf8"))
    if stmt_line.memo is not None:
        h.update(stmt_line.memo.encode("utf8"))
    if stmt_line.amount is not None:
        h.update(str(stmt_line.amount).encode("utf8"))
    return h.hexdigest()


def generate_unique_transaction_id(
    stmt_line: StatementLine, unique_id_set: set, *, version: int = 1
) -> str:
    """
    Generate a unique transaction id.

    A bit of background: the problem with these transaction id's is that
    they do do not only have to be unique, they also have to stay the same
    for the same transaction every time you generate the statement.  So
    generating random ids will not work, even though they will be unique,
    GnuCash or beancount will recognize these transaction as "new" if you
    happen to generate and import the same statement twice or import two
    statements with overlapping periods.

    The function generate_transaction_id() is deterministic, but does not
    necesserily generate an unique id.

    Therefore this function improves on it since you can create a
    really unique id by adding an increment to the generated id (a string)
    and keep on incrementing till it succeeds.

    These are the steps:
    1) supply a unique id set you want to use for checking uniqueness
    2) next you generate an initial id by calling
       generate_transaction_id()
    3) assign the initial id to the current id (id)
    4) increment a counter while the current id is a member of the set and
       add the counter to the initial id and assign that to the current id
    5) add the current id to the unique id set
    6) return the unique identifier as a string.

    Version 1 preserves the historical suffix algorithm. Version 2 stores the
    exact returned ID in the set. Both require consistent record order for
    otherwise indistinguishable transactions and are not bank-issued IDs.
    """
    # Save the initial id
    id = initial_id = generate_transaction_id(stmt_line, version=version)
    if version == 2:
        counter = 0
        while id in unique_id_set:
            counter += 1
            id = initial_id + "-" + str(counter)
        unique_id_set.add(id)
        return id
    counter = 0
    while id in unique_id_set:
        counter += 1
        id = initial_id + str(counter)

    unique_id_set.add(id)
    return id + ("" if counter == 0 else "-" + str(counter))


def recalculate_balance(stmt: Statement) -> None:
    """Recalculate statement starting and ending dates and balances.

    When starting balance is not available, it will be assumed to be 0.

    This function can be used in statement parsers when balance information is
    not available in source statement.

    For compatibility, end_date remains the latest transaction time, not an
    inferred exclusive period boundary. Plugins with actual period/balance
    dates should set end_date and balance_date from their bank's export.
    """

    total_amount = sum([sl.amount for sl in stmt.lines if sl.amount is not None], D(0))

    stmt.start_balance = stmt.start_balance or D(0)
    stmt.end_balance = stmt.start_balance + total_amount
    stmt.start_date = min(sl.date for sl in stmt.lines if sl.date is not None)
    stmt.end_date = max(sl.date for sl in stmt.lines if sl.date is not None)
