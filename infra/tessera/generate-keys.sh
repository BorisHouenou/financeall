#!/usr/bin/env bash
# Generate Tessera key pair for a node.
# Usage: ./generate-keys.sh <node-name>
# Output: <node-name>.pub and <node-name>.key in the current directory.
set -euo pipefail

NODE="${1:-tessera1}"
OUTDIR="$(dirname "$0")/keys"
mkdir -p "$OUTDIR"

docker run --rm \
  -v "$OUTDIR":/keys \
  quorumengineering/tessera:latest \
  -keygen \
  -filename "/keys/${NODE}"

echo "Keys generated:"
echo "  Public:  $OUTDIR/${NODE}.pub"
echo "  Private: $OUTDIR/${NODE}.key"
echo ""
echo "Export to env before starting Tessera:"
echo "  export TESSERA_PUBLIC_KEY=\$(cat $OUTDIR/${NODE}.pub)"
echo "  export TESSERA_PRIVATE_KEY=\$(cat $OUTDIR/${NODE}.key | jq -r .data.bytes)"
