"""
Consular Document Upload Service.

Handles secure upload and storage of consular registration certificates.

Flow:
  1. Investor uploads scanned PDF/JPEG via multipart POST
  2. Service validates file type, size, and computes SHA-256
  3. File is stored in configured backend (local filesystem or S3-compatible)
  4. SHA-256 digest is returned to caller for on-chain anchoring
  5. Consulate operator reviews and calls /v1/kyc/consular-confirm with the hash

Storage backends:
  - Local filesystem (dev)  — CONSULAR_STORAGE_BACKEND=local
  - S3-compatible (prod)    — CONSULAR_STORAGE_BACKEND=s3

Supported file types: PDF, JPEG, PNG (max 10 MB)
"""

from __future__ import annotations

import hashlib
import io
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from financeall.config import get_settings
from financeall.logging_config import get_logger

logger = get_logger(__name__)
settings = get_settings()

# ── Configuration ──────────────────────────────────────────────────────────────

STORAGE_BACKEND: str = os.getenv("CONSULAR_STORAGE_BACKEND", "local")
LOCAL_UPLOAD_DIR: str = os.getenv("CONSULAR_LOCAL_DIR", "/var/financeall/consular-uploads")
S3_BUCKET: str = os.getenv("CONSULAR_S3_BUCKET", "financeall-consular-docs")
S3_PREFIX: str = os.getenv("CONSULAR_S3_PREFIX", "consular/")
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB

ALLOWED_MIME_TYPES = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
}

# ── Data structures ────────────────────────────────────────────────────────────


@dataclass
class UploadResult:
    sha256_hex: str            # 64-char hex digest — used as certificate_hash for on-chain confirm
    storage_key: str           # Opaque key for internal retrieval (not exposed to client)
    file_size_bytes: int
    content_type: str
    uploaded_at: datetime
    investor_id: str


# ── Validation ─────────────────────────────────────────────────────────────────

def _detect_content_type(data: bytes, declared: Optional[str] = None) -> str:
    """
    Validate declared content type against magic bytes.

    Falls back to declared type if magic check is inconclusive.
    Raises ValueError on known bad types.
    """
    # PDF magic: %PDF
    if data[:4] == b"%PDF":
        return "application/pdf"
    # JPEG magic: FFD8FF
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    # PNG magic: 89504e47
    if data[:4] == b"\x89PNG":
        return "image/png"

    if declared and declared in ALLOWED_MIME_TYPES:
        return declared

    raise ValueError(
        f"Unsupported file type. Only PDF, JPEG, and PNG are accepted. "
        f"Declared content-type: {declared!r}"
    )


def _validate_file(data: bytes, declared_content_type: Optional[str]) -> str:
    """Validate size and type. Returns detected content type."""
    if len(data) == 0:
        raise ValueError("Uploaded file is empty.")
    if len(data) > MAX_FILE_SIZE_BYTES:
        raise ValueError(
            f"File size {len(data):,} bytes exceeds maximum {MAX_FILE_SIZE_BYTES:,} bytes (10 MB)."
        )
    return _detect_content_type(data, declared_content_type)


# ── Storage backends ───────────────────────────────────────────────────────────

def _store_local(storage_key: str, data: bytes) -> None:
    upload_dir = Path(LOCAL_UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    dest = upload_dir / storage_key
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    logger.info("consular_stored_local", path=str(dest), size=len(data))


async def _store_s3(storage_key: str, data: bytes, content_type: str) -> None:
    """
    Upload to S3-compatible storage (MinIO, AWS S3, Cloudflare R2).

    Uses aioboto3 if available; falls back to local storage.
    """
    try:
        import aioboto3  # type: ignore[import]

        session = aioboto3.Session()
        async with session.client(
            "s3",
            endpoint_url=os.getenv("S3_ENDPOINT_URL"),
            aws_access_key_id=os.getenv("S3_ACCESS_KEY"),
            aws_secret_access_key=os.getenv("S3_SECRET_KEY"),
        ) as s3:
            await s3.put_object(
                Bucket=S3_BUCKET,
                Key=f"{S3_PREFIX}{storage_key}",
                Body=data,
                ContentType=content_type,
                ServerSideEncryption="AES256",
                Metadata={"uploaded-by": "financeall"},
            )
        logger.info("consular_stored_s3", bucket=S3_BUCKET, key=storage_key)

    except ImportError:
        logger.warning("consular_s3_aioboto3_missing", key=storage_key, fallback="local")
        _store_local(storage_key, data)
    except Exception as exc:
        logger.error("consular_s3_upload_failed", key=storage_key, error=str(exc))
        raise


# ── Public Service ─────────────────────────────────────────────────────────────


class ConsularUploadService:
    """
    Handles consular document upload, validation, and storage.

    Thread-safe; no shared mutable state.
    """

    async def upload(
        self,
        investor_id: str,
        file_data: bytes,
        declared_content_type: Optional[str] = None,
        original_filename: Optional[str] = None,
    ) -> UploadResult:
        """
        Validate, store, and hash a consular registration document.

        Returns UploadResult with sha256_hex which must be passed back
        to POST /v1/kyc/consular-confirm as certificate_hash.
        """
        content_type = _validate_file(file_data, declared_content_type)

        sha256_hex = hashlib.sha256(file_data).hexdigest()
        ext = ALLOWED_MIME_TYPES[content_type]
        # Partition by investor to avoid flat directory explosion
        storage_key = f"{investor_id}/{sha256_hex}{ext}"

        if STORAGE_BACKEND == "s3":
            await _store_s3(storage_key, file_data, content_type)
        else:
            _store_local(storage_key, file_data)

        result = UploadResult(
            sha256_hex=sha256_hex,
            storage_key=storage_key,
            file_size_bytes=len(file_data),
            content_type=content_type,
            uploaded_at=datetime.now(timezone.utc),
            investor_id=investor_id,
        )

        logger.info(
            "consular_upload_complete",
            investor_id=investor_id,
            sha256=sha256_hex,
            content_type=content_type,
            size=len(file_data),
            backend=STORAGE_BACKEND,
        )
        return result


def get_consular_upload_service() -> ConsularUploadService:
    return ConsularUploadService()
