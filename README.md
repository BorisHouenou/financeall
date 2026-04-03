# Financeall — Benin Tokenized Finance Platform

A full-stack platform for issuing and trading tokenized government bonds,
real-estate SPV shares, and mobile-money-settled instruments on a permissioned
Hyperledger Besu blockchain — built for the West African CFA-franc context
(BCEAO, SYSCOA compliance, RAVIP KYC, ANC land registry).

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          User / Browser                                  │
└──────────────────────────────┬──────────────────────────────────────────┘
                               │ HTTP / WebSocket
                               ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  Next.js Frontend  (port 3000)                                           │
│  • Investor dashboard  • Bond marketplace  • Property tokenization UI   │
│  • MetaMask / WalletConnect integration (chain 1337 dev, prod TBD)      │
└──────────────────────────────┬───────────────────────────────────────────┘
                               │ REST + WebSocket (port 8000)
                               ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  FastAPI Backend  (port 8000)                                            │
│  • KYC/RAVIP integration          • AML flagging engine                 │
│  • Order book & settlement        • Blockchain event indexer            │
│  • JWT auth  • RBAC (BCEAO, MoF, Investor, Operator)                   │
└────────────┬───────────────────────────┬─────────────────────────────────┘
             │ asyncpg                   │ aioredis / async RPC
             ▼                           ▼
┌─────────────────────┐     ┌─────────────────────┐     ┌───────────────────┐
│  PostgreSQL 16      │     │  Redis 7             │     │  Besu Node        │
│  (port 5432)        │     │  (port 6379)         │     │  IBFT 2.0         │
│  investors, orders, │     │  session cache,      │     │  chain 1337       │
│  bonds, properties, │     │  rate limiting,      │     │  HTTP  :8545      │
│  transactions,      │     │  event queues        │     │  WS    :8546      │
│  aml_flags          │     │                      │     │  GraphQL:8547     │
└─────────────────────┘     └─────────────────────┘     └─────────┬─────────┘
                                                                   │ JSON-RPC
                                                    ┌──────────────▼──────────┐
                                                    │  Smart Contracts        │
                                                    │  (Solidity / Hardhat)   │
                                                    │                         │
                                                    │  SettlementToken (XOF)  │
                                                    │  BondToken (ERC-1400)   │
                                                    │  PropertySPV (ERC-1155) │
                                                    │  KYCRegistry            │
                                                    │  Marketplace            │
                                                    │  GovernanceController   │
                                                    └─────────────────────────┘
```

---

## Prerequisites

| Tool | Version | Notes |
|------|---------|-------|
| Docker Desktop | >= 24 | with Compose v2 |
| Node.js | 20 LTS | for contract work |
| Python | 3.12 | backend dev only |
| uv | latest | `pip install uv` |

---

## Quick Start (Local Dev)

### 1. Clone & configure environment

```bash
git clone <repo-url> financeall
cd financeall
cp .env.example .env
# Edit .env if you need to change any defaults
```

### 2. Start the full stack

```bash
docker compose up --build
```

Services started:

| Service | URL |
|---------|-----|
| Frontend | http://localhost:3000 |
| Backend API | http://localhost:8000 |
| API Docs (Swagger) | http://localhost:8000/docs |
| pgAdmin | http://localhost:5050 (admin@financeall.local / admin) |
| Besu JSON-RPC | http://localhost:8545 |
| Besu WebSocket | ws://localhost:8546 |

Wait for all health checks to pass (~30 seconds on first boot).

### 3. Deploy smart contracts

```bash
# In a separate terminal (contracts run against the local Besu node)
npm install
npx hardhat compile
npx hardhat run scripts/deploy.ts --network besu-local
```

The deploy script prints the contract addresses. Copy them into your `.env`:

```
SETTLEMENT_TOKEN_ADDRESS=0x...
BOND_TOKEN_ADDRESS=0x...
PROPERTY_SPV_ADDRESS=0x...
KYC_REGISTRY_ADDRESS=0x...
MARKETPLACE_ADDRESS=0x...
GOVERNANCE_CONTROLLER_ADDRESS=0x...
```

Then restart the backend so it picks up the new addresses:

```bash
docker compose restart backend
```

### 4. Run database migrations manually (optional)

Migrations run automatically on backend startup via `alembic upgrade head`.
To run manually:

```bash
docker compose exec backend alembic upgrade head
```

---

## Production Deployment

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

Key differences from dev:
- pgAdmin is excluded (`dev-only` profile)
- Backend runs with 2 Uvicorn workers, no hot-reload
- Frontend runs `next start` (pre-built static assets)
- All services have `restart: unless-stopped` and memory caps
- Database and Redis ports are not exposed to the host

---

## Project Structure

```
financeall/
├── .github/workflows/ci.yml     # CI pipeline (lint, test, build)
├── .env.example                 # Environment variable reference
├── docker-compose.yml           # Local dev stack
├── docker-compose.prod.yml      # Production overrides
│
├── backend/                     # FastAPI application
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── migrations/
│   │   ├── env.py               # Alembic async env
│   │   └── versions/
│   │       └── 0001_initial.py  # Initial schema
│   └── financeall/              # Python package
│       ├── main.py
│       ├── db/
│       ├── api/
│       ├── services/
│       └── models/
│
├── frontend/                    # Next.js 14 application
│   ├── Dockerfile               # Multi-stage (deps → builder → runner)
│   ├── package.json
│   └── src/
│
├── contracts/                   # Solidity smart contracts
│   ├── GovernanceController.sol
│   └── ...
│
├── scripts/                     # Hardhat deploy / task scripts
│
├── infra/
│   └── besu/
│       ├── genesis.json         # IBFT 2.0 genesis, chain 1337
│       ├── config.toml          # Besu node config
│       └── start-dev.sh         # Bare-metal start script
│
└── test/                        # Hardhat contract tests
```

---

## Environment Variable Reference

### Backend

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `postgresql+asyncpg://financeall:financeall@localhost:5432/financeall` | Async PostgreSQL DSN |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection URL |
| `BESU_RPC_URL` | `http://localhost:8545` | Besu JSON-RPC endpoint |
| `BESU_CHAIN_ID` | `1337` | EVM chain ID |
| `JWT_SECRET` | — | **Change in production** |
| `JWT_ALGORITHM` | `HS256` | JWT signing algorithm |
| `INTERNAL_API_KEY` | — | Service-to-service auth |
| `OPERATOR_PRIVATE_KEY` | Hardhat dev key | Signing key for on-chain ops |
| `BCEAO_PRIVATE_KEY` | — | BCEAO regulatory signer |
| `MOF_PRIVATE_KEY` | — | Ministry of Finance signer |

### Contract Addresses (post-deploy)

| Variable | Description |
|----------|-------------|
| `SETTLEMENT_TOKEN_ADDRESS` | XOF stablecoin contract |
| `BOND_TOKEN_ADDRESS` | Government bond token |
| `PROPERTY_SPV_ADDRESS` | Real-estate SPV shares |
| `KYC_REGISTRY_ADDRESS` | On-chain KYC allowlist |
| `MARKETPLACE_ADDRESS` | Secondary market DEX |
| `GOVERNANCE_CONTROLLER_ADDRESS` | DAO / regulatory governance |

### External APIs

| Variable | Description |
|----------|-------------|
| `RAVIP_API_URL` | Benin national ID verification |
| `RAVIP_CLIENT_ID` | OAuth2 client ID for RAVIP |
| `RAVIP_CLIENT_SECRET` | OAuth2 secret for RAVIP |
| `ANC_API_URL` | Agence Nationale du Cadastre |
| `MTN_API_URL` | MTN Mobile Money API |
| `MOOV_API_URL` | Moov Africa API |

### Frontend

| Variable | Description |
|----------|-------------|
| `NEXT_PUBLIC_API_URL` | Backend base URL (browser-visible) |
| `NEXT_PUBLIC_CHAIN_ID` | EVM chain ID shown to MetaMask |

---

## Database Schema

Six core tables managed by Alembic:

| Table | Purpose |
|-------|---------|
| `investors` | KYC-verified investor profiles (RAVIP, consulate ID) |
| `bonds` | Tokenized government bond registry |
| `properties` | Real-estate SPV token registry |
| `orders` | Buy/sell order book entries |
| `transactions` | Indexed on-chain transaction log |
| `aml_flags` | AML/compliance flag audit trail |

---

## CI Pipeline

GitHub Actions runs on push to `main`/`develop` and PRs to `main`:

1. **lint-contracts** — Hardhat compile
2. **test-contracts** — Hardhat test suite
3. **lint-backend** — ruff check + ruff format
4. **test-backend** — pytest with live PostgreSQL + Redis services
5. **lint-frontend** — TypeScript `tsc --noEmit`
6. **build-frontend** — `next build` with stub env vars

---

## Dev Accounts (Local Besu Only)

These are well-known test keys pre-funded with 1 000 000 ETH each.
**Never use them on any public network.**

| Account | Address | Private Key |
|---------|---------|------------|
| Operator / Deployer | `0x627306090abaB3A6e1400e9345bC60c78a8BEf57` | `0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80` |
| BCEAO Regulator | `0xfe3b557e8fb62b89f4916b721be55ceb828dbd73` | `0x8f2a55949038a9610f50fb23b5883af3b4ecb3c3bb792cbcefbd1542c692be63` |
| MoF (Treasury) | `0xf17f52151EbEF6C7334FAD080c5704D77216b732` | `0x6cbed15c793ce57650b9877cf6fa156fbef513c4e6134f022a85b1ffdd59b2a1` |

---

## Contributing

1. Fork and create a feature branch off `develop`.
2. Run `docker compose up` to verify the stack boots cleanly.
3. Write tests — contracts in `test/`, backend in `backend/tests/`.
4. Open a PR targeting `develop`; CI must be green.

---

## License

Proprietary — Financeall / SyntrioDigital. All rights reserved.
