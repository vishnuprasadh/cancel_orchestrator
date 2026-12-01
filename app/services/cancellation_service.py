"""Application service: joins customer data, policy and refund engine."""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from app.database.repository import (
    ActivePolicyNotFound,
    BenefitUsageNotFound,
    CustomerNotFound,
    IdempotencyConflict,
    InvalidCancellationReason,
    RepositoryError,
    SubscriptionNotFound,
)
from app.services.refund_engine import evaluate_cancellation


def _fingerprint(customer_id: str, reason_code: str, context: dict[str, str]) -> str:
    encoded = json.dumps(
        {"customer_id": customer_id, "reason_code": reason_code, "context": context},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _cancellation_id(idempotency_key: str) -> str:
    digest = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()[:32]
    return f"CAN-{digest}"


class CancellationService:
    def __init__(self, repository):
        self.repository = repository

    def get_customer(self, customer_id: str) -> dict[str, Any]:
        item = self.repository.get_customer(customer_id)
        if not item:
            raise CustomerNotFound(f"Customer '{customer_id}' was not found")
        return item

    def get_subscription(self, customer_id: str) -> dict[str, Any]:
        item = self.repository.get_subscription(customer_id)
        if not item:
            raise SubscriptionNotFound(
                f"Subscription for customer '{customer_id}' was not found"
            )
        return item

    def get_usage(self, customer_id: str) -> dict[str, Any]:
        item = self.repository.get_benefit_usage(customer_id)
        if not item:
            raise BenefitUsageNotFound(
                f"Benefit usage for customer '{customer_id}' was not found"
            )
        return item

    def preview(
        self,
        customer_id: str,
        reason_code: str,
        context: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        reason = self.repository.get_cancellation_reason(reason_code)
        if not reason:
            raise InvalidCancellationReason(
                f"Cancellation reason '{reason_code}' is not configured"
            )

        customer = self.get_customer(customer_id)
        subscription = self.get_subscription(customer_id)
        usage = self.get_usage(customer_id)
        policy = self.repository.get_active_policy()

        decision = evaluate_cancellation(
            subscription=subscription,
            benefit_usage=usage,
            policy=policy,
            reason_code=reason_code,
        )
        return {
            **decision,
            "customer": {
                "customer_id": customer.get("customer_id"),
                "first_name": customer.get("first_name"),
                "last_name": customer.get("last_name"),
            },
            "plan_id": subscription.get("plan_id"),
            "annual_price_inr": subscription.get("annual_price_inr"),
            "reason": reason,
            "reason_context": context or {},
            "refund_execution": "NOT_EXECUTED",
        }

    def submit(
        self,
        customer_id: str,
        reason_code: str,
        idempotency_key: str | None = None,
        context: dict[str, str] | None = None,
    ) -> tuple[dict[str, Any], bool]:
        key = idempotency_key or str(uuid.uuid4())
        normalized_context = context or {}
        preview = self.preview(customer_id, reason_code, normalized_context)

        if not preview["cancellation_eligible"]:
            status = "NOT_ELIGIBLE"
        elif preview["decision"] == "MANUAL_REVIEW":
            status = "PENDING_MANUAL_REVIEW"
        else:
            status = "CANCELLATION_REQUESTED"

        fingerprint = _fingerprint(customer_id, reason_code, normalized_context)
        record = {
            "cancellation_id": _cancellation_id(key),
            "customer_id": customer_id,
            "reason_code": reason_code,
            "reason_context": normalized_context,
            "idempotency_key_hash": hashlib.sha256(key.encode("utf-8")).hexdigest(),
            "request_fingerprint": fingerprint,
            "status": status,
            "decision": preview["decision"],
            "cancellation_eligible": preview["cancellation_eligible"],
            "refund_percentage": preview["refund_percentage"],
            "refund_amount_inr": preview["refund_amount_inr"],
            "currency": preview["currency"],
            "policy_id": preview["policy_id"],
            "policy_version": preview["policy_version"],
            "explanation": preview["explanation"],
            "benefit_evaluations": preview["benefit_evaluations"],
            "refund_execution": "NOT_EXECUTED",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        return self.repository.create_cancellation(record)

    def get_cancellation(self, cancellation_id: str) -> dict[str, Any] | None:
        return self.repository.get_cancellation(cancellation_id)
