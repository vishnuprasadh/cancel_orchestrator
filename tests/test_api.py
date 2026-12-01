import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.api.dependencies import get_repository


ROOT = Path(__file__).resolve().parents[1]
POLICY = {
    "policy_id": "REFUND_POLICY",
    "version": "1.1",
    "currency": "INR",
    "refund_percentages": {"FULL": 100, "PARTIAL": 50, "NONE": 0},
    "plans": {
        "BASIC": {"annual_price_inr": 500, "benefits": ["shipping"]},
        "PREMIUM": {"annual_price_inr": 1000, "benefits": ["shipping", "video", "health"]},
        "ULTRA": {"annual_price_inr": 2000, "benefits": ["shipping", "video", "health", "audio", "ebooks", "photo"]},
    },
    "benefit_rules": {
        "shipping": {"no_refund_if_usage_gt": 3, "partial_refund_min_inclusive": 1, "partial_refund_max_inclusive": 3},
        "health": {"no_refund_if_usage_gt": 2, "partial_refund_min_inclusive": 1, "partial_refund_max_inclusive": 1, "manual_review_exact_usage": [2]},
        "video": {"no_refund_if_usage_gt": 1, "partial_refund_min_inclusive": 1, "partial_refund_max_inclusive": 1},
        "audio": {"no_refund_if_usage_gt": 3, "partial_refund_min_inclusive": 1, "partial_refund_max_inclusive": 3},
        "ebooks": {"no_refund_if_usage_gt": 3, "partial_refund_min_inclusive": 1, "partial_refund_max_inclusive": 3},
        "photo": {"no_refund_if_usage_gt": 5, "partial_refund_min_inclusive": 1, "partial_refund_max_inclusive": 5},
    },
    "cancellation_eligibility": {"eligible_statuses": ["ACTIVE"]},
}


class FakeRepository:
    def __init__(self):
        self.customer = {
            "customer_id": "C00001",
            "first_name": "Demo00001",
            "last_name": "Customer",
            "email": "c00001@example.com",
        }
        self.subscription = {
            "customer_id": "C00001",
            "plan_id": "BASIC",
            "annual_price_inr": 500,
            "currency": "INR",
            "status": "ACTIVE",
            "benefits": ["shipping"],
        }
        self.usage = {
            "customer_id": "C00001",
            "applicable_benefits": ["shipping"],
            "usage_counts": {"shipping": 2},
        }
        self.cancellations = {}
        self.reasons = {
            code: {"reason_code": code, "display_name": code}
            for code in [
                "UNSATISFIED_SERVICE", "BAD_QUALITY_PRODUCT",
                "DELAYED_SHIPMENT", "TECHNICAL_ISSUE"
            ]
        }

    def get_customer(self, customer_id):
        return self.customer if customer_id == self.customer["customer_id"] else None

    def get_subscription(self, customer_id):
        return self.subscription if customer_id == self.subscription["customer_id"] else None

    def get_benefit_usage(self, customer_id):
        return self.usage if customer_id == self.usage["customer_id"] else None

    def get_cancellation_reason(self, reason_code):
        return self.reasons.get(reason_code)

    def get_active_policy(self):
        return POLICY

    def create_cancellation(self, cancellation):
        cid = cancellation["cancellation_id"]
        if cid in self.cancellations:
            old = self.cancellations[cid]
            if old["request_fingerprint"] != cancellation["request_fingerprint"]:
                from app.database.repository import IdempotencyConflict
                raise IdempotencyConflict("Idempotency conflict")
            return old, False
        self.cancellations[cid] = cancellation
        return cancellation, True

    def get_cancellation(self, cancellation_id):
        return self.cancellations.get(cancellation_id)


@pytest.fixture()
def client():
    fake = FakeRepository()
    app.dependency_overrides[get_repository] = lambda: fake
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_get_customer(client):
    response = client.get("/api/v1/customers/C00001")
    assert response.status_code == 200
    assert response.json()["customer_id"] == "C00001"


def test_preview_cancellation_rest(client):
    response = client.post(
        "/api/v1/cancellations/preview",
        json={
            "customer_id": "C00001",
            "reason_code": "UNSATISFIED_SERVICE",
            "context": {"customer_comment": "Service did not meet expectations"},
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["decision"] == "PARTIAL_REFUND"
    assert body["refund_percentage"] == 50
    assert body["refund_amount_inr"] == 250.0
    assert body["refund_execution"] == "NOT_EXECUTED"


def test_submit_cancellation_persists_record_but_does_not_execute_payment(client):
    response = client.post(
        "/api/v1/cancellations",
        json={
            "customer_id": "C00001",
            "reason_code": "DELAYED_SHIPMENT",
            "idempotency_key": "test-cancel-001",
            "context": {"customer_comment": "Shipment took too long"},
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "CANCELLATION_REQUESTED"
    assert body["refund_percentage"] == 50
    assert body["refund_execution"] == "NOT_EXECUTED"


def test_invalid_reason_rejected(client):
    response = client.post(
        "/api/v1/cancellations/preview",
        json={"customer_id": "C00001", "reason_code": "NOT_A_REASON"},
    )
    assert response.status_code == 422


def test_graphql_preview(client):
    query = """
    query {
      cancellationPreview(
        customerId: "C00001",
        reasonCode: "UNSATISFIED_SERVICE"
      ) {
        customerId
        decision
        refundPercentage
        refundAmountInr
      }
    }
    """
    response = client.post("/graphql", json={"query": query})
    assert response.status_code == 200
    body = response.json()
    assert "errors" not in body
    result = body["data"]["cancellationPreview"]
    assert result["decision"] == "PARTIAL_REFUND"
    assert result["refundPercentage"] == 50


def test_graphql_submit_cancellation(client):
    query = """
    mutation {
      submitCancellation(
        customerId: "C00001",
        reasonCode: "UNSATISFIED_SERVICE",
        idempotencyKey: "graphql-test-001",
        context: {customer_comment: "Service did not meet expectations"}
      ) {
        cancellationId
        status
        refundPercentage
        replayed
      }
    }
    """
    response = client.post("/graphql", json={"query": query})
    assert response.status_code == 200
    body = response.json()
    assert "errors" not in body
    result = body["data"]["submitCancellation"]
    assert result["status"] == "CANCELLATION_REQUESTED"
    assert result["refundPercentage"] == 50
    assert result["replayed"] is False
