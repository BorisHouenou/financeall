#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# start-dev.sh — Start a local Hyperledger Besu node for Financeall dev
#
# Prerequisites:
#   - Besu installed and on PATH  (https://besu.hyperledger.org)
#   - OR: just use docker-compose up besu (recommended)
#
# Usage (bare metal):
#   chmod +x infra/besu/start-dev.sh
#   ./infra/besu/start-dev.sh
# ---------------------------------------------------------------------------

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA_DIR="${SCRIPT_DIR}/data"
GENESIS="${SCRIPT_DIR}/genesis.json"
CONFIG="${SCRIPT_DIR}/config.toml"

# Create data directory if it doesn't exist
mkdir -p "${DATA_DIR}"

echo "========================================="
echo " Financeall — Hyperledger Besu Dev Node"
echo " Chain ID : 1337"
echo " Consensus: IBFT 2.0 (2-second blocks)"
echo " HTTP RPC : http://localhost:8545"
echo " WS RPC   : ws://localhost:8546"
echo " GraphQL  : http://localhost:8547/graphql"
echo "========================================="
echo ""

# Check that besu is available
if ! command -v besu &>/dev/null; then
  echo "ERROR: 'besu' not found on PATH."
  echo "Install from https://besu.hyperledger.org/en/stable/public-networks/get-started/install/"
  echo ""
  echo "Or run the full stack via Docker Compose:"
  echo "  docker compose up besu"
  exit 1
fi

exec besu \
  --config-file="${CONFIG}" \
  --genesis-file="${GENESIS}" \
  --data-path="${DATA_DIR}" \
  --logging=INFO
