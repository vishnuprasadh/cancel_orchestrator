"""Evaluate one customer from the prepared CSV dataset without DynamoDB."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from app.services.refund_engine import evaluate_cancellation

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def read_by_id(filename: str, customer_id: str) -> dict[str, str]:
    with (DATA / filename).open("r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("customer_id") == customer_id:
                return row
    raise ValueError(f"Customer {customer_id} not found in {filename}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("customer_id", help="Example: C07001")
    parser.add_argument("--reason", default="UNSATISFIED_SERVICE")
    args = parser.parse_args()

    customer = read_by_id("customers.csv", args.customer_id)
    sub = read_by_id("subscriptions.csv", args.customer_id)
    usage = read_by_id("benefit_usage.csv", args.customer_id)
    policy = json.loads((DATA / "refund_policy.json").read_text(encoding="utf-8"))

    plan = policy["plans"][sub["plan_id"]]
    subscription = {
        **sub,
        "annual_price_inr": int(sub["annual_price_inr"]),
        "benefits": plan["benefits"],
    }
    applicable = plan["benefits"]
    columns = {
        "shipping": "shipping_completed_count",
        "video": "video_watched_count",
        "health": "health_consultation_count",
        "audio": "audio_listened_count",
        "ebooks": "ebooks_read_count",
        "photo": "photos_stored_count",
    }
    usage_record = {
        "customer_id": args.customer_id,
        "applicable_benefits": applicable,
        "usage_counts": {b: int(usage[columns[b]]) for b in applicable},
    }
    result = evaluate_cancellation(subscription, usage_record, policy, args.reason)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
