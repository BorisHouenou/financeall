#!/usr/bin/env bash
# Financeall — Daily Encrypted Besu Chain Snapshot + PostgreSQL Backup
#
# Designed to run as a CronJob (02:30 UTC) or as a standalone script.
# Backs up:
#   1. Besu chain data (tar + AES-256 encrypt)
#   2. PostgreSQL dump (pg_dump + gzip + AES-256 encrypt)
#
# Env vars required:
#   BACKUP_ENCRYPTION_KEY   — 32-char passphrase for symmetric AES encryption
#   BACKUP_S3_BUCKET        — S3 bucket name (or empty for local-only)
#   BESU_DATA_PATH          — path to Besu data directory
#   DATABASE_URL            — postgresql+asyncpg://... or pg conn string
#   POSTGRES_HOST/USER/DB   — alternative to DATABASE_URL
#
# Retention: local backups older than 7 days are pruned automatically.

set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/var/financeall/backups}"
TIMESTAMP=$(date -u +"%Y%m%dT%H%M%SZ")
RETENTION_DAYS="${RETENTION_DAYS:-7}"
ENCRYPTION_KEY="${BACKUP_ENCRYPTION_KEY:-}"
S3_BUCKET="${BACKUP_S3_BUCKET:-}"
BESU_DATA="${BESU_DATA_PATH:-/data}"
PG_HOST="${POSTGRES_HOST:-postgres}"
PG_USER="${POSTGRES_USER:-financeall}"
PG_DB="${POSTGRES_DB:-financeall}"

# ── Helpers ───────────────────────────────────────────────────────────────────

log() { echo "[$(date -u +%H:%M:%S)] $*"; }
fail() { log "ERROR: $*"; exit 1; }

require_env() {
    [[ -n "${!1:-}" ]] || fail "Environment variable $1 is not set"
}

require_env BACKUP_ENCRYPTION_KEY

mkdir -p "$BACKUP_DIR"

# ── 1. Besu chain snapshot ────────────────────────────────────────────────────

log "Starting Besu chain snapshot..."
CHAIN_ARCHIVE="$BACKUP_DIR/besu-chain-$TIMESTAMP.tar.gz"
CHAIN_ENCRYPTED="$CHAIN_ARCHIVE.enc"

tar -czf "$CHAIN_ARCHIVE" -C "$(dirname "$BESU_DATA")" "$(basename "$BESU_DATA")" 2>/dev/null \
    || { log "WARNING: Besu data directory $BESU_DATA not found — skipping chain backup"; CHAIN_ARCHIVE=""; }

if [[ -n "$CHAIN_ARCHIVE" && -f "$CHAIN_ARCHIVE" ]]; then
    openssl enc -aes-256-cbc -pbkdf2 -iter 100000 \
        -pass "pass:$ENCRYPTION_KEY" \
        -in "$CHAIN_ARCHIVE" -out "$CHAIN_ENCRYPTED"
    rm -f "$CHAIN_ARCHIVE"
    log "Chain snapshot encrypted: $CHAIN_ENCRYPTED ($(du -sh "$CHAIN_ENCRYPTED" | cut -f1))"
fi

# ── 2. PostgreSQL dump ────────────────────────────────────────────────────────

log "Starting PostgreSQL backup..."
PG_DUMP="$BACKUP_DIR/postgres-$PG_DB-$TIMESTAMP.sql.gz"
PG_ENCRYPTED="$PG_DUMP.enc"

PGPASSWORD="${POSTGRES_PASSWORD:-}" \
    pg_dump -h "$PG_HOST" -U "$PG_USER" "$PG_DB" \
    | gzip > "$PG_DUMP" \
    || fail "pg_dump failed"

openssl enc -aes-256-cbc -pbkdf2 -iter 100000 \
    -pass "pass:$ENCRYPTION_KEY" \
    -in "$PG_DUMP" -out "$PG_ENCRYPTED"
rm -f "$PG_DUMP"
log "PostgreSQL dump encrypted: $PG_ENCRYPTED ($(du -sh "$PG_ENCRYPTED" | cut -f1))"

# ── 3. Upload to S3 ───────────────────────────────────────────────────────────

if [[ -n "$S3_BUCKET" ]]; then
    log "Uploading to s3://$S3_BUCKET/backups/$TIMESTAMP/ ..."
    for f in "$BACKUP_DIR"/*"$TIMESTAMP"*.enc; do
        aws s3 cp "$f" "s3://$S3_BUCKET/backups/$TIMESTAMP/$(basename "$f")" \
            --storage-class STANDARD_IA \
            --server-side-encryption AES256
    done
    log "S3 upload complete."
else
    log "S3_BUCKET not set — local backup only"
fi

# ── 4. Prune old local backups ────────────────────────────────────────────────

log "Pruning backups older than $RETENTION_DAYS days..."
find "$BACKUP_DIR" -name "*.enc" -mtime "+$RETENTION_DAYS" -delete
log "Pruning complete."

# ── 5. Verify backup integrity ────────────────────────────────────────────────

log "Verifying encrypted files..."
for f in "$BACKUP_DIR"/*"$TIMESTAMP"*.enc; do
    openssl enc -aes-256-cbc -pbkdf2 -iter 100000 -d \
        -pass "pass:$ENCRYPTION_KEY" \
        -in "$f" -out /dev/null 2>&1 \
        && log "  OK: $(basename "$f")" \
        || fail "Integrity check FAILED for $f"
done

log "Backup complete. Timestamp: $TIMESTAMP"
