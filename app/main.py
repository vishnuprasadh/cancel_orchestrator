from fastapi import FastAPI

from app.api.graphql import graphql_router
from app.api.rest import router as rest_router
from app.config import get_settings

settings = get_settings()

app = FastAPI(
    title=settings.api_title,
    version=settings.api_version,
    description=(
        "Subscription cancellation eligibility and refund preview API. "
        "This learning application calculates decisions only; it does not execute payments."
    ),
)

@app.get("/health", tags=["system"])
def health():
    return {
        "status": "ok",
        "application": "cancel_orchestrator",
        "environment": settings.app_env,
        "region": settings.aws_region,
    }

app.include_router(rest_router, prefix="/api/v1")
app.include_router(graphql_router, prefix="/graphql")
