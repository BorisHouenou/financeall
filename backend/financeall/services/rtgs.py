"""
STAR-UEMOA RTGS Integration Service.

STAR-UEMOA (Système de Transfert Automatisé et de Règlement) is the real-time
gross settlement system operated by BCEAO across the WAEMU zone.

This service handles:
  Phase 1 — ISO 20022 batch file submission (pacs.008.001.08 credit transfers)
  Phase 3 — Real-time payment initiation (future — stub now)

Workflow:
  1. Financeall collects settlement obligations (DvP, coupon, redemption)
  2. Batches them into ISO 20022 pacs.008 XML
  3. Submits via SFTP drop to BCEAO STAR gateway (or HTTPS API in Phase 3)
  4. Receives acknowledgement (pain.002) and reconciles on-chain

ISO 20022 message types used:
  pacs.008.001.08  — FI to FI customer credit transfer
  pain.002.001.12  — Payment status report (acknowledgment / rejection)
  camt.052.001.08  — Bank to customer account report (already in bceao_reporting.py)

Reference: https://www.bceao.int/sites/default/files/2023-02/STAR-UEMOA_Interface_Specification_v3.2.pdf
"""

from __future__ import annotations

import io
import os
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional
from xml.etree import ElementTree as ET
from xml.etree.ElementTree import Element, SubElement

from financeall.config import get_settings
from financeall.logging_config import get_logger

logger = get_logger(__name__)
settings = get_settings()

# ── XML namespaces ─────────────────────────────────────────────────────────────

NS_PACS008 = "urn:iso:std:iso:20022:tech:xsd:pacs.008.001.08"
NS_HEAD = "urn:iso:std:iso:20022:tech:xsd:head.001.001.02"

# ── Data structures ────────────────────────────────────────────────────────────


@dataclass
class RTGSParty:
    """Minimal STAR-UEMOA party identifier."""

    bic: str               # BIC/SWIFT (8 or 11 chars)
    iban: str              # IBAN of the account
    name: str
    country: str = "BJ"   # ISO 3166-1 alpha-2


@dataclass
class RTGSCreditTransfer:
    """One credit transfer instruction (one line in the batch)."""

    end_to_end_id: str           # Unique per transaction, max 35 chars
    amount_xof: Decimal          # In XOF (integer at platform level)
    debtor: RTGSParty
    creditor: RTGSParty
    remittance_info: str         # Free text up to 140 chars
    settlement_date: date        # Requested value date


@dataclass
class RTGSBatch:
    """
    A pacs.008 batch message containing 1-N credit transfers.

    msg_id is generated automatically; set manually only for replay/idempotency.
    """

    transfers: list[RTGSCreditTransfer] = field(default_factory=list)
    msg_id: str = field(default_factory=lambda: str(uuid.uuid4()).replace("-", "")[:35])
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def total_amount(self) -> Decimal:
        return sum(t.amount_xof for t in self.transfers)

    @property
    def ctrl_sum(self) -> str:
        return f"{self.total_amount:.2f}"


@dataclass
class RTGSSubmissionResult:
    msg_id: str
    submitted_at: datetime
    status: str              # "accepted" | "pending" | "rejected" | "stub"
    pain_002_ref: Optional[str] = None
    error: Optional[str] = None


# ── ISO 20022 XML Builder ──────────────────────────────────────────────────────


def _register_ns() -> None:
    ET.register_namespace("", NS_PACS008)
    ET.register_namespace("head", NS_HEAD)


def _el(parent: Element, tag: str, text: Optional[str] = None, ns: str = NS_PACS008) -> Element:
    child = SubElement(parent, f"{{{ns}}}{tag}")
    if text is not None:
        child.text = text
    return child


def build_pacs008_xml(batch: RTGSBatch) -> bytes:
    """
    Build a pacs.008.001.08 XML message for the given batch.

    Returns UTF-8 encoded bytes ready for SFTP drop or HTTPS POST.
    """
    _register_ns()

    root = Element(f"{{{NS_PACS008}}}Document")

    fi_to_fi = _el(root, "FIToFICstmrCdtTrf")

    # Group Header
    grp_hdr = _el(fi_to_fi, "GrpHdr")
    _el(grp_hdr, "MsgId", batch.msg_id[:35])
    _el(grp_hdr, "CreDtTm", batch.created_at.strftime("%Y-%m-%dT%H:%M:%S"))
    _el(grp_hdr, "NbOfTxs", str(len(batch.transfers)))
    _el(grp_hdr, "CtrlSum", batch.ctrl_sum)

    sttlm_inf = _el(grp_hdr, "SttlmInf")
    _el(sttlm_inf, "SttlmMtd", "CLRG")  # Clearing through BCEAO STAR

    # Credit Transfer Transactions
    for txn in batch.transfers:
        cdt_trf = _el(fi_to_fi, "CdtTrfTxInf")

        # Payment ID
        pmt_id = _el(cdt_trf, "PmtId")
        _el(pmt_id, "EndToEndId", txn.end_to_end_id[:35])
        _el(pmt_id, "TxId", txn.end_to_end_id[:35])

        # Amount
        intr_bk_sttlm_amt = _el(cdt_trf, "IntrBkSttlmAmt")
        intr_bk_sttlm_amt.set("Ccy", "XOF")
        intr_bk_sttlm_amt.text = f"{txn.amount_xof:.2f}"

        # Settlement date
        _el(cdt_trf, "IntrBkSttlmDt", txn.settlement_date.isoformat())

        # Debtor
        dbtr = _el(cdt_trf, "Dbtr")
        _el(dbtr, "Nm", txn.debtor.name[:140])
        dbtr_acct = _el(cdt_trf, "DbtrAcct")
        dbtr_acct_id = _el(dbtr_acct, "Id")
        _el(dbtr_acct_id, "IBAN", txn.debtor.iban)

        dbtr_agt = _el(cdt_trf, "DbtrAgt")
        dbtr_agt_fi = _el(dbtr_agt, "FinInstnId")
        _el(dbtr_agt_fi, "BICFI", txn.debtor.bic)

        # Creditor
        cdtr = _el(cdt_trf, "Cdtr")
        _el(cdtr, "Nm", txn.creditor.name[:140])
        cdtr_acct = _el(cdt_trf, "CdtrAcct")
        cdtr_acct_id = _el(cdtr_acct, "Id")
        _el(cdtr_acct_id, "IBAN", txn.creditor.iban)

        cdtr_agt = _el(cdt_trf, "CdtrAgt")
        cdtr_agt_fi = _el(cdtr_agt, "FinInstnId")
        _el(cdtr_agt_fi, "BICFI", txn.creditor.bic)

        # Remittance
        rmt_inf = _el(cdt_trf, "RmtInf")
        _el(rmt_inf, "Ustrd", txn.remittance_info[:140])

    tree = ET.ElementTree(root)
    ET.indent(tree, space="  ")
    buf = io.BytesIO()
    tree.write(buf, encoding="utf-8", xml_declaration=True)
    return buf.getvalue()


# ── SFTP Submission (Phase 1) ──────────────────────────────────────────────────

STAR_SFTP_HOST = os.getenv("STAR_SFTP_HOST", "")
STAR_SFTP_PORT = int(os.getenv("STAR_SFTP_PORT", "22"))
STAR_SFTP_USER = os.getenv("STAR_SFTP_USER", "")
STAR_SFTP_KEY_PATH = os.getenv("STAR_SFTP_KEY_PATH", "/run/secrets/star_sftp_key")
STAR_SFTP_INBOX = os.getenv("STAR_SFTP_INBOX", "/inbox/pacs008/")
STAR_LOCAL_SPOOL = os.getenv("STAR_LOCAL_SPOOL", "/var/financeall/rtgs/spool")


async def _submit_via_sftp(msg_id: str, xml_bytes: bytes) -> RTGSSubmissionResult:
    """
    Upload the pacs.008 XML to the BCEAO STAR SFTP gateway.

    Writes to local spool first for auditability, then uploads.
    Falls back gracefully if paramiko is not installed (Phase 1 not deployed yet).
    """
    import asyncio

    # Write to spool for audit trail
    os.makedirs(STAR_LOCAL_SPOOL, exist_ok=True)
    spool_path = os.path.join(STAR_LOCAL_SPOOL, f"{msg_id}.xml")
    with open(spool_path, "wb") as fh:
        fh.write(xml_bytes)

    logger.info("rtgs_spool_written", msg_id=msg_id, path=spool_path, size=len(xml_bytes))

    if not STAR_SFTP_HOST:
        logger.warning("rtgs_sftp_no_host", msg_id=msg_id, note="STAR_SFTP_HOST not configured — spool-only mode")
        return RTGSSubmissionResult(
            msg_id=msg_id,
            submitted_at=datetime.now(timezone.utc),
            status="pending",
            error="SFTP host not configured; message spooled locally for manual upload.",
        )

    try:
        import paramiko  # type: ignore[import]

        def _do_upload() -> None:
            key = paramiko.RSAKey.from_private_key_file(STAR_SFTP_KEY_PATH)
            transport = paramiko.Transport((STAR_SFTP_HOST, STAR_SFTP_PORT))
            transport.connect(username=STAR_SFTP_USER, pkey=key)
            sftp = paramiko.SFTPClient.from_transport(transport)
            remote_path = f"{STAR_SFTP_INBOX}{msg_id}.xml"
            sftp.putfo(io.BytesIO(xml_bytes), remote_path)
            sftp.close()
            transport.close()

        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, _do_upload)
        logger.info("rtgs_sftp_uploaded", msg_id=msg_id, host=STAR_SFTP_HOST)
        return RTGSSubmissionResult(
            msg_id=msg_id,
            submitted_at=datetime.now(timezone.utc),
            status="accepted",
        )

    except ImportError:
        logger.warning("rtgs_paramiko_missing", msg_id=msg_id)
        return RTGSSubmissionResult(
            msg_id=msg_id,
            submitted_at=datetime.now(timezone.utc),
            status="pending",
            error="paramiko not installed; message spooled locally.",
        )
    except Exception as exc:
        logger.error("rtgs_sftp_failed", msg_id=msg_id, error=str(exc))
        return RTGSSubmissionResult(
            msg_id=msg_id,
            submitted_at=datetime.now(timezone.utc),
            status="rejected",
            error=str(exc),
        )


# ── Phase 3 placeholder: real-time HTTPS API ───────────────────────────────────

async def _submit_via_https(msg_id: str, xml_bytes: bytes) -> RTGSSubmissionResult:
    """
    Phase 3: Real-time HTTPS submission to BCEAO STAR API.

    Not yet available; returns stub result.
    """
    logger.info("rtgs_https_stub", msg_id=msg_id, note="Phase 3 not yet deployed")
    return RTGSSubmissionResult(
        msg_id=msg_id,
        submitted_at=datetime.now(timezone.utc),
        status="stub",
        error="STAR HTTPS API (Phase 3) not yet available.",
    )


# ── Public Service ─────────────────────────────────────────────────────────────


class RTGSService:
    """
    Orchestrates STAR-UEMOA RTGS settlement.

    Usage:
        svc = RTGSService()
        batch = RTGSBatch(transfers=[...])
        result = await svc.submit(batch)
    """

    def __init__(self) -> None:
        self._phase3 = os.getenv("STAR_USE_HTTPS_API", "false").lower() == "true"

    async def submit(self, batch: RTGSBatch) -> RTGSSubmissionResult:
        """Build pacs.008 XML and submit to STAR-UEMOA."""
        if not batch.transfers:
            raise ValueError("Cannot submit an empty RTGS batch")

        xml_bytes = build_pacs008_xml(batch)

        logger.info(
            "rtgs_submit",
            msg_id=batch.msg_id,
            transfer_count=len(batch.transfers),
            total_xof=str(batch.total_amount),
            method="https" if self._phase3 else "sftp",
        )

        if self._phase3:
            return await _submit_via_https(batch.msg_id, xml_bytes)
        return await _submit_via_sftp(batch.msg_id, xml_bytes)

    def build_daily_settlement_batch(
        self,
        obligations: list[dict],
        value_date: Optional[date] = None,
    ) -> RTGSBatch:
        """
        Convert a list of settlement obligations into an RTGSBatch.

        Each obligation dict must have:
          - end_to_end_id: str
          - amount_xof: int | Decimal
          - debtor_bic, debtor_iban, debtor_name
          - creditor_bic, creditor_iban, creditor_name
          - remittance_info: str (optional)
        """
        vd = value_date or date.today()
        transfers = []
        for ob in obligations:
            transfers.append(
                RTGSCreditTransfer(
                    end_to_end_id=ob["end_to_end_id"][:35],
                    amount_xof=Decimal(str(ob["amount_xof"])),
                    debtor=RTGSParty(
                        bic=ob["debtor_bic"],
                        iban=ob["debtor_iban"],
                        name=ob["debtor_name"],
                    ),
                    creditor=RTGSParty(
                        bic=ob["creditor_bic"],
                        iban=ob["creditor_iban"],
                        name=ob["creditor_name"],
                    ),
                    remittance_info=ob.get("remittance_info", "Financeall settlement")[:140],
                    settlement_date=vd,
                )
            )
        return RTGSBatch(transfers=transfers)


def get_rtgs_service() -> RTGSService:
    return RTGSService()
