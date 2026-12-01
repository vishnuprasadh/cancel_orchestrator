from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies import get_repository
from app.api.models import (
    CancellationPreviewResponse,
    CancellationRequest,
    CancellationSubmitResponse,
)
from app.database.repository import (
    BenefitUsageNotFound,
    CustomerNotFound,
    IdempotencyConflict,
    InvalidCancellationReason,
    RepositoryError,
    SubscriptionNotFound,
)
from app.services.cancellation_service import CancellationService

router = APIRouter(tags=["cancellations", "customers"])


def _service(repository) -> CancellationService:
    return CancellationService(repository)


@router.get("/customers/{customer_id}")
def get_customer(customer_id: str, repository=Depends(get_repository)):
    try:
        return _service(repository).get_customer(customer_id)
    except CustomerNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/customers/{customer_id}/subscription")
def get_subscription(customer_id: str, repository=Depends(get_repository)):
    try:
        return _service(repository).get_subscription(customer_id)
    except SubscriptionNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/customers/{customer_id}/usage")
def get_usage(customer_id: str, repository=Depends(get_repository)):
    try:
        return _service(repository).get_usage(customer_id)
    except BenefitUsageNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/policies/active")
def get_active_policy(repository=Depends(get_repository)):
    try:
        return repository.get_active_policy()
    except RepositoryError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post(
    "/cancellations/preview",
    response_model=CancellationPreviewResponse,
)
def preview_cancellation(
    request: CancellationRequest,
    repository=Depends(get_repository),
):
    try:
        return _service(repository).preview(
            request.customer_id, request.reason_code, request.context
        )
    except (CustomerNotFound, SubscriptionNotFound, BenefitUsageNotFound) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidCancellationReason as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RepositoryError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post(
    "/cancellations",
    response_model=CancellationSubmitResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_cancellation(
    request: CancellationRequest,
    repository=Depends(get_repository),
):
    try:
        record, created = _service(repository).submit(
            request.customer_id,
            request.reason_code,
            request.idempotency_key,
            request.context,
        )
        return {**record, "replayed": not created}
    except (CustomerNotFound, SubscriptionNotFound, BenefitUsageNotFound) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidCancellationReason as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except IdempotencyConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RepositoryError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/cancellations/{cancellation_id}")
def get_cancellation(cancellation_id: str, repository=Depends(get_repository)):
    item = repository.get_cancellation(cancellation_id)
    if not item:
        raise HTTPException(
            status_code=404,
            detail=f"Cancellation '{cancellation_id}' was not found",
        )
    return item
