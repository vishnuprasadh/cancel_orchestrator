from typing import Any

import strawberry
from fastapi import Depends, Request
from strawberry import Info
from strawberry.fastapi import GraphQLRouter
from strawberry.scalars import JSON
from starlette.concurrency import run_in_threadpool

from app.api.dependencies import get_repository
from app.services.cancellation_service import CancellationService


@strawberry.type
class CustomerType:
    customer_id: str
    first_name: str
    last_name: str
    email: str


@strawberry.type
class SubscriptionType:
    customer_id: str
    plan_id: str
    annual_price_inr: int
    currency: str
    status: str
    benefits: list[str]


@strawberry.type
class BenefitUsageType:
    customer_id: str
    applicable_benefits: list[str]
    usage_counts: JSON


@strawberry.type
class RefundPreviewType:
    customer_id: str
    plan_id: str
    cancellation_eligible: bool
    decision: str
    refund_percentage: int | None
    refund_amount_inr: float | None
    currency: str
    policy_id: str
    policy_version: str
    reason_code: str
    explanation: str
    benefit_evaluations: JSON
    refund_execution: str


@strawberry.type
class CancellationType:
    cancellation_id: str
    customer_id: str
    reason_code: str
    status: str
    decision: str
    cancellation_eligible: bool
    refund_percentage: int | None
    refund_amount_inr: float | None
    currency: str
    policy_id: str
    policy_version: str
    refund_execution: str
    created_at: str
    replayed: bool


async def get_graphql_context(
    request: Request,
    repository=Depends(get_repository),
) -> dict[str, Any]:
    return {"repository": repository}


@strawberry.type
class Query:
    @strawberry.field
    async def customer(self, info: Info, customer_id: str) -> CustomerType | None:
        item = await run_in_threadpool(
            info.context["repository"].get_customer, customer_id
        )
        if not item:
            return None
        return CustomerType(
            customer_id=item["customer_id"],
            first_name=item.get("first_name", ""),
            last_name=item.get("last_name", ""),
            email=item.get("email", ""),
        )

    @strawberry.field
    async def subscription(
        self, info: Info, customer_id: str
    ) -> SubscriptionType | None:
        item = await run_in_threadpool(
            info.context["repository"].get_subscription, customer_id
        )
        if not item:
            return None
        return SubscriptionType(
            customer_id=item["customer_id"],
            plan_id=item["plan_id"],
            annual_price_inr=int(item["annual_price_inr"]),
            currency=item.get("currency", "INR"),
            status=item.get("status", ""),
            benefits=item.get("benefits", []),
        )

    @strawberry.field
    async def benefit_usage(
        self, info: Info, customer_id: str
    ) -> BenefitUsageType | None:
        item = await run_in_threadpool(
            info.context["repository"].get_benefit_usage, customer_id
        )
        if not item:
            return None
        return BenefitUsageType(
            customer_id=item["customer_id"],
            applicable_benefits=item.get("applicable_benefits", []),
            usage_counts=item.get("usage_counts", {}),
        )

    @strawberry.field
    async def cancellation_preview(
        self,
        info: Info,
        customer_id: str,
        reason_code: str,
        context: JSON | None = None,
    ) -> RefundPreviewType:
        result = await run_in_threadpool(
            CancellationService(info.context["repository"]).preview,
            customer_id,
            reason_code,
            context or {},
        )
        return RefundPreviewType(
            customer_id=result["customer_id"],
            plan_id=result["plan_id"],
            cancellation_eligible=result["cancellation_eligible"],
            decision=result["decision"],
            refund_percentage=result["refund_percentage"],
            refund_amount_inr=result["refund_amount_inr"],
            currency=result["currency"],
            policy_id=result["policy_id"],
            policy_version=result["policy_version"],
            reason_code=result["reason_code"],
            explanation=result["explanation"],
            benefit_evaluations=result["benefit_evaluations"],
            refund_execution=result["refund_execution"],
        )


@strawberry.type
class Mutation:
    @strawberry.mutation
    async def submit_cancellation(
        self,
        info: Info,
        customer_id: str,
        reason_code: str,
        idempotency_key: str | None = None,
        context: JSON | None = None,
    ) -> CancellationType:
        record, created = await run_in_threadpool(
            CancellationService(info.context["repository"]).submit,
            customer_id,
            reason_code,
            idempotency_key,
            context or {},
        )
        return CancellationType(
            cancellation_id=record["cancellation_id"],
            customer_id=record["customer_id"],
            reason_code=record["reason_code"],
            status=record["status"],
            decision=record["decision"],
            cancellation_eligible=record["cancellation_eligible"],
            refund_percentage=record.get("refund_percentage"),
            refund_amount_inr=record.get("refund_amount_inr"),
            currency=record["currency"],
            policy_id=record["policy_id"],
            policy_version=record["policy_version"],
            refund_execution=record["refund_execution"],
            created_at=record["created_at"],
            replayed=not created,
        )


schema = strawberry.Schema(query=Query, mutation=Mutation)
graphql_router = GraphQLRouter(schema, context_getter=get_graphql_context)
