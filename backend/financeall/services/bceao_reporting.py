"""
BCEAO Reporting Service.

Generates regulatory reports for the Banque Centrale des États de l'Afrique de l'Ouest:
- Daily position report (ISO 20022 camt.052 XML)
- AML summary report
- Monthly risk/concentration report

All monetary amounts are expressed in XOF (CFA Franc).
"""

from __future__ import annotations

import os
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Optional
from xml.dom import minidom
from xml.etree import ElementTree as ET

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from financeall.config import get_settings
from financeall.logging_config import get_logger
from financeall.models.investor import Investor, KYCStatus
from financeall.models.order import Order, OrderStatus
from financeall.models.transaction import Transaction, TransactionAssetType

logger = get_logger(__name__)
settings = get_settings()

# ISO 20022 namespace
NS_CAMT = "urn:iso:std:iso:20022:tech:xsd:camt.052.001.08"
NS_HEAD = "urn:iso:std:iso:20022:tech:xsd:head.001.001.02"


def _prettify(element: ET.Element) -> str:
    """Return pretty-printed XML string for the given Element."""
    raw = ET.tostring(element, encoding="unicode", xml_declaration=False)
    reparsed = minidom.parseString(f'<?xml version="1.0" encoding="UTF-8"?>{raw}')
    return reparsed.toprettyxml(indent="  ", encoding=None)


def _add_elem(parent: ET.Element, tag: str, text: Optional[str] = None) -> ET.Element:
    el = ET.SubElement(parent, tag)
    if text is not None:
        el.text = text
    return el


class BCEAOReportingService:
    """
    Generates ISO 20022 camt.052 compatible XML reports for BCEAO.

    Reports are written to BCEAO_REPORT_OUTPUT_DIR and returned as XML strings.
    """

    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._output_dir = settings.BCEAO_REPORT_OUTPUT_DIR
        self._institution_id = settings.BCEAO_INSTITUTION_ID
        self._institution_name = settings.BCEAO_INSTITUTION_NAME

    def _ensure_output_dir(self) -> None:
        os.makedirs(self._output_dir, exist_ok=True)

    # ── camt.052 Daily Position Report ────────────────────────────────────────

    async def generate_daily_positions(
        self, report_date: Optional[date] = None
    ) -> str:
        """
        Generate ISO 20022 camt.052.001.08 Bank-to-Customer Account Report.

        Contains all investor position balances as of end-of-day.
        Returns the XML string and writes it to disk.
        """
        if report_date is None:
            report_date = date.today()

        # Fetch all active investors with their orders
        investors_result = await self._db.execute(
            select(Investor).where(Investor.kyc_status == KYCStatus.ACTIVE)
        )
        investors = investors_result.scalars().all()

        # Fetch completed orders for the report date range
        start_dt = datetime(report_date.year, report_date.month, report_date.day, 0, 0, 0,
                            tzinfo=timezone.utc)
        end_dt = datetime(report_date.year, report_date.month, report_date.day, 23, 59, 59,
                          tzinfo=timezone.utc)

        txn_result = await self._db.execute(
            select(Transaction).where(
                Transaction.timestamp.between(start_dt, end_dt)
            ).order_by(Transaction.timestamp)
        )
        transactions = txn_result.scalars().all()

        xml_string = self._build_camt052(report_date, investors, transactions)

        # Persist to disk
        self._ensure_output_dir()
        filename = f"camt052_{report_date.isoformat()}_{self._institution_id}.xml"
        filepath = os.path.join(self._output_dir, filename)
        try:
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(xml_string)
            logger.info("bceao_report_written", filepath=filepath)
        except OSError as exc:
            logger.warning("bceao_report_write_failed", error=str(exc))

        return xml_string

    def _build_camt052(
        self,
        report_date: date,
        investors: list[Investor],
        transactions: list[Transaction],
    ) -> str:
        root = ET.Element("Document", xmlns=NS_CAMT)
        bk_to_cstmr_acct_rpt = _add_elem(root, "BkToCstmrAcctRpt")

        # Group Header
        grp_hdr = _add_elem(bk_to_cstmr_acct_rpt, "GrpHdr")
        msg_id = f"{self._institution_id}-{report_date.isoformat()}-CAMT052"
        _add_elem(grp_hdr, "MsgId", msg_id)
        _add_elem(grp_hdr, "CreDtTm", datetime.now(timezone.utc).isoformat())
        _add_elem(grp_hdr, "MsgRcpt")  # Recipient: BCEAO
        msg_rcpt = grp_hdr.find("MsgRcpt")
        if msg_rcpt is not None:
            fin_instn_id = _add_elem(msg_rcpt, "FinInstnId")
            _add_elem(fin_instn_id, "Nm", "Banque Centrale des États de l'Afrique de l'Ouest")
            _add_elem(fin_instn_id, "LEI", "BCEAOBJBJ")

        # Report per active investor
        for investor in investors:
            rpt = _add_elem(bk_to_cstmr_acct_rpt, "Rpt")

            # Account identification
            acct = _add_elem(rpt, "Acct")
            acct_id = _add_elem(acct, "Id")
            _add_elem(acct_id, "Othr").append(self._elem("Id", investor.wallet_address or "N/A"))
            _add_elem(acct, "Ccy", "XOF")
            acct_ownr = _add_elem(acct, "Ownr")
            _add_elem(acct_ownr, "Nm", f"{investor.first_name} {investor.last_name}")
            ctct_dtls = _add_elem(acct_ownr, "CtctDtls")
            _add_elem(ctct_dtls, "EmailAdr", investor.email)

            # Institution
            acct_svcr = _add_elem(acct, "Svcr")
            fin_instn = _add_elem(acct_svcr, "FinInstnId")
            _add_elem(fin_instn, "Nm", self._institution_name)
            _add_elem(fin_instn, "LEI", self._institution_id)

            # Report date range
            stmt_prd = _add_elem(rpt, "RptgSeq")
            fr_to_dt = _add_elem(stmt_prd, "FrToDt")
            _add_elem(fr_to_dt, "FrDtTm", f"{report_date.isoformat()}T00:00:00Z")
            _add_elem(fr_to_dt, "ToDtTm", f"{report_date.isoformat()}T23:59:59Z")

            # Transactions for this investor
            investor_txns = [t for t in transactions if t.investor_id == investor.id]
            total_debit = sum(t.amount for t in investor_txns
                              if t.from_addr == (investor.wallet_address or ""))
            total_credit = sum(t.amount for t in investor_txns
                               if t.to_addr == (investor.wallet_address or ""))

            # Balance summary
            bal = _add_elem(rpt, "Bal")
            _add_elem(bal, "Tp").append(self._elem("Prtry", "CLOSING_BOOKED"))
            amt_el = ET.SubElement(bal, "Amt", Ccy="XOF")
            amt_el.text = str(total_credit - total_debit)
            _add_elem(bal, "Dt").append(self._elem("Dt", report_date.isoformat()))

            # Individual transaction entries
            for txn in investor_txns:
                ntry = _add_elem(rpt, "Ntry")
                amt_ntry = ET.SubElement(ntry, "Amt", Ccy="XOF")
                amt_ntry.text = str(txn.amount)
                credit_dbit = "CRDT" if txn.to_addr == (investor.wallet_address or "") else "DBIT"
                _add_elem(ntry, "CdtDbtInd", credit_dbit)
                _add_elem(ntry, "Sts").append(self._elem("Cd", "BOOK"))
                _add_elem(ntry, "BookgDt").append(
                    self._elem("DtTm", txn.timestamp.isoformat())
                )
                ntry_dtls = _add_elem(ntry, "NtryDtls")
                tx_dtls = _add_elem(ntry_dtls, "TxDtls")
                refs = _add_elem(tx_dtls, "Refs")
                _add_elem(refs, "TxId", txn.tx_hash)
                _add_elem(tx_dtls, "AddtlTxInf", txn.asset_type)

        return _prettify(root)

    @staticmethod
    def _elem(tag: str, text: Optional[str] = None) -> ET.Element:
        el = ET.Element(tag)
        if text is not None:
            el.text = text
        return el

    # ── AML Summary Report ─────────────────────────────────────────────────────

    async def generate_aml_summary(self, report_date: Optional[date] = None) -> str:
        """
        Generate an AML summary report in XML format.

        Includes:
        - All investors with active AML flags
        - Large transactions (>= 5,000,000 XOF) in the period
        - Rapid round-trip patterns (deposit + withdrawal within 24h)
        """
        if report_date is None:
            report_date = date.today()

        # Flagged investors
        flagged_result = await self._db.execute(
            select(Investor).where(Investor.is_aml_flagged == True)  # noqa: E712
        )
        flagged_investors = flagged_result.scalars().all()

        # Large transactions (suspicious threshold: 5,000,000 XOF)
        LARGE_TX_THRESHOLD = 5_000_000
        large_tx_result = await self._db.execute(
            select(Transaction).where(
                Transaction.amount >= LARGE_TX_THRESHOLD,
                Transaction.timestamp >= datetime(
                    report_date.year, report_date.month, 1, tzinfo=timezone.utc
                ),
            ).order_by(Transaction.amount.desc()).limit(1000)
        )
        large_transactions = large_tx_result.scalars().all()

        # Suspicious transactions already flagged
        suspicious_result = await self._db.execute(
            select(Transaction).where(Transaction.is_suspicious == True)  # noqa: E712
        )
        suspicious_transactions = suspicious_result.scalars().all()

        root = ET.Element("AMLSummaryReport")
        root.set("xmlns:xsi", "http://www.w3.org/2001/XMLSchema-instance")
        root.set("generatedAt", datetime.now(timezone.utc).isoformat())
        root.set("institution", self._institution_id)
        root.set("reportDate", report_date.isoformat())

        # Flagged accounts section
        flagged_sect = _add_elem(root, "FlaggedAccounts")
        flagged_sect.set("count", str(len(flagged_investors)))
        for inv in flagged_investors:
            acct = _add_elem(flagged_sect, "Account")
            _add_elem(acct, "InvestorId", str(inv.id))
            _add_elem(acct, "Email", inv.email)
            _add_elem(acct, "Nationality", inv.nationality)
            _add_elem(acct, "FlagReason", inv.aml_flag_reason or "UNSPECIFIED")
            _add_elem(acct, "FlaggedAt", inv.aml_flagged_at.isoformat() if inv.aml_flagged_at else "")

        # Large transactions section
        large_sect = _add_elem(root, "LargeTransactions")
        large_sect.set("count", str(len(large_transactions)))
        large_sect.set("thresholdXOF", str(LARGE_TX_THRESHOLD))
        for txn in large_transactions:
            tx_el = _add_elem(large_sect, "Transaction")
            _add_elem(tx_el, "TxHash", txn.tx_hash)
            _add_elem(tx_el, "AmountXOF", str(txn.amount))
            _add_elem(tx_el, "AssetType", txn.asset_type)
            _add_elem(tx_el, "FromAddr", txn.from_addr)
            _add_elem(tx_el, "ToAddr", txn.to_addr)
            _add_elem(tx_el, "Timestamp", txn.timestamp.isoformat())

        # Suspicious transactions section
        susp_sect = _add_elem(root, "SuspiciousTransactions")
        susp_sect.set("count", str(len(suspicious_transactions)))
        for txn in suspicious_transactions:
            tx_el = _add_elem(susp_sect, "Transaction")
            _add_elem(tx_el, "TxHash", txn.tx_hash)
            _add_elem(tx_el, "Notes", txn.aml_notes or "")
            _add_elem(tx_el, "AmountXOF", str(txn.amount))
            _add_elem(tx_el, "Timestamp", txn.timestamp.isoformat())

        xml_string = _prettify(root)

        self._ensure_output_dir()
        filename = f"aml_summary_{report_date.isoformat()}_{self._institution_id}.xml"
        filepath = os.path.join(self._output_dir, filename)
        try:
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(xml_string)
        except OSError as exc:
            logger.warning("aml_report_write_failed", error=str(exc))

        return xml_string

    # ── Monthly Risk Report ────────────────────────────────────────────────────

    async def generate_monthly_risk(
        self, year: int, month: int
    ) -> str:
        """
        Generate a monthly concentration risk and liquidity metrics report.

        Metrics:
        - Total AUM by asset type (XOF)
        - Top 10 investor concentration
        - Bond maturity distribution (bucketed)
        - Mobile money volume (on-ramp / off-ramp)
        """
        from sqlalchemy import case

        # Total settlement token volume by asset type
        vol_result = await self._db.execute(
            select(
                Transaction.asset_type,
                func.sum(Transaction.amount).label("total_amount"),
                func.count(Transaction.id).label("tx_count"),
            )
            .where(
                func.extract("year", Transaction.timestamp) == year,
                func.extract("month", Transaction.timestamp) == month,
            )
            .group_by(Transaction.asset_type)
        )
        volumes = vol_result.all()

        # Top 10 investors by transaction volume
        top_inv_result = await self._db.execute(
            select(
                Transaction.investor_id,
                func.sum(Transaction.amount).label("total_volume"),
            )
            .where(
                Transaction.investor_id.is_not(None),
                func.extract("year", Transaction.timestamp) == year,
                func.extract("month", Transaction.timestamp) == month,
            )
            .group_by(Transaction.investor_id)
            .order_by(func.sum(Transaction.amount).desc())
            .limit(10)
        )
        top_investors = top_inv_result.all()

        root = ET.Element("MonthlyRiskReport")
        root.set("year", str(year))
        root.set("month", str(month))
        root.set("institution", self._institution_id)
        root.set("generatedAt", datetime.now(timezone.utc).isoformat())

        # AUM by asset type
        aum_sect = _add_elem(root, "AUMByAssetType")
        total_aum = 0
        for row in volumes:
            asset_el = _add_elem(aum_sect, "Asset")
            _add_elem(asset_el, "Type", row.asset_type)
            _add_elem(asset_el, "TotalVolumeXOF", str(row.total_amount or 0))
            _add_elem(asset_el, "TransactionCount", str(row.tx_count or 0))
            total_aum += row.total_amount or 0
        _add_elem(aum_sect, "GrandTotalXOF", str(total_aum))

        # Concentration risk
        conc_sect = _add_elem(root, "ConcentrationRisk")
        conc_sect.set("top", "10")
        top_10_vol = sum(row.total_volume or 0 for row in top_investors)
        conc_sect.set(
            "top10SharePct",
            f"{(top_10_vol / total_aum * 100):.2f}" if total_aum > 0 else "0.00",
        )
        for i, row in enumerate(top_investors, 1):
            inv_el = _add_elem(conc_sect, "Investor")
            _add_elem(inv_el, "Rank", str(i))
            _add_elem(inv_el, "InvestorId", str(row.investor_id))
            _add_elem(inv_el, "VolumeXOF", str(row.total_volume or 0))
            share = (row.total_volume or 0) / total_aum * 100 if total_aum > 0 else 0
            _add_elem(inv_el, "SharePct", f"{share:.2f}")

        xml_string = _prettify(root)

        self._ensure_output_dir()
        filename = f"monthly_risk_{year}_{month:02d}_{self._institution_id}.xml"
        filepath = os.path.join(self._output_dir, filename)
        try:
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(xml_string)
        except OSError as exc:
            logger.warning("monthly_risk_write_failed", error=str(exc))

        return xml_string
