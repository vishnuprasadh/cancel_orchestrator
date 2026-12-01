import json
from pathlib import Path

import pytest

from app.services.refund_engine import evaluate_cancellation, RefundInputError

ROOT = Path(__file__).resolve().parents[1]
POLICY = json.loads((ROOT / "data" / "refund_policy.json").read_text(encoding="utf-8"))

PLAN_BENEFITS = {
    "BASIC": ["shipping"],
    "PREMIUM": ["shipping", "video", "health"],
    "ULTRA": ["shipping", "video", "health", "audio", "ebooks", "photo"],
}
PLAN_PRICES = {"BASIC": 500, "PREMIUM": 1000, "ULTRA": 2000}


def build_case(plan="ULTRA", counts=None, status="ACTIVE"):
    benefits = PLAN_BENEFITS[plan]
    counts = counts or {benefit: 0 for benefit in benefits}
    subscription = {
        "customer_id": "TEST001",
        "plan_id": plan,
        "annual_price_inr": PLAN_PRICES[plan],
        "status": status,
        "benefits": benefits,
    }
    usage = {
        "customer_id": "TEST001",
        "applicable_benefits": benefits,
        "usage_counts": counts,
    }
    return subscription, usage


@pytest.mark.parametrize("plan", ["BASIC", "PREMIUM", "ULTRA"])
def test_all_applicable_benefits_unused_means_full_refund(plan):
    sub, usage = build_case(plan)
    result = evaluate_cancellation(sub, usage, POLICY, "UNSATISFIED_SERVICE")
    assert result["cancellation_eligible"] is True
    assert result["decision"] == "FULL_REFUND"
    assert result["refund_percentage"] == 100
    assert result["refund_amount_inr"] == PLAN_PRICES[plan]


@pytest.mark.parametrize(
    "plan,benefit,count",
    [
        ("BASIC", "shipping", 1),
        ("BASIC", "shipping", 3),
        ("PREMIUM", "video", 1),
        ("PREMIUM", "health", 1),
        ("ULTRA", "audio", 1),
        ("ULTRA", "audio", 3),
        ("ULTRA", "ebooks", 1),
        ("ULTRA", "ebooks", 3),
        ("ULTRA", "photo", 1),
        ("ULTRA", "photo", 5),
    ],
)
def test_partial_thresholds_produce_50_percent(plan, benefit, count):
    counts = {b: 0 for b in PLAN_BENEFITS[plan]}
    counts[benefit] = count
    sub, usage = build_case(plan, counts)
    result = evaluate_cancellation(sub, usage, POLICY)
    assert result["decision"] == "PARTIAL_REFUND"
    assert result["refund_percentage"] == 50
    assert result["refund_amount_inr"] == PLAN_PRICES[plan] / 2


@pytest.mark.parametrize(
    "plan,benefit,count",
    [
        ("BASIC", "shipping", 4),
        ("PREMIUM", "video", 2),
        ("PREMIUM", "health", 3),
        ("ULTRA", "audio", 4),
        ("ULTRA", "ebooks", 4),
        ("ULTRA", "photo", 6),
    ],
)
def test_no_refund_thresholds_produce_zero(plan, benefit, count):
    counts = {b: 0 for b in PLAN_BENEFITS[plan]}
    counts[benefit] = count
    sub, usage = build_case(plan, counts)
    result = evaluate_cancellation(sub, usage, POLICY)
    assert result["decision"] == "NO_REFUND"
    assert result["refund_percentage"] == 0
    assert result["refund_amount_inr"] == 0.0


def test_health_exactly_two_produces_partial_refund():
    counts = {"shipping": 0, "video": 0, "health": 2}
    sub, usage = build_case("PREMIUM", counts)
    result = evaluate_cancellation(sub, usage, POLICY)
    assert result["decision"] == "PARTIAL_REFUND"
    assert result["refund_percentage"] == 50
    assert result["refund_amount_inr"] == 500.0


def test_health_usage_two_results_in_partial_refund():
    counts = {"shipping": 1, "video": 0, "health": 2}
    sub, usage = build_case("PREMIUM", counts)
    result = evaluate_cancellation(sub, usage, POLICY)
    assert result["decision"] == "PARTIAL_REFUND"
    assert result["refund_percentage"] == 50

def test_no_refund_breach_takes_precedence_over_health_manual_review():
    counts = {"shipping": 4, "video": 0, "health": 2}
    sub, usage = build_case("PREMIUM", counts)
    result = evaluate_cancellation(sub, usage, POLICY)
    assert result["decision"] == "NO_REFUND"
    assert result["refund_percentage"] == 0


def test_inactive_subscription_is_not_eligible():
    sub, usage = build_case("BASIC", {"shipping": 0}, status="CANCELLED")
    result = evaluate_cancellation(sub, usage, POLICY)
    assert result["cancellation_eligible"] is False
    assert result["decision"] == "NOT_ELIGIBLE"
    assert result["refund_percentage"] is None


def test_missing_applicable_count_is_not_treated_as_zero():
    sub, usage = build_case("PREMIUM", {"shipping": 0, "video": 0})
    with pytest.raises(RefundInputError, match="health"):
        evaluate_cancellation(sub, usage, POLICY)


def test_subscription_and_usage_customer_ids_must_match():
    sub, usage = build_case("BASIC", {"shipping": 0})
    usage["customer_id"] = "OTHER"
    with pytest.raises(RefundInputError, match="do not match"):
        evaluate_cancellation(sub, usage, POLICY)


def test_reason_is_recorded_but_does_not_change_policy_percentage():
    sub, usage = build_case("BASIC", {"shipping": 2})
    result = evaluate_cancellation(sub, usage, POLICY, "DELAYED_SHIPMENT")
    assert result["reason_code"] == "DELAYED_SHIPMENT"
    assert result["refund_percentage"] == 50


def test_policy_and_benefit_evaluations_are_returned():
    sub, usage = build_case("BASIC", {"shipping": 2})
    result = evaluate_cancellation(sub, usage, POLICY)
    assert result["policy_id"] == "REFUND_POLICY"
    assert result["policy_version"] == "1.1"
    assert result["benefit_evaluations"][0]["benefit"] == "shipping"
