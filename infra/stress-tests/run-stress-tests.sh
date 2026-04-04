#!/usr/bin/env bash
# Financeall Quarterly Stress Test Runner
#
# Usage:
#   ./infra/stress-tests/run-stress-tests.sh [scenario] [--users N] [--duration Xm]
#
# Scenarios:
#   all         — Run all 4 scenarios sequentially (default)
#   normal      — NormalInvestorBehavior only
#   redemption  — MassRedemptionStorm only
#   sellpanic   — RapidPriceDecline only
#   onboarding  — KYCOnboarding only
#
# Examples:
#   ./run-stress-tests.sh all --users 500 --duration 10m
#   ./run-stress-tests.sh redemption --users 1000 --duration 5m

set -euo pipefail

SCENARIO="${1:-all}"
USERS="${USERS:-200}"
SPAWN_RATE="${SPAWN_RATE:-20}"
DURATION="${DURATION:-5m}"
API_URL="${STRESS_API_URL:-http://localhost:8000}"
REPORT_DIR="./infra/stress-tests/reports"

# Parse optional args
shift 2>/dev/null || true
while [[ $# -gt 0 ]]; do
    case "$1" in
        --users) USERS="$2"; shift 2;;
        --spawn-rate) SPAWN_RATE="$2"; shift 2;;
        --duration) DURATION="$2"; shift 2;;
        *) echo "Unknown option $1"; exit 1;;
    esac
done

mkdir -p "$REPORT_DIR"
TIMESTAMP=$(date -u +"%Y%m%dT%H%M%SZ")

log() { echo "[$(date -u +%H:%M:%S)] $*"; }

check_locust() {
    if ! command -v locust &>/dev/null; then
        log "locust not found — installing..."
        pip install locust
    fi
}

check_api() {
    log "Checking API health at $API_URL ..."
    curl -sf "$API_URL/health" > /dev/null || {
        log "ERROR: API not reachable at $API_URL"
        exit 1
    }
    log "API is healthy."
}

run_scenario() {
    local name="$1"
    local class_filter="${2:-}"
    local report="$REPORT_DIR/$name-$TIMESTAMP"

    log "=== Running scenario: $name ==="
    log "Users: $USERS, Spawn rate: $SPAWN_RATE/s, Duration: $DURATION"

    local args=(
        -f infra/stress-tests/locustfile.py
        --host "$API_URL"
        --users "$USERS"
        --spawn-rate "$SPAWN_RATE"
        --run-time "$DURATION"
        --headless
        --html "$report.html"
        --csv "$report"
        --logfile "$report.log"
        --exit-code-on-error 1
    )

    if [[ -n "$class_filter" ]]; then
        args+=(--class-picker --locust-classes "$class_filter")
    fi

    locust "${args[@]}" && log "Scenario $name: PASSED" || log "Scenario $name: FAILED (check $report.html)"
}

check_locust
check_api

case "$SCENARIO" in
    all)
        run_scenario "normal-investor" "NormalInvestorBehavior"
        run_scenario "mass-redemption" "MassRedemptionUser"
        run_scenario "sell-panic" "RapidSellPressureUser"
        run_scenario "kyc-onboarding" "KYCOnboardingUser"
        ;;
    normal)      run_scenario "normal-investor" "NormalInvestorBehavior";;
    redemption)  run_scenario "mass-redemption" "MassRedemptionUser";;
    sellpanic)   run_scenario "sell-panic" "RapidSellPressureUser";;
    onboarding)  run_scenario "kyc-onboarding" "KYCOnboardingUser";;
    *)
        log "Unknown scenario: $SCENARIO"
        log "Valid: all, normal, redemption, sellpanic, onboarding"
        exit 1
        ;;
esac

log "All stress tests complete. Reports in $REPORT_DIR/"
