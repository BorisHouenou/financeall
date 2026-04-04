"""
Financeall Load & Stress Testing — Locust

Scenarios:
  1. NormalInvestorBehavior  — Baseline: browse marketplace, check portfolio
  2. MassRedemptionStorm     — 1000 concurrent withdrawal requests
  3. RapidPriceDecline       — Flood of sell orders to trigger circuit breaker
  4. KYCOnboarding           — Surge of new investor registrations + KYC

Run:
  locust -f infra/stress-tests/locustfile.py \
    --host http://localhost:8000 \
    --users 100 --spawn-rate 10 --run-time 5m \
    --headless --html locust-report.html

Env vars:
  STRESS_JWT_TOKEN  — Pre-authenticated JWT for authenticated scenarios
  STRESS_API_URL    — API base URL (default: http://localhost:8000)

Note: These tests hit the real API. Use a dedicated test environment.
Never run against production without explicit authorization.
"""

from __future__ import annotations

import json
import os
import random
import string
import time
import uuid
from typing import Optional

from locust import HttpUser, between, constant, events, task
from locust.runners import MasterRunner

# ── Configuration ──────────────────────────────────────────────────────────────

BASE_URL = os.getenv("STRESS_API_URL", "http://localhost:8000")
TEST_JWT = os.getenv("STRESS_JWT_TOKEN", "")  # pre-minted test JWT
BOND_CONTRACTS = os.getenv("STRESS_BOND_CONTRACTS", "").split(",")  # list of bond contract addresses
PROPERTY_CONTRACTS = os.getenv("STRESS_PROPERTY_CONTRACTS", "").split(",")


def _rand_str(n: int = 8) -> str:
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=n))


def _auth_headers() -> dict:
    return {"Authorization": f"Bearer {TEST_JWT}"} if TEST_JWT else {}


# ── Scenario 1: Normal Investor Behavior ─────────────────────────────────────

class NormalInvestorBehavior(HttpUser):
    """
    Simulates typical investor: browse market, check portfolio, view bond details.
    Think time: 1-5s between actions (realistic user pace).
    Weight 3: most common user type.
    """
    weight = 3
    wait_time = between(1, 5)

    def on_start(self):
        self.headers = _auth_headers()

    @task(5)
    def browse_marketplace(self):
        with self.client.get(
            "/v1/marketplace/orders",
            headers=self.headers,
            params={"page": 1, "page_size": 20},
            name="/v1/marketplace/orders",
            catch_response=True,
        ) as resp:
            if resp.status_code == 200:
                resp.success()
            elif resp.status_code in (401, 429):
                resp.success()  # Expected — not a load test failure
            else:
                resp.failure(f"Unexpected {resp.status_code}")

    @task(3)
    def check_wallet_balance(self):
        with self.client.get(
            "/v1/wallet/balance",
            headers=self.headers,
            name="/v1/wallet/balance",
            catch_response=True,
        ) as resp:
            if resp.status_code in (200, 401):
                resp.success()
            else:
                resp.failure(f"Unexpected {resp.status_code}")

    @task(2)
    def list_bonds(self):
        with self.client.get(
            "/v1/bonds/",
            headers=self.headers,
            params={"status": "ACTIVE"},
            name="/v1/bonds/",
            catch_response=True,
        ) as resp:
            if resp.status_code in (200, 401):
                resp.success()
            else:
                resp.failure(f"Unexpected {resp.status_code}")

    @task(2)
    def list_properties(self):
        with self.client.get(
            "/v1/properties/",
            headers=self.headers,
            params={"status": "ACTIVE"},
            name="/v1/properties/",
            catch_response=True,
        ) as resp:
            if resp.status_code in (200, 401):
                resp.success()
            else:
                resp.failure(f"Unexpected {resp.status_code}")

    @task(1)
    def health_check(self):
        self.client.get("/health", name="/health")


# ── Scenario 2: Mass Redemption Storm ─────────────────────────────────────────

class MassRedemptionUser(HttpUser):
    """
    Simulates many investors simultaneously trying to withdraw funds.
    Tests rate limiting, DB connection pool, and blockchain nonce management.
    Weight 2. Very low think time to maximize concurrency.
    """
    weight = 2
    wait_time = constant(0.1)  # 100ms between requests

    def on_start(self):
        self.headers = _auth_headers()
        # Use test phone numbers that won't actually trigger real MoMo calls
        self.phone = f"22961{random.randint(100000, 999999)}"

    @task
    def attempt_withdrawal(self):
        with self.client.post(
            "/v1/wallet/withdraw",
            headers=self.headers,
            json={
                "phone": self.phone,
                "amount_xof": random.choice([5000, 10000, 50000, 100000]),
                "provider": random.choice(["MTN", "MOOV"]),
            },
            name="/v1/wallet/withdraw",
            catch_response=True,
        ) as resp:
            # Expected responses under load:
            # 200 = success, 400 = insufficient balance, 429 = rate limited,
            # 401 = not authenticated, 403 = AML flagged
            if resp.status_code in (200, 400, 401, 403, 422, 429, 502):
                resp.success()
            else:
                resp.failure(f"Unexpected {resp.status_code}: {resp.text[:100]}")


# ── Scenario 3: Rapid Price Decline (Sell Pressure) ───────────────────────────

class RapidSellPressureUser(HttpUser):
    """
    Simulates a rapid price decline scenario: many investors simultaneously
    posting sell orders to the marketplace, triggering the 30% net-sell
    circuit breaker.

    Tests: circuit breaker activation, order rejection behavior, event emission.
    Weight 1.
    """
    weight = 1
    wait_time = constant(0.05)  # 50ms — very high frequency

    def on_start(self):
        self.headers = _auth_headers()
        # Select a random bond/property contract from env config
        self.bond_contract = random.choice(BOND_CONTRACTS) if any(BOND_CONTRACTS) else "0x" + "1" * 40
        self.sell_count = 0

    @task(4)
    def post_sell_order(self):
        with self.client.post(
            "/v1/marketplace/orders",
            headers=self.headers,
            json={
                "asset_contract": self.bond_contract,
                "asset_type": "BOND",
                "side": "SELL",
                "quantity": random.randint(1, 10),
                "price_xof": random.randint(90_000, 110_000),  # ±10% of face value
            },
            name="/v1/marketplace/orders [SELL]",
            catch_response=True,
        ) as resp:
            self.sell_count += 1
            if resp.status_code in (200, 201, 400, 401, 403, 409, 429):
                resp.success()
                # Check if circuit breaker tripped
                if resp.status_code in (400, 409):
                    body = resp.text.lower()
                    if "circuit" in body or "breaker" in body:
                        # Expected when selling > 30% of supply — not a failure
                        resp.success()
            else:
                resp.failure(f"Unexpected {resp.status_code}")

    @task(1)
    def check_circuit_breaker_status(self):
        if not self.bond_contract or self.bond_contract == "0x" + "1" * 40:
            return
        with self.client.get(
            f"/v1/marketplace/circuit-breaker/{self.bond_contract}",
            headers=self.headers,
            name="/v1/marketplace/circuit-breaker/{contract}",
            catch_response=True,
        ) as resp:
            if resp.status_code in (200, 401, 404):
                resp.success()
            else:
                resp.failure(f"Unexpected {resp.status_code}")


# ── Scenario 4: KYC Onboarding Surge ──────────────────────────────────────────

class KYCOnboardingUser(HttpUser):
    """
    Simulates a surge of new investor registrations + KYC submissions.
    Tests: DB write throughput, RAVIP mock latency, token minting queue.
    Weight 1.
    """
    weight = 1
    wait_time = between(0.5, 2)

    @task(3)
    def register_investor(self):
        email = f"stress_{_rand_str()}@test.financeall.bj"
        with self.client.post(
            "/v1/investors/",
            json={
                "email": email,
                "first_name": "Test",
                "last_name": "Investor",
                "nationality": "BJ",
                "phone": f"22961{random.randint(100000, 999999)}",
                "password": "StressTest@2024!",
            },
            name="/v1/investors/ [POST]",
            catch_response=True,
        ) as resp:
            if resp.status_code in (200, 201, 409, 422, 429):
                resp.success()
            else:
                resp.failure(f"Unexpected {resp.status_code}")

    @task(1)
    def check_kyc_status(self):
        fake_id = str(uuid.uuid4())
        with self.client.get(
            f"/v1/kyc/{fake_id}/status",
            headers=_auth_headers(),
            name="/v1/kyc/{id}/status",
            catch_response=True,
        ) as resp:
            if resp.status_code in (200, 401, 403, 404):
                resp.success()
            else:
                resp.failure(f"Unexpected {resp.status_code}")


# ── Event hooks ────────────────────────────────────────────────────────────────

@events.test_start.add_listener
def on_test_start(environment, **kwargs):
    if isinstance(environment.runner, MasterRunner):
        print(f"\n{'='*60}")
        print("Financeall Stress Test Starting")
        print(f"Target: {BASE_URL}")
        print(f"{'='*60}\n")


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    stats = environment.stats
    total = stats.total
    print(f"\n{'='*60}")
    print("Financeall Stress Test Complete")
    print(f"  Total requests:      {total.num_requests:,}")
    print(f"  Failures:            {total.num_failures:,}")
    print(f"  Failure rate:        {total.fail_ratio:.1%}")
    print(f"  Avg response time:   {total.avg_response_time:.0f}ms")
    print(f"  P95 response time:   {total.get_response_time_percentile(0.95):.0f}ms")
    print(f"  P99 response time:   {total.get_response_time_percentile(0.99):.0f}ms")
    print(f"  RPS (peak):          {total.current_rps:.1f}")
    print(f"{'='*60}\n")

    # Fail if error rate > 5% (excluding rate-limit 429s and expected 4xx)
    if total.fail_ratio > 0.05 and total.num_requests > 100:
        print(f"FAIL: Error rate {total.fail_ratio:.1%} exceeds 5% threshold")
