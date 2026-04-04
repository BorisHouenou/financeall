# Financeall Disaster Recovery Runbook

## Overview

| Metric | Target |
|--------|--------|
| RPO (Recovery Point Objective) | ≤ 15 minutes |
| RTO (Recovery Time Objective) | ≤ 1 hour |
| Backup frequency | Daily (02:30 UTC), chain snapshots every 6h |
| Backup retention | 7 days local, 90 days S3 |
| Minimum validators for consensus | 4 of 5 (IBFT 2.0) |

## Architecture

```
Site A (Cotonou Primary)    validator1 + validator2
Site B (Porto-Novo)         validator3 + validator4
Site C (Parakou / DR)       validator5
```

IBFT 2.0 requires ⌊2/3 × N⌋ + 1 = 4 validators to produce blocks.
The network tolerates up to 1 full site going offline.

---

## Scenario 1: Single Validator Failure

1. Detect: Grafana alert on `besu_blockchain_height` stalling.
2. `docker compose -f docker-compose.ha.yml restart besu-validatorN`
3. Wait for sync: `curl http://localhost:854X/eth/v1/health`
4. Verify peer count: `curl -X POST http://localhost:854X -d '{"method":"net_peerCount","params":[],"id":1}' -H 'Content-Type: application/json'`

Expected: block production resumes within 10 seconds of restart.

---

## Scenario 2: Full Site Failure (e.g., Site A goes offline)

1. Verify remaining validators (3, 4, 5) are producing blocks.
   - With 3 validators, IBFT 2.0 cannot achieve consensus (needs 4).
   - **Immediate action:** promote Site C validator5 and spin up emergency validator on Site B.
2. To add a new validator:
   ```bash
   # On any running validator RPC:
   curl -X POST http://localhost:8548 \
     -d '{"method":"ibft_proposeValidatorVote","params":["NEW_ADDRESS",true],"id":1}' \
     -H 'Content-Type: application/json'
   ```
3. Majority vote required (3 of 4 remaining validators must propose).
4. Once 4 validators online, block production resumes.

---

## Scenario 3: Full Platform Recovery from Backup

### Step 1: Restore PostgreSQL
```bash
# Decrypt backup
openssl enc -aes-256-cbc -pbkdf2 -iter 100000 -d \
  -pass "pass:$BACKUP_ENCRYPTION_KEY" \
  -in postgres-financeall-TIMESTAMP.sql.gz.enc \
  -out postgres-financeall.sql.gz

# Restore
gunzip < postgres-financeall.sql.gz | psql -h $PG_HOST -U financeall financeall
```

### Step 2: Restore Besu Chain Data
```bash
# Decrypt snapshot
openssl enc -aes-256-cbc -pbkdf2 -iter 100000 -d \
  -pass "pass:$BACKUP_ENCRYPTION_KEY" \
  -in besu-chain-TIMESTAMP.tar.gz.enc \
  -out besu-chain.tar.gz

# Extract to data directory
tar -xzf besu-chain.tar.gz -C /var/financeall/besu-data/

# Restart validators
docker compose -f docker-compose.ha.yml up -d besu-validator1 besu-validator2 ...
```

### Step 3: Verify Chain Integrity
```bash
# Check block height on all validators
for port in 8545 8547 8548 8549 8550; do
  echo -n "Validator :$port — block: "
  curl -s -X POST "http://localhost:$port" \
    -d '{"method":"eth_blockNumber","params":[],"id":1}' \
    -H 'Content-Type: application/json' | jq -r '.result'
done

# Verify validators agree on same block hash at height H
```

### Step 4: Run Smoke Tests
```bash
cd /path/to/financeall && npx hardhat test --grep "Deployment"
```

### Step 5: Re-enable traffic
```bash
# Update load balancer to point to recovered validators
# Re-enable /health endpoint in backend
# Notify BCEAO of restored service
```

---

## Backup Schedule (K8s CronJobs)

```yaml
# Daily full backup: 02:30 UTC
schedule: "30 2 * * *"
command: /scripts/backup.sh

# Chain-only snapshot: every 6 hours
schedule: "0 */6 * * *"
command: /scripts/backup.sh --chain-only
```

---

## Contact List

| Role | Contact | Available |
|------|---------|-----------|
| Lead SRE | ops@financeall.bj | 24/7 |
| BCEAO Technology Division | si@bceao.int | Business hours |
| Besu Support | hyperledger-besu@lists.hyperledger.org | Community |

---

## Post-Incident

After any incident with blockchain state impact:
1. File incident report to BCEAO within 2 hours (regulatory requirement)
2. Audit transaction log for the affected window
3. Cross-reference on-chain events with PostgreSQL `orders` and `transactions` tables
4. Issue `camt.052` report for the affected settlement day
