# Phase 3: wCBDC Migration Guide

## Overview

When the BCEAO issues wholesale CBDC (wCBDC) — expected in Phase 3 of the
STAR-UEMOA modernisation roadmap — the Financeall fXOF settlement token must
be replaced or bridged.

This document describes the upgrade path using the `SettlementTokenV2`
UUPS-upgradeable proxy contract.

---

## Current Architecture (Phase 1–2)

```
Investors → fXOF (SettlementToken.sol) → Besu IBFT 2.0
                    ↑
              Issuing Bank mints/burns
              (backed by commercial bank deposit)
```

## Phase 3 Target Architecture

```
Investors → fXOF Proxy → SettlementTokenV3 (wCBDC bridge)
                                  ↓
                         BCEAO wCBDC contract
                         (official wholesale CBDC)
```

---

## Migration Steps

### Step 1: BCEAO Publishes wCBDC Contract Address

BCEAO will announce:
- `wCBDC_ADDRESS` — official contract on the WAEMU shared ledger
- `BRIDGE_ADDRESS` — interop bridge (if on separate chain)
- Migration deadline (expect 6-month notice)

### Step 2: Deploy SettlementTokenV2 Proxy (if not already done)

```bash
GOVERNANCE_ADDRESS=0x... \
KYC_REGISTRY_ADDRESS=0x... \
ISSUING_BANK_ADDRESS=0x... \
npx hardhat run scripts/deploy-proxy.ts --network besu-prod
```

This deploys the UUPS proxy. The proxy address becomes the new fXOF address.

**If SettlementToken (V1, non-upgradeable) is currently live:**
1. Freeze all accounts in V1: `governance.executeProposal(FREEZE_ALL_ID)`
2. Snapshot balances: `scripts/snapshot-balances.ts`
3. Mint equivalent balances in V2 proxy (issuing bank)
4. Update `SETTLEMENT_TOKEN_ADDRESS` everywhere

### Step 3: Develop SettlementTokenV3 (wCBDC wrapper)

Create `contracts/upgradeable/SettlementTokenV3.sol` that:
- Inherits from `SettlementTokenV2`
- Overrides `mint()` to call `wCBDCBridge.deposit(to, amount)`
- Overrides `burn()` to call `wCBDCBridge.withdraw(from, amount)`
- Maintains the same ERC-20 interface so no frontend changes needed

### Step 4: Governance Approval

The upgrade requires 2-of-3 multisig approval:
```solidity
// Propose upgrade (any of BCEAO, MoF, Commission Bancaire)
governance.proposeUpgrade(proxyAddress, newImplementationAddress);

// Second signatory approves
governance.approveProposal(proposalId);

// Execute (after 48h timelock)
governance.executeProposal(proposalId);
```

### Step 5: Execute Upgrade

```bash
PROXY_ADDRESS=0x... \
NEW_IMPL_ADDRESS=0x... \
npx hardhat run scripts/upgrade-proxy.ts --network besu-prod
```

This calls `proxy.upgradeTo(newImpl)` which is authorized by GovernanceController.

### Step 6: Set wCBDC Bridge

```bash
# Call via governance proposal
settlementTokenV2.setWCBDCBridge(BRIDGE_ADDRESS);
```

### Step 7: Smoke Test

```bash
# Verify proxy still works
npx hardhat test test/SettlementToken.test.ts --network besu-prod
# Verify bridge minting
npx hardhat run scripts/verify-bridge.ts --network besu-prod
```

---

## Rollback Plan

If Phase 3 is cancelled or delayed:
- The V2 proxy continues operating identically to V1
- `wcbdcBridge` remains `address(0)` — no delegation occurs
- No functional changes are required

---

## Storage Layout Compatibility

| Slot | Variable | V1 | V2 |
|------|----------|----|----|
| 0 | governance | ✓ | ✓ |
| 1 | kycRegistry | ✓ | ✓ |
| 2 | issuingBank | ✓ | ✓ |
| 3 | _frozen | ✓ | ✓ |
| 4 | _governanceTransferActive | ✓ | ✓ |
| 5 | wcbdcBridge | — | ✓ (NEW) |

**Important:** V3 must append state after slot 5. Never reorder or remove slots.

Use `@openzeppelin/upgrades-core` to validate storage compatibility before deploying:
```bash
npx hardhat check-upgrade SettlementTokenV3 --proxy 0xPROXY_ADDRESS
```

---

## Timeline Assumptions

| Phase | Event |
|-------|-------|
| 2024–2025 | Financeall Phase 1: fXOF (non-upgradeable SettlementToken) |
| 2025–2026 | Financeall Phase 2: fXOF V2 proxy deployed in parallel |
| 2026+ | BCEAO wCBDC launch → V3 upgrade |

BCEAO published target: 2027 for WAEMU-wide wCBDC rollout.
