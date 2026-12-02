import codecs
import re
from math import isfinite
from typing import Dict, Optional, Tuple, Union
from datetime import datetime, date, time
from decimal import Decimal

from xml.etree import ElementTree as etree
from xml.dom import minidom

from ofxstatement.exceptions import ValidationError

from ofxstatement.statement import (
    Statement,
    StatementLine,
    InvestStatementLine,
    BankAccount,
    Currency,
)

INVALID_XML_TEXT = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


class OfxWriter(object):
    def __init__(self, statement: Statement) -> None:
        self.statement = statement
        self.genTime = datetime.now()
        self.tb = etree.TreeBuilder()
        self.default_float_precision = 2
        self.invest_transactions_float_precision = 5

    def toxml(self, pretty: bool = False, encoding: str = "utf-8") -> str:
        et = self.buildDocument()
        root = et.getroot()
        assert root is not None
        xmlstring = etree.tostring(root, "unicode")
        if pretty:
            dom = minidom.parseString(xmlstring)
            xmlstring = dom.toprettyxml(indent="  ", newl="\r\n")
            xmlstring = xmlstring.replace('<?xml version="1.0" ?>', "").lstrip()

        codec = codecs.lookup(encoding)
        if codec.name == "utf-8":
            encoding_name = "UNICODE"
            charset_name = "NONE"
        elif codec.name.startswith("cp"):
            encoding_name = "USASCII"
            charset_name = codec.name[2:]
        else:
            # This is non-standard, because according to the OFX spec the
            # CHARSET should be the codepage number. We handle this gracefully,
            # since the only alternative is throwing an error here.
            encoding_name = "USASCII"
            charset_name = codec.name.upper()

        header = (
            "OFXHEADER:100\r\n"
            "DATA:OFXSGML\r\n"
            "VERSION:102\r\n"
            "SECURITY:NONE\r\n"
            f"ENCODING:{encoding_name}\r\n"
            f"CHARSET:{charset_name}\r\n"
            "COMPRESSION:NONE\r\n"
            "OLDFILEUID:NONE\r\n"
            "NEWFILEUID:NONE\r\n"
            "\r\n"
        )

        return header + xmlstring

    def buildDocument(self) -> etree.ElementTree:
        tb = self.tb
        tb.start("OFX", {})

        self.buildSignon()

        self.buildTransactionList()

        tb.end("OFX")
        return etree.ElementTree(tb.close())

    def buildSignon(self) -> None:
        tb = self.tb
        tb.start("SIGNONMSGSRSV1", {})
        tb.start("SONRS", {})
        tb.start("STATUS", {})
        self.buildText("CODE", "0")
        self.buildText("SEVERITY", "INFO")
        tb.end("STATUS")

        self.buildDateTime("DTSERVER", self.genTime)
        self.buildText("LANGUAGE", "ENG")

        tb.end("SONRS")
        tb.end("SIGNONMSGSRSV1")

    def buildTransactionList(self) -> None:
        if self.statement.lines:
            self.buildBankTransactionList()

        if self.statement.invest_lines:
            self.buildInvestTransactionList()

    def buildBankTransactionList(self) -> None:
        tb = self.tb
        tb.start("BANKMSGSRSV1", {})
        tb.start("STMTTRNRS", {})

        self.buildText("TRNUID", "0")
        tb.start("STATUS", {})
        self.buildText("CODE", "0")
        self.buildText("SEVERITY", "INFO")
        tb.end("STATUS")

        tb.start("STMTRS", {})
        self.buildText("CURDEF", self.statement.currency)
        tb.start("BANKACCTFROM", {})
        self.buildText("BANKID", self.statement.bank_id, False)
        self.buildText("BRANCHID", self.statement.branch_id)
        self.buildText("ACCTID", self.statement.account_id, False)
        self.buildText("ACCTTYPE", self.statement.account_type)
        tb.end("BANKACCTFROM")

        tb.start("BANKTRANLIST", {})
        self.buildDateTime("DTSTART", self.statement.start_date, False, True)
        self.buildDateTime("DTEND", self.statement.end_date, False, True)

        for line in self.statement.lines:
            self.buildBankTransaction(line)

        tb.end("BANKTRANLIST")

        tb.start("LEDGERBAL", {})
        self.buildAmount("BALAMT", self.statement.end_balance, False)
        self.buildDateTime(
            "DTASOF", self.statement.balance_date or self.statement.end_date, False
        )
        tb.end("LEDGERBAL")

        tb.end("STMTRS")
        tb.end("STMTTRNRS")
        tb.end("BANKMSGSRSV1")

    def buildBankTransaction(self, line: StatementLine) -> None:
        tb = self.tb
        tb.start("STMTTRN", {})

        self.buildText("TRNTYPE", line.trntype)
        self.buildDateTime("DTPOSTED", line.date, omitEmptyTime=True)
        self.buildDateTime("DTUSER", line.date_user, omitEmptyTime=True)
        self.buildAmount("TRNAMT", line.amount)
        self.buildText("FITID", line.id)
        self.buildText("CHECKNUM", line.check_no)
        self.buildText("REFNUM", line.refnum)
        self.buildText("NAME", line.payee)
        if line.bank_account_to:
            tb.start("BANKACCTTO", {})
            self.buildBankAccount(line.bank_account_to)
            tb.end("BANKACCTTO")
        self.buildText("MEMO", line.memo)
        if line.currency is not None:
            self.buildCurrency("CURRENCY", line.currency)
        if line.orig_currency is not None:
            self.buildCurrency("ORIGCURRENCY", line.orig_currency)

        tb.end("STMTTRN")

    def buildCurrency(self, tag: str, currency: Currency) -> None:
        self.tb.start(tag, {})
        self.buildText("CURSYM", currency.symbol)
        self.buildAmount("CURRATE", currency.rate, precision=4)
        self.tb.end(tag)

    def buildInvestTransactionList(self) -> None:
        tb = self.tb
        tb.start("INVSTMTMSGSRSV1", {})
        tb.start("INVSTMTTRNRS", {})

        self.buildText("TRNUID", "0")
        tb.start("STATUS", {})
        self.buildText("CODE", "0")
        self.buildText("SEVERITY", "INFO")
        tb.end("STATUS")

        tb.start("INVSTMTRS", {})
        self.buildDateTime(
            "DTASOF", self.statement.balance_date or self.statement.end_date, False
        )
        self.buildText("CURDEF", self.statement.currency)
        tb.start("INVACCTFROM", {})
        self.buildText("BROKERID", self.statement.broker_id, False)
        self.buildText("ACCTID", self.statement.account_id, False)
        tb.end("INVACCTFROM")

        tb.start("INVTRANLIST", {})
        self.buildDateTime("DTSTART", self.statement.start_date, False, True)
        self.buildDateTime("DTEND", self.statement.end_date, False, True)

        # The OFX content model places INVBANKTRAN entries after securities.
        # Stable sorting preserves each group's order and never changes IDs.
        for line in sorted(
            self.statement.invest_lines, key=lambda line: line.trntype == "INVBANKTRAN"
        ):
            self.buildInvestTransaction(line)

        tb.end("INVTRANLIST")

        # INVBAL is optional, but its three numeric balances are mandatory.
        # Do not invent zero balances when a plugin only knows the cash balance.
        if all(
            value is not None
            for value in (
                self.statement.end_balance,
                self.statement.margin_balance,
                self.statement.short_balance,
            )
        ):
            tb.start("INVBAL", {})
            self.buildAmount("AVAILCASH", self.statement.end_balance, False)
            self.buildAmount("MARGINBALANCE", self.statement.margin_balance, False)
            self.buildAmount("SHORTBALANCE", self.statement.short_balance, False)
            tb.end("INVBAL")

        tb.end("INVSTMTRS")
        tb.end("INVSTMTTRNRS")
        tb.end("INVSTMTMSGSRSV1")

        # Preserve first-seen order, distinguishing explicit identifier types.
        securities: Dict[Tuple[str, str], InvestStatementLine] = {}
        for line in self.statement.invest_lines:
            if line.security_id is None:
                continue
            line.assert_valid_security()
            key = (line.security_id_type, line.security_id)
            previous = securities.get(key)
            if previous is not None:
                if (previous.security_type, previous.par_value, previous.debt_type) != (
                    line.security_type,
                    line.par_value,
                    line.debt_type,
                ):
                    raise ValidationError(
                        "Conflicting security metadata", self.statement
                    )
                if (
                    previous.security_name is not None
                    and line.security_name is not None
                    and previous.security_name != line.security_name
                ):
                    raise ValidationError(
                        "Conflicting security metadata", self.statement
                    )
                if previous.security_name is None and line.security_name is not None:
                    securities[key] = line
                continue
            securities[key] = line

        # Cash-only investment statements have no securities to describe.
        # An empty self-closing SECLIST is rejected by native SGML parsers.
        if not securities:
            return
        tb.start("SECLISTMSGSRSV1", {})
        tb.start("SECLIST", {})

        for (_, security_id), line in securities.items():
            info_tag = line.security_type + "INFO"
            tb.start(info_tag, {})
            tb.start("SECINFO", {})
            tb.start("SECID", {})
            self.buildText("UNIQUEID", security_id)
            self.buildText("UNIQUEIDTYPE", line.security_id_type)
            tb.end("SECID")
            self.buildText("SECNAME", line.security_name or security_id)
            if line.security_id_type == "TICKER":
                self.buildText("TICKER", security_id)
            tb.end("SECINFO")
            if line.security_type == "DEBT":
                self.buildAmount("PARVALUE", line.par_value, False)
                self.buildText("DEBTTYPE", line.debt_type, False)
            tb.end(info_tag)

        tb.end("SECLIST")
        tb.end("SECLISTMSGSRSV1")

    def buildInvestTransaction(self, line: InvestStatementLine) -> None:
        line.assert_valid_debt_details()
        line.assert_valid_units_precision()
        # invest transactions must always have trntype
        if line.trntype is None:
            return

        tb = self.tb

        if line.trntype == "INVBANKTRAN":
            tb.start(line.trntype, {})
            bankTran = StatementLine(line.id, line.date, line.memo, line.amount)
            bankTran.trntype = line.trntype_detailed
            self.buildBankTransaction(bankTran)
            self.buildText("SUBACCTFUND", "OTHER")
            tb.end(line.trntype)
            return

        tran_type_detailed_tag_name = None
        inner_tran_type_tag_name = None
        if line.trntype.startswith("BUY"):
            inner_tran_type_tag_name = "INVBUY"
            if line.trntype in ("BUYMF", "BUYSTOCK", "BUYOTHER"):
                tran_type_detailed_tag_name = "BUYTYPE"
        elif line.trntype.startswith("SELL"):
            inner_tran_type_tag_name = "INVSELL"
            if line.trntype in ("SELLMF", "SELLSTOCK", "SELLOTHER"):
                tran_type_detailed_tag_name = "SELLTYPE"
        elif line.trntype == "INCOME":
            tran_type_detailed_tag_name = "INCOMETYPE"
            inner_tran_type_tag_name = (
                None  # income transactions don't have an envelope element
            )
        elif line.trntype == "TRANSFER":
            tran_type_detailed_tag_name = "TFERACTION"
            inner_tran_type_tag_name = None
        else:
            # INVEXPENSE transactions don't have details or an envelope
            tran_type_detailed_tag_name = None
            inner_tran_type_tag_name = None

        tb.start(line.trntype, {})
        if inner_tran_type_tag_name:
            tb.start(inner_tran_type_tag_name, {})

        tb.start("INVTRAN", {})
        self.buildText("FITID", line.id)
        self.buildDateTime("DTTRADE", line.date, False, True)
        self.buildDateTime("DTSETTLE", line.date_settle, omitEmptyTime=True)
        self.buildText("MEMO", line.memo)
        tb.end("INVTRAN")

        tb.start("SECID", {})
        self.buildText("UNIQUEID", line.security_id, False)
        self.buildText("UNIQUEIDTYPE", line.security_id_type)
        tb.end("SECID")

        if line.trntype == "INCOME":
            self.buildText("INCOMETYPE", line.trntype_detailed, False)

        if line.trntype == "TRANSFER":
            self.buildText("SUBACCTSEC", "OTHER")

        self.buildAmount(
            "UNITS",
            line.units,
            precision=(
                self.invest_transactions_float_precision
                if line.units_precision is None
                else line.units_precision
            ),
        )
        if line.trntype == "TRANSFER":
            self.buildText("TFERACTION", line.trntype_detailed, False)
        self.buildAmount(
            "UNITPRICE",
            line.unit_price,
            precision=self.invest_transactions_float_precision,
        )

        if line.fees and line.trntype != "INCOME":
            self.buildAmount(
                "FEES",
                line.fees,
                False,
                precision=self.invest_transactions_float_precision,
            )

        self.buildAmount("TOTAL", line.amount)

        if line.trntype != "TRANSFER":
            self.buildText("SUBACCTSEC", "OTHER")
            self.buildText("SUBACCTFUND", "OTHER")
        if line.fees and line.trntype == "INCOME":
            self.buildAmount(
                "WITHHOLDING",
                line.fees,
                False,
                precision=self.invest_transactions_float_precision,
            )

        if inner_tran_type_tag_name:
            tb.end(inner_tran_type_tag_name)
            if tran_type_detailed_tag_name:
                self.buildText(
                    tran_type_detailed_tag_name, line.trntype_detailed, False
                )
        if line.debt_sell_reason is not None:
            self.buildText("SELLREASON", line.debt_sell_reason)
        if line.accrued_interest is not None:
            self.buildAmount("ACCRDINT", line.accrued_interest)
        tb.end(line.trntype)

    def buildBankAccount(self, account: BankAccount) -> None:
        self.buildText("BANKID", account.bank_id)
        self.buildText("BRANCHID", account.branch_id)
        self.buildText("ACCTID", account.acct_id)
        self.buildText("ACCTTYPE", account.acct_type)
        self.buildText("ACCTKEY", account.acct_key)

    def buildText(self, tag: str, text: Optional[str], skipEmpty: bool = True) -> None:
        if not text and skipEmpty:
            return
        if text and INVALID_XML_TEXT.search(text):
            raise ValidationError("Invalid XML character in %s" % tag, self.statement)
        self.tb.start(tag, {})
        self.tb.data(text or "")
        self.tb.end(tag)

    def buildDateTime(
        self,
        tag: str,
        dt: Optional[datetime],
        skipEmpty: bool = True,
        omitEmptyTime=False,
    ) -> None:
        if not dt and skipEmpty:
            return
        if dt is None:
            self.buildText(tag, "", skipEmpty)
        else:
            utc_offset = dt.utcoffset()

            format = "%Y%m%d"
            if dt.time() != time.min or utc_offset or not omitEmptyTime:
                format += "%H%M%S"
            if dt.microsecond or utc_offset:
                format += f".{(dt.microsecond // 1000):03d}"
            if utc_offset is not None:
                format += f"[{utc_offset.total_seconds() / 3600}]"
            self.buildText(tag, dt.strftime(format))

    def buildAmount(
        self,
        tag: str,
        amount: Optional[Decimal],
        skipEmpty: bool = True,
        precision: Optional[int] = None,
    ) -> None:
        if amount is None and skipEmpty:
            return
        if amount is None:
            self.buildText(tag, "", skipEmpty)
        else:
            finite = (
                amount.is_finite() if isinstance(amount, Decimal) else isfinite(amount)
            )
            if not finite:
                raise ValidationError("Non-finite amount in %s" % tag, self.statement)
            if precision is None:
                precision = self.default_float_precision

            self.buildText(tag, "{0:.{precision}f}".format(amount, precision=precision))
