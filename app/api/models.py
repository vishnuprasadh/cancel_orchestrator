from typing import Literal, Any

from pydantic import BaseModel, Field, ConfigDict


ReasonCode = Literal[
    "UNSATISFIED_SERVICE",
    "BAD_QUALITY_PRODUCT",
    "DELAYED_SHIPMENT",
    "TECHNICAL_ISSUE",
]


class CancellationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: str = Field(min_length=1, max_length=64)
    reason_code: ReasonCode
    # Context is captured for the selected reason. The reason reference data
    # lists which fields the UI should collect; this milestone does not apply
    # separate refund overrides by reason.
    context: dict[str, str] = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)


class CancellationPreviewResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    customer_id: str
    cancellation_eligible: bool
    decision: str
    refund_percentage: int | None
    refund_amount_inr: float | None
    currency: str
    policy_id: str
    policy_version: str
    reason_code: str
    explanation: str
    refund_execution: str


class CancellationSubmitResponse(BaseModel):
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
    replayed: bool = False


class ErrorResponse(BaseModel):
    detail: str
