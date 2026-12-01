"""DynamoDB repository adapter shared by local and AWS environments."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import boto3
from boto3.dynamodb.conditions import Attr
from botocore.exceptions import ClientError

from app.config import Settings


class RepositoryError(RuntimeError):
    pass


class CustomerNotFound(RepositoryError):
    pass


class SubscriptionNotFound(RepositoryError):
    pass


class BenefitUsageNotFound(RepositoryError):
    pass


class ActivePolicyNotFound(RepositoryError):
    pass


class InvalidCancellationReason(RepositoryError):
    pass


class IdempotencyConflict(RepositoryError):
    pass


def _plain(value: Any) -> Any:
    """Convert DynamoDB Decimal values to JSON-friendly Python numbers."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


def _dynamodb_safe(value: Any) -> Any:
    """DynamoDB's serializer rejects Python float; convert floats to Decimal."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {k: _dynamodb_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_dynamodb_safe(v) for v in value]
    return value


class DynamoDBRepository:
    def __init__(self, settings: Settings):
        self.settings = settings
        if settings.aws_profile:
            session = boto3.Session(
                profile_name=settings.aws_profile,
                region_name=settings.aws_region,
            )
        else:
            # Production: ECS task role / default AWS credential chain.
            session = boto3.Session(region_name=settings.aws_region)

        resource_options: dict[str, Any] = {"region_name": settings.aws_region}
        if settings.dynamodb_endpoint:
            resource_options["endpoint_url"] = settings.dynamodb_endpoint

        self.dynamodb = session.resource("dynamodb", **resource_options)
        self.customers = self.dynamodb.Table(settings.customers_table)
        self.subscriptions = self.dynamodb.Table(settings.subscriptions_table)
        self.usage = self.dynamodb.Table(settings.usage_table)
        self.policies = self.dynamodb.Table(settings.policies_table)
        self.reasons = self.dynamodb.Table(settings.reasons_table)
        self.cancellations = self.dynamodb.Table(settings.cancellations_table)

    def get_customer(self, customer_id: str) -> dict[str, Any] | None:
        item = self.customers.get_item(
            Key={"customer_id": customer_id}, ConsistentRead=True
        ).get("Item")
        return _plain(item) if item else None

    def get_subscription(self, customer_id: str) -> dict[str, Any] | None:
        item = self.subscriptions.get_item(
            Key={"customer_id": customer_id}, ConsistentRead=True
        ).get("Item")
        return _plain(item) if item else None

    def get_benefit_usage(self, customer_id: str) -> dict[str, Any] | None:
        item = self.usage.get_item(
            Key={"customer_id": customer_id}, ConsistentRead=True
        ).get("Item")
        return _plain(item) if item else None

    def get_cancellation_reason(self, reason_code: str) -> dict[str, Any] | None:
        item = self.reasons.get_item(
            Key={"reason_code": reason_code}, ConsistentRead=True
        ).get("Item")
        return _plain(item) if item else None

    def get_active_policy(self) -> dict[str, Any]:
        active_items: list[dict[str, Any]] = []
        scan_kwargs: dict[str, Any] = {
            "FilterExpression": Attr("status").eq("ACTIVE")
        }
        while True:
            response = self.policies.scan(**scan_kwargs)
            active_items.extend(response.get("Items", []))
            last_key = response.get("LastEvaluatedKey")
            if not last_key:
                break
            scan_kwargs["ExclusiveStartKey"] = last_key

        if not active_items:
            raise ActivePolicyNotFound("No ACTIVE refund policy was found")
        if len(active_items) > 1:
            versions = [str(item.get("version")) for item in active_items]
            raise RepositoryError(
                "More than one ACTIVE refund policy exists: "
                + ", ".join(versions)
            )

        item = _plain(active_items[0])
        policy_document = item.get("policy_document")
        if not isinstance(policy_document, dict):
            raise RepositoryError(
                "Active policy row does not contain a policy_document object"
            )
        return policy_document

    def create_cancellation(
        self, cancellation: dict[str, Any]
    ) -> tuple[dict[str, Any], bool]:
        """Conditionally create a cancellation; return (record, was_created).

        A repeat with the same idempotency key and same request returns the
        original item. Reusing the key for a different request is rejected.
        """
        item = _dynamodb_safe(cancellation)
        cancellation_id = item["cancellation_id"]
        fingerprint = item["request_fingerprint"]
        try:
            self.cancellations.put_item(
                Item=item,
                ConditionExpression="attribute_not_exists(cancellation_id)",
            )
            return _plain(item), True
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code")
            if code != "ConditionalCheckFailedException":
                raise

        existing = self.cancellations.get_item(
            Key={"cancellation_id": cancellation_id}, ConsistentRead=True
        ).get("Item")
        if not existing:
            raise RepositoryError(
                "Cancellation idempotency conflict: existing record could not be read"
            )
        existing = _plain(existing)
        if existing.get("request_fingerprint") != fingerprint:
            raise IdempotencyConflict(
                "This idempotency key was already used for a different cancellation request"
            )
        return existing, False

    def get_cancellation(self, cancellation_id: str) -> dict[str, Any] | None:
        item = self.cancellations.get_item(
            Key={"cancellation_id": cancellation_id}, ConsistentRead=True
        ).get("Item")
        return _plain(item) if item else None
