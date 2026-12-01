"""Create and seed the cancellation demo's DynamoDB tables.

Local:
  python -m scripts.seed_data --env local --validate-only
  python -m scripts.seed_data --env local

AWS:
  aws sts get-caller-identity --profile cancel_orchestrator_dev --region ap-southeast-2
  AWS_PROFILE=cancel_orchestrator_dev python -m scripts.seed_data --env aws

Safety:
  --reset is allowed only for local DynamoDB.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import ClientError, ProfileNotFound

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
REGION = "ap-southeast-2"

DEFAULT_PROFILES = {
    "local": "cancel_orchestrator_local",
    "aws": "cancel_orchestrator_dev",
}
DEFAULT_ENDPOINT = "http://localhost:8001"

TABLES = {
    "customers": ("CUSTOMERS_TABLE", "customers", "customer_id"),
    "subscriptions": ("SUBSCRIPTIONS_TABLE", "subscriptions", "customer_id"),
    "benefit_usage": ("USAGE_TABLE", "benefit_usage", "customer_id"),
    "refund_policies": ("POLICIES_TABLE", "refund_policies", "policy_key"),
    "cancellation_reasons": ("REASONS_TABLE", "cancellation_reasons", "reason_code"),
    "cancellations": ("CANCELLATIONS_TABLE", "cancellations", "cancellation_id"),
}
PLAN_BENEFITS = {
    "BASIC": ["shipping"],
    "PREMIUM": ["shipping", "video", "health"],
    "ULTRA": ["shipping", "video", "health", "audio", "ebooks", "photo"],
}
PLAN_PRICES = {"BASIC": 500, "PREMIUM": 1000, "ULTRA": 2000}
BENEFIT_COLUMNS = {
    "shipping": "shipping_completed_count",
    "video": "video_watched_count",
    "health": "health_consultation_count",
    "audio": "audio_listened_count",
    "ebooks": "ebooks_read_count",
    "photo": "photos_stored_count",
}


def csv_rows(filename: str) -> list[dict[str, str]]:
    path = DATA_DIR / filename
    if not path.is_file():
        raise FileNotFoundError(f"Missing required file: {path}")
    with path.open("r", newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def read_json(filename: str) -> dict[str, Any]:
    path = DATA_DIR / filename
    if not path.is_file():
        raise FileNotFoundError(f"Missing required file: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def validate_dataset() -> dict[str, Any]:
    customers = csv_rows("customers.csv")
    subscriptions = csv_rows("subscriptions.csv")
    usage_rows = csv_rows("benefit_usage.csv")
    reasons = csv_rows("cancellation_reasons.csv")
    policy = read_json("refund_policy.json")

    def ids(rows: list[dict[str, str]], label: str) -> set[str]:
        values = [r.get("customer_id", "").strip() for r in rows]
        if not all(values):
            raise ValueError(f"{label}: customer_id cannot be blank")
        if len(values) != len(set(values)):
            raise ValueError(f"{label}: duplicate customer_id")
        return set(values)

    customer_ids = ids(customers, "customers.csv")
    subscription_ids = ids(subscriptions, "subscriptions.csv")
    usage_ids = ids(usage_rows, "benefit_usage.csv")
    if len(customers) != 20000:
        raise ValueError(f"Expected exactly 20000 customers, found {len(customers)}")
    if customer_ids != subscription_ids or customer_ids != usage_ids:
        raise ValueError("Customer IDs must match in customer, subscription and usage files")

    subscription_by_id = {r["customer_id"]: r for r in subscriptions}
    plan_counts: dict[str, int] = {}
    for row in subscriptions:
        plan = row["plan_id"]
        if plan not in PLAN_BENEFITS:
            raise ValueError(f"Invalid plan {plan!r}")
        plan_counts[plan] = plan_counts.get(plan, 0) + 1
        if int(row["annual_price_inr"]) != PLAN_PRICES[plan]:
            raise ValueError(f"Incorrect annual price for {row['customer_id']} / {plan}")
    if plan_counts != {"BASIC": 7000, "PREMIUM": 7000, "ULTRA": 6000}:
        raise ValueError(f"Unexpected plan distribution: {plan_counts}")

    usage_by_id = {r["customer_id"]: r for r in usage_rows}
    zero_with_other = {b: 0 for b in BENEFIT_COLUMNS}
    for cid, row in usage_by_id.items():
        plan = subscription_by_id[cid]["plan_id"]
        applicable = set(PLAN_BENEFITS[plan])
        for benefit, col in BENEFIT_COLUMNS.items():
            raw = row.get(col, "")
            if benefit not in applicable:
                if raw not in ("", None):
                    raise ValueError(f"{cid}: {benefit} is not applicable to {plan}, but has value {raw}")
                continue
            if raw in ("", None):
                raise ValueError(f"{cid}: applicable benefit {benefit} is blank; unused must be 0")
            try:
                count = int(raw)
            except ValueError:
                raise ValueError(f"{cid}: {benefit} must be an integer, got {raw!r}")
            if not 0 <= count <= 50:
                raise ValueError(f"{cid}: {benefit} usage must be within 0..50")
            if count == 0 and any(
                int(row.get(BENEFIT_COLUMNS[other], "0") or 0) > 0
                for other in applicable if other != benefit
            ):
                zero_with_other[benefit] += 1
    missing = [b for b, n in zero_with_other.items() if n < 2]
    if missing:
        raise ValueError(f"Need at least two customers with zero {missing} usage while another benefit is used")

    expected_reason_codes = {
        "UNSATISFIED_SERVICE", "BAD_QUALITY_PRODUCT",
        "DELAYED_SHIPMENT", "TECHNICAL_ISSUE"
    }
    actual_reason_codes = {r["reason_code"] for r in reasons}
    if actual_reason_codes != expected_reason_codes:
        raise ValueError(f"Cancellation reason codes mismatch: {actual_reason_codes}")
    if policy.get("version") != "1.1":
        raise ValueError("Expected updated refund policy version 1.1")
   
   
    health_rule = policy.get("benefit_rules", {}).get("health", {})

    if (health_rule.get("no_refund_if_usage_gt") != 2
    or health_rule.get("partial_refund_min_inclusive") != 1
    or health_rule.get("partial_refund_max_inclusive") != 2
    or health_rule.get("manual_review_exact_usage")):
        raise ValueError("Health refund thresholds do not match policy v1.2")
   
    return {
        "customers": len(customers),
        "subscriptions": len(subscriptions),
        "benefit_usage_records": len(usage_rows),
        "cancellation_reasons": len(reasons),
        "plan_distribution": plan_counts,
        "usage_count_range": [0, 50],
        "zero_usage_with_other_benefit_used": zero_with_other,
        "policy_id": policy["policy_id"],
        "policy_version": policy["version"],
        "health_usage_2": "PARTIAL_REFUND_50_PERCENT",
    }


def get_table_names() -> dict[str, tuple[str, str]]:
    result = {}
    for key, (env_key, default_name, partition_key) in TABLES.items():
        result[key] = (os.getenv(env_key, default_name), partition_key)
    return result


def make_resource(env: str):
    profile = os.getenv("AWS_PROFILE", DEFAULT_PROFILES[env])
    session = boto3.Session(profile_name=profile, region_name=REGION)
    if env == "local":
        endpoint = os.getenv("DYNAMODB_LOCAL_ENDPOINT", DEFAULT_ENDPOINT)
        return session.resource("dynamodb", endpoint_url=endpoint, region_name=REGION)
    return session.resource("dynamodb", region_name=REGION)


def table_definition(name: str, partition_key: str, env: str) -> dict[str, Any]:
    definition: dict[str, Any] = {
        "TableName": name,
        "KeySchema": [{"AttributeName": partition_key, "KeyType": "HASH"}],
        "AttributeDefinitions": [{"AttributeName": partition_key, "AttributeType": "S"}],
    }
    if env == "local":
        definition["ProvisionedThroughput"] = {"ReadCapacityUnits": 5, "WriteCapacityUnits": 5}
    else:
        definition["BillingMode"] = "PAY_PER_REQUEST"
    return definition


def ensure_tables(resource, names: dict[str, tuple[str, str]], env: str) -> None:
    for table_name, partition_key in names.values():
        try:
            resource.create_table(**table_definition(table_name, partition_key, env))
            print(f"Creating table: {table_name}")
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "ResourceInUseException":
                raise
            print(f"Table already exists: {table_name}")
        resource.Table(table_name).wait_until_exists()


def reset_local_tables(resource, names: dict[str, tuple[str, str]]) -> None:
    for table_name, _ in names.values():
        try:
            table = resource.Table(table_name)
            table.delete()
            table.wait_until_not_exists()
            print(f"Deleted local table: {table_name}")
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code")
            if code not in ("ResourceNotFoundException", "ResourceNotFound"):
                raise


def to_items():
    customers = csv_rows("customers.csv")
    subscriptions = csv_rows("subscriptions.csv")
    usage_rows = csv_rows("benefit_usage.csv")
    reasons = csv_rows("cancellation_reasons.csv")
    policy = read_json("refund_policy.json")

    subs_by_customer = {r["customer_id"]: r for r in subscriptions}
    customer_items = customers

    subscription_items = []
    for row in subscriptions:
        subscription_items.append({
            **row,
            "annual_price_inr": int(row["annual_price_inr"]),
            "benefits": PLAN_BENEFITS[row["plan_id"]],
        })

    usage_items = []
    for row in usage_rows:
        plan = subs_by_customer[row["customer_id"]]["plan_id"]
        applicable = PLAN_BENEFITS[plan]
        counts = {
            benefit: int(row[col])
            for benefit, col in BENEFIT_COLUMNS.items()
            if benefit in applicable
        }
        usage_items.append({
            "customer_id": row["customer_id"],
            "applicable_benefits": applicable,
            "usage_counts": counts,
            "record_version": "1.1",
        })

    policy_item = {
        "policy_key": f'{policy["policy_id"]}#{policy["version"]}',
        "policy_id": policy["policy_id"],
        "version": policy["version"],
        "effective_date": policy["effective_date"],
        "status": "ACTIVE",
        "policy_document": policy,
    }
    reason_items = [
        {
            "reason_code": row["reason_code"],
            "display_name": row["display_name"],
            "description": row["description"],
            "required_context": [v for v in row["required_context"].split("|") if v],
        }
        for row in reasons
    ]
    return customer_items, subscription_items, usage_items, [policy_item], reason_items


def put_batch(table, items: list[dict[str, Any]]) -> None:
    with table.batch_writer() as batch:
        for item in items:
            batch.put_item(Item=item)


def seed(env: str, reset: bool) -> None:
    if reset and env != "local":
        raise ValueError("--reset is restricted to ENV=local; refusing to delete cloud tables")
    resource = make_resource(env)
    names = get_table_names()
    if reset:
        reset_local_tables(resource, names)
    ensure_tables(resource, names, env)
    customer_items, subscription_items, usage_items, policy_items, reason_items = to_items()
    workloads = [
        ("customers", customer_items),
        ("subscriptions", subscription_items),
        ("benefit_usage", usage_items),
        ("refund_policies", policy_items),
        ("cancellation_reasons", reason_items),
    ]
    for logical_name, items in workloads:
        table_name, _ = names[logical_name]
        put_batch(resource.Table(table_name), items)
        print(f"Upserted {len(items)} records into {table_name}")
    print(f"Created/verified empty cancellation table: {names['cancellations'][0]}")
    print(f"Seed completed: env={env}, region={REGION}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate and seed cancellation demo data.")
    parser.add_argument("--env", choices=("local", "aws"), default="local")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()
    try:
        summary = validate_dataset()
        print("Dataset validation passed:")
        print(json.dumps(summary, indent=2))
        if not args.validate_only:
            seed(args.env, args.reset)
        return 0
    except (ValueError, FileNotFoundError, ClientError, ProfileNotFound) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
