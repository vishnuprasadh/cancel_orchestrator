"""Deterministic cancellation eligibility and refund calculation.

The engine contains no LLM calls. It evaluates the product-owned JSON policy
against the customer's plan-applicable benefit usage.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any


class RefundInputError(ValueError):
    """Raised when required subscription, usage, or policy data is invalid."""


def _decimal_amount(value: Any, field_name: str) -> Decimal:
    if value is None or isinstance(value, bool):
        raise RefundInputError(f"{field_name} is missing or invalid")
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise RefundInputError(f"{field_name} must be numeric") from exc
    if not amount.is_finite() or amount < 0:
        raise RefundInputError(f"{field_name} must be a finite non-negative number")
    return amount


def _integer_count(value: Any, benefit: str) -> int:
    if value is None or isinstance(value, bool):
        raise RefundInputError(
            f"Usage count for applicable benefit '{benefit}' is missing; "
            "zero must be explicitly stored as 0"
        )
    try:
        count = int(value)
    except (TypeError, ValueError) as exc:
        raise RefundInputError(
            f"Usage count for '{benefit}' must be a non-negative integer"
        ) from exc
    # Reject 1.5 rather than silently truncating it to 1.
    try:
        if Decimal(str(value)) != Decimal(count):
            raise RefundInputError(
                f"Usage count for '{benefit}' must be a whole number"
            )
    except InvalidOperation as exc:
        raise RefundInputError(
            f"Usage count for '{benefit}' must be a whole number"
        ) from exc
    if count < 0:
        raise RefundInputError(f"Usage count for '{benefit}' cannot be negative")
    return count


def _resolve_applicable_benefits(
    subscription: dict[str, Any], policy: dict[str, Any]
) -> list[str]:
    plan_id = subscription.get("plan_id")
    if not plan_id:
        raise RefundInputError("Subscription is missing plan_id")

    policy_plan = policy.get("plans", {}).get(plan_id)
    if not policy_plan:
        raise RefundInputError(f"Plan '{plan_id}' is not configured in the policy")

    policy_benefits = policy_plan.get("benefits")
    if not isinstance(policy_benefits, list) or not policy_benefits:
        raise RefundInputError(f"Plan '{plan_id}' has no configured benefits")

    subscription_benefits = subscription.get("benefits")
    benefits = subscription_benefits if subscription_benefits is not None else policy_benefits

    if set(benefits) != set(policy_benefits):
        raise RefundInputError(
            f"Subscription benefits do not match policy benefits for plan '{plan_id}'"
        )
    return list(policy_benefits)


def _evaluate_benefit(benefit: str, count: int, rule: dict[str, Any] | None) -> dict[str, Any]:
    if count == 0:
        return {
            "benefit": benefit,
            "usage_count": count,
            "status": "NOT_USED",
            "refund_effect": "NONE",
            "explanation": f"{benefit} has not been used.",
        }

    if not rule:
        return {
            "benefit": benefit,
            "usage_count": count,
            "status": "MANUAL_REVIEW",
            "refund_effect": "UNRESOLVED",
            "explanation": f"No refund thresholds are configured for {benefit}.",
        }

    no_refund_gt = rule.get("no_refund_if_usage_gt")
    if no_refund_gt is not None and count > int(no_refund_gt):
        return {
            "benefit": benefit,
            "usage_count": count,
            "status": "NO_REFUND",
            "refund_effect": "NONE",
            "explanation": (
                f"{benefit} usage {count} exceeds the no-refund threshold "
                f"of {no_refund_gt}."
            ),
        }

    manual_values = [int(v) for v in rule.get("manual_review_exact_usage", [])]
    if count in manual_values:
        return {
            "benefit": benefit,
            "usage_count": count,
            "status": "MANUAL_REVIEW",
            "refund_effect": "UNRESOLVED",
            "explanation": (
                f"{benefit} usage {count} is not assigned a refund outcome "
                "by the current policy."
            ),
        }

    partial_min = rule.get("partial_refund_min_inclusive")
    partial_max = rule.get("partial_refund_max_inclusive")
    if partial_min is not None and partial_max is not None:
        if int(partial_min) <= count <= int(partial_max):
            return {
                "benefit": benefit,
                "usage_count": count,
                "status": "PARTIAL_REFUND",
                "refund_effect": "PARTIAL",
                "explanation": (
                    f"{benefit} usage {count} is within the partial-refund "
                    f"range {partial_min}–{partial_max}."
                ),
            }

    # Positive usage not explicitly covered by a rule must not be guessed.
    return {
        "benefit": benefit,
        "usage_count": count,
        "status": "MANUAL_REVIEW",
        "refund_effect": "UNRESOLVED",
        "explanation": (
            f"{benefit} usage {count} is not covered by a complete policy rule."
        ),
    }


def evaluate_cancellation(
    subscription: dict[str, Any],
    benefit_usage: dict[str, Any],
    policy: dict[str, Any],
    reason_code: str | None = None,
) -> dict[str, Any]:
    """Evaluate cancellation eligibility and refund outcome for one subscription.

    Eligibility assumption explicitly carried in the current course policy:
    an ACTIVE subscription is cancellation-eligible. Refund percentage is then
    calculated from applicable benefits only.

    Decision precedence:
      1. Any applicable no-refund breach -> 0%.
      2. Any unresolved applicable usage -> MANUAL_REVIEW.
      3. Any partial-refund usage -> 50%.
      4. All applicable benefits unused -> 100%.
    """
    customer_id = subscription.get("customer_id")
    usage_customer_id = benefit_usage.get("customer_id")
    if customer_id and usage_customer_id and customer_id != usage_customer_id:
        raise RefundInputError("Subscription and benefit usage customer_id do not match")

    status = str(subscription.get("status", "")).upper()
    eligibility = policy.get("cancellation_eligibility", {})
    eligible_statuses = [
        str(v).upper() for v in eligibility.get("eligible_statuses", ["ACTIVE"])
    ]
    if status not in eligible_statuses:
        return {
            "customer_id": customer_id or usage_customer_id,
            "cancellation_eligible": False,
            "cancellation_status": "NOT_ELIGIBLE",
            "decision": "NOT_ELIGIBLE",
            "refund_percentage": None,
            "refund_amount_inr": None,
            "currency": policy.get("currency", "INR"),
            "policy_id": policy.get("policy_id"),
            "policy_version": policy.get("version"),
            "reason_code": reason_code,
            "benefit_evaluations": [],
            "explanation": (
                f"Subscription status '{status or 'MISSING'}' is not eligible "
                "for cancellation under the current course rule."
            ),
        }

    applicable = _resolve_applicable_benefits(subscription, policy)
    counts = benefit_usage.get("usage_counts")
    if not isinstance(counts, dict):
        raise RefundInputError("Benefit usage record must contain a usage_counts object")

    usage_applicable = benefit_usage.get("applicable_benefits")
    if usage_applicable is not None and set(usage_applicable) != set(applicable):
        raise RefundInputError(
            "Benefit usage applicable_benefits do not match subscription/policy benefits"
        )

    rules = policy.get("benefit_rules", {})
    evaluations = []
    for benefit in applicable:
        count = _integer_count(counts.get(benefit), benefit)
        evaluations.append(_evaluate_benefit(benefit, count, rules.get(benefit)))

    statuses = {item["status"] for item in evaluations}
    if "NO_REFUND" in statuses:
        decision = "NO_REFUND"
        refund_percentage = int(policy["refund_percentages"]["NONE"])
        explanation = (
            "Cancellation is eligible, but at least one applicable benefit "
            "exceeded its no-refund threshold. Refund is 0%."
        )
    elif "MANUAL_REVIEW" in statuses:
        decision = "MANUAL_REVIEW"
        refund_percentage = None
        explanation = (
            "Cancellation is eligible, but at least one applicable benefit "
            "has an unresolved policy value. A refund percentage requires manual review."
        )
    elif "PARTIAL_REFUND" in statuses:
        decision = "PARTIAL_REFUND"
        refund_percentage = int(policy["refund_percentages"]["PARTIAL"])
        explanation = (
            "Cancellation is eligible. At least one applicable benefit is "
            "within its partial-refund usage range. Refund is 50%."
        )
    else:
        decision = "FULL_REFUND"
        refund_percentage = int(policy["refund_percentages"]["FULL"])
        explanation = (
            "Cancellation is eligible and none of the applicable plan benefits "
            "has been used. Refund is 100%."
        )

    amount = _decimal_amount(
        subscription.get("annual_price_inr"), "subscription.annual_price_inr"
    )
    refund_amount = None
    if refund_percentage is not None:
        refund_amount = float(
            (amount * Decimal(refund_percentage) / Decimal(100)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        )

    return {
        "customer_id": customer_id or usage_customer_id,
        "cancellation_eligible": True,
        "cancellation_status": "ELIGIBLE",
        "decision": decision,
        "refund_percentage": refund_percentage,
        "refund_amount_inr": refund_amount,
        "currency": policy.get("currency", "INR"),
        "policy_id": policy.get("policy_id"),
        "policy_version": policy.get("version"),
        "reason_code": reason_code,
        "benefit_evaluations": evaluations,
        "explanation": explanation,
    }
