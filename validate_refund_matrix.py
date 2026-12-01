
import json
import os
from datetime import date
from urllib.request import Request, urlopen

from app.config import get_settings
from app.database.repository import DynamoDBRepository

settings = get_settings()

# Safety: this test must only write to DynamoDB Local.
assert settings.app_env == "local", "Only local environment is allowed"
assert settings.dynamodb_endpoint == "http://localhost:8001", (
    "Incorrect DynamoDB endpoint"
)

repo = DynamoDBRepository(settings)
policy = repo.get_active_policy()

API = os.getenv("API_BASE_URL", "http://127.0.0.1:8002")
TEST_IDS = []
CASES = []

def create_test_customer(customer_id, plan, percentage, health_test=False):
    plan_info = policy["plans"][plan]
    benefits = plan_info["benefits"]

    usage = {benefit: 0 for benefit in benefits}

    if health_test:
        usage["health"] = 2
        expected_decision = "PARTIAL_REFUND"
        expected_percentage = 50
    else:
        primary = benefits[0]

        if percentage == 50:
            usage[primary] = policy["benefit_rules"][primary][
                "partial_refund_min_inclusive"
            ]
            expected_decision = "PARTIAL_REFUND"

        elif percentage == 0:
            usage[primary] = policy["benefit_rules"][primary][
                "no_refund_if_usage_gt"
            ] + 1
            expected_decision = "NO_REFUND"

        else:
            expected_decision = "FULL_REFUND"

        expected_percentage = percentage

    # Avoid overwriting any existing record.
    for table in (repo.customers, repo.subscriptions, repo.usage):
        if table.get_item(
            Key={"customer_id": customer_id}
        ).get("Item"):
            raise RuntimeError(
                f"Test ID already exists: {customer_id}. "
                "No existing record was overwritten."
            )

    customer = {
        "customer_id": customer_id,
        "first_name": "RefundTest",
        "last_name": "Customer",
        "email": f"{customer_id.lower()}@example.com",
        "created_at": "2026-12-01T00:00:00Z"
    }

    subscription = {
        "customer_id": customer_id,
        "plan_id": plan,
        "benefits": benefits,
        "annual_price_inr": plan_info["annual_price_inr"],
        "currency": "INR",
        "status": "ACTIVE",
        "start_date": "2026-04-01",
        "end_date": "2027-03-31"
    }

    usage_record = {
        "customer_id": customer_id,
        "usage_counts": usage,
        "applicable_benefits": benefits,
        "record_version": "1.1"
    }

    TEST_IDS.append(customer_id)

    repo.customers.put_item(Item=customer)
    repo.subscriptions.put_item(Item=subscription)
    repo.usage.put_item(Item=usage_record)

    CASES.append({
        "customer_id": customer_id,
        "plan": plan,
        "expected_decision": expected_decision,
        "expected_percentage": expected_percentage
    })


def run_test(case):
    payload = {
        "customer_id": case["customer_id"],
        "reason_code": "UNSATISFIED_SERVICE",
        "context": {
            "customer_comment": "Automated refund matrix test"
        }
    }

    request = Request(
        API + "/api/v1/cancellations/preview",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    with urlopen(request, timeout=20) as response:
        result = json.loads(response.read())

    actual = result["decision"]
    percentage = result["refund_percentage"]

    passed = (
        actual == case["expected_decision"]
        and percentage == case["expected_percentage"]
    )

    print(
        f"{'PASS' if passed else 'FAIL'} | "
        f"{case['plan']:8} | "
        f"{case['customer_id']:28} | "
        f"{actual:14} | {percentage}%"
    )

    if not passed:
        raise AssertionError(f"Unexpected result: {result}")


try:
    print("Creating temporary local test customers...\n")

    for plan in ("BASIC", "PREMIUM", "ULTRA"):
        for percentage in (100, 50, 0):
            customer_id = f"ZZTEST_{plan}_{percentage}"
            create_test_customer(customer_id, plan, percentage)

    # Explicitly validate the corrected Health usage = 2 rule.
    create_test_customer(
        "ZZTEST_PREMIUM_HEALTH_2",
        "PREMIUM",
        50,
        health_test=True
    )

    print("Running 10 API preview tests...\n")

    for case in CASES:
        run_test(case)

    print("\nRESULT: 10/10 tests passed")

finally:
    print("\nRemoving temporary test records...")

    for customer_id in TEST_IDS:
        repo.customers.delete_item(
            Key={"customer_id": customer_id}
        )
        repo.subscriptions.delete_item(
            Key={"customer_id": customer_id}
        )
        repo.usage.delete_item(
            Key={"customer_id": customer_id}
        )

    print("Temporary records cleaned up.")
