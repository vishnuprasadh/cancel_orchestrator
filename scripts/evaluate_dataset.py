"""Evaluate the prepared 20K dataset locally and summarize refund outcomes."""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

from app.services.refund_engine import evaluate_cancellation

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

COLS = {
    "shipping": "shipping_completed_count",
    "video": "video_watched_count",
    "health": "health_consultation_count",
    "audio": "audio_listened_count",
    "ebooks": "ebooks_read_count",
    "photo": "photos_stored_count",
}


def load_index(filename: str) -> dict[str, dict[str, str]]:
    with (DATA / filename).open("r", newline="", encoding="utf-8") as f:
        return {row["customer_id"]: row for row in csv.DictReader(f)}


def main():
    customers = load_index("customers.csv")
    subscriptions = load_index("subscriptions.csv")
    usages = load_index("benefit_usage.csv")
    policy = json.loads((DATA / "refund_policy.json").read_text(encoding="utf-8"))

    counts = Counter()
    refund_total = 0.0
    by_plan = {}
    examples = {}

    for customer_id, sub_row in subscriptions.items():
        plan_id = sub_row["plan_id"]
        plan = policy["plans"][plan_id]
        subscription = {
            **sub_row,
            "annual_price_inr": int(sub_row["annual_price_inr"]),
            "benefits": plan["benefits"],
        }
        usage_row = usages[customer_id]
        usage_record = {
            "customer_id": customer_id,
            "applicable_benefits": plan["benefits"],
            "usage_counts": {b: int(usage_row[COLS[b]]) for b in plan["benefits"]},
        }
        result = evaluate_cancellation(
            subscription, usage_record, policy, reason_code="UNSATISFIED_SERVICE"
        )
        decision = result["decision"]
        counts[decision] += 1
        by_plan.setdefault(plan_id, Counter())[decision] += 1
        if result["refund_amount_inr"] is not None:
            refund_total += result["refund_amount_inr"]
        if decision not in examples:
            examples[decision] = {
                "customer_id": customer_id,
                "plan_id": plan_id,
                "refund_percentage": result["refund_percentage"],
                "refund_amount_inr": result["refund_amount_inr"],
                "reason_code": result["reason_code"],
            }

    summary = {
        "customers_evaluated": len(customers),
        "decision_counts": dict(counts),
        "decision_counts_by_plan": {
            plan: dict(plan_counts) for plan, plan_counts in by_plan.items()
        },
        "sum_of_calculated_refund_amounts_inr": round(refund_total, 2),
        "manual_review_examples": examples.get("MANUAL_REVIEW"),
        "policy_version": policy.get("version"),
        "note": "Refund sum is a simulated liability across this synthetic sample, not an actual payment instruction."
    }
    out = ROOT / "data" / "refund_evaluation_summary.json"
    out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"\nSaved summary to {out}")


if __name__ == "__main__":
    main()
