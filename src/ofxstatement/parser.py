from typing import Dict, Optional, Any, Iterable, List, TextIO, TypeVar, Generic
from abc import abstractmethod
import csv
import re
from decimal import Decimal, Decimal as D
from datetime import datetime

from ofxstatement.statement import Statement, StatementLine, InvestStatementLine

LT = TypeVar("LT")


class AbstractStatementParser:
    @abstractmethod
    def parse(self) -> Statement:
        """Parse the input and produce the statement object"""


class StatementParser(AbstractStatementParser, Generic[LT]):
    """Abstract statement parser.

    Defines interface for all parser implementation
    """

    statement: Statement

    date_format: str = "%Y-%m-%d"
    cur_record: int = 0

    def __init__(self) -> None:
        self.statement = Statement()

    def parse(self) -> Statement:
        """Read and parse statement

        Return Statement object

        May raise exceptions.ParseException on malformed input.
        """
        assert hasattr(self, "statement"), "StatementParser.__init__() not called"

        reader = self.split_records()
        for line in reader:
            self.cur_record += 1
            if not line:
                continue
            stmt_line = self.parse_record(line)
            if stmt_line:
                stmt_line.assert_valid()
                self.statement.lines.append(stmt_line)
            else:
                invest_line = self.parse_invest_record(line)
                if invest_line:
                    invest_line.assert_valid()
                    self.statement.invest_lines.append(invest_line)
        return self.statement

    def split_records(self) -> Iterable[LT]:  # pragma: no cover
        """Return iterable object consisting of a line per transaction"""
        raise NotImplementedError

    def parse_record(self, line: LT) -> Optional[StatementLine]:  # pragma: no cover
        """Parse given transaction line and return StatementLine object"""
        return None

    def parse_invest_record(self, line: LT) -> Optional[InvestStatementLine]:
        """Parse an investment record, or return None for an unhandled record."""
        return None

    def parse_value(self, value: Optional[str], field: str) -> Any:
        tp = StatementLine.__annotations__.get(field)
        if value is None:
            return None

        if tp in (datetime, Optional[datetime]):
            return self.parse_datetime(value)
        elif tp in (Decimal, Optional[Decimal]):
            return self.parse_decimal(value)
        else:
            return value

    def parse_datetime(self, value: str) -> datetime:
        return datetime.strptime(value, self.date_format)

    def parse_float(self, value: str) -> D:  # pragma: no cover
        # compatibility wrapper for old plugins
        return self.parse_decimal(value)

    def parse_decimal(self, value: str) -> D:
        # Legacy behavior: plugins relying on decimal commas must keep working.
        # New plugins should use parse_amount with their bank's explicit format.
        return D(value.replace(",", ".").replace(" ", ""))

    def parse_amount(
        self,
        value: str,
        *,
        decimal_separator: str = ".",
        thousands_separator: Optional[str] = None,
    ) -> D:
        """Parse a finite fixed-point amount in an explicitly chosen format.

        Grouping, when enabled, uses groups of three digits. Currency symbols,
        accounting parentheses and other bank-specific conventions belong in
        the plugin. This helper never changes the process-wide locale.
        """
        if (
            len(decimal_separator) != 1
            or decimal_separator.isdigit()
            or decimal_separator.isspace()
            or decimal_separator in "+-"
        ):
            raise ValueError("Invalid decimal separator")
        if thousands_separator is not None and (
            len(thousands_separator) != 1
            or thousands_separator.isdigit()
            or thousands_separator in "+-"
            or thousands_separator == decimal_separator
        ):
            raise ValueError("Invalid thousands separator")

        integer = r"[0-9]+"
        if thousands_separator is not None:
            group = re.escape(thousands_separator)
            integer = rf"(?:{integer}|[0-9]{{1,3}}(?:{group}[0-9]{{3}})+)"
        decimal = re.escape(decimal_separator)
        pattern = rf"[+-]?(?:{integer}(?:{decimal}[0-9]*)?|{decimal}[0-9]+)"
        value = value.strip()
        if re.fullmatch(pattern, value) is None:
            raise ValueError("Amount does not match the specified number format")
        if thousands_separator is not None:
            value = value.replace(thousands_separator, "")
        return D(value.replace(decimal_separator, "."))


class CsvStatementParser(StatementParser[List[str]]):
    """Generic csv statement parser"""

    fin: TextIO  # file input stream

    # 0-based csv column mapping to StatementLine field
    mappings: Dict[str, int] = {}

    def __init__(self, fin: TextIO) -> None:
        super().__init__()
        self.fin = fin

    def split_records(self) -> Iterable[List[str]]:
        return csv.reader(self.fin)

    def parse_record(self, line: List[str]) -> Optional[StatementLine]:
        stmt_line = StatementLine()
        for field, col in self.mappings.items():
            if col >= len(line):
                raise ValueError(
                    "Cannot find column %s in line of %s items " % (col, len(line))
                )
            rawvalue = line[col]
            value = self.parse_value(rawvalue, field)
            setattr(stmt_line, field, value)
        return stmt_line
