"""Environment-aware settings for local, AWS development, and ECS production."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv


def _load_environment_file() -> str:
    mode = os.getenv("APP_ENV", "local").strip().lower()
    filename = {
        "local": ".env.local",
        "aws": ".env.aws",
        "production": ".env.production",
    }.get(mode, ".env.local")
    path = Path.cwd() / filename
    if path.exists():
        load_dotenv(path, override=False)
    return mode


@dataclass(frozen=True)
class Settings:
    app_env: str
    aws_region: str
    aws_profile: str | None
    dynamodb_endpoint: str | None
    customers_table: str
    subscriptions_table: str
    usage_table: str
    policies_table: str
    reasons_table: str
    cancellations_table: str
    api_title: str = "Agentic Refund Cancellation API"
    api_version: str = "0.1.0"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    mode = _load_environment_file()
    region = os.getenv("AWS_REGION", "ap-southeast-2")

    if mode == "local":
        default_profile = "cancel_orchestrator_local"
        default_endpoint = "http://localhost:8001"
    elif mode == "aws":
        default_profile = "cancel_orchestrator_dev"
        default_endpoint = None
    elif mode == "production":
        # ECS task role supplies credentials. Do not set a personal CLI profile.
        default_profile = None
        default_endpoint = None
    else:
        raise ValueError(
            f"Unsupported APP_ENV={mode!r}; use local, aws or production"
        )

    profile_value = os.getenv("AWS_PROFILE", default_profile)
    endpoint_value = os.getenv(
        "DYNAMODB_ENDPOINT",
        os.getenv("DYNAMODB_LOCAL_ENDPOINT", default_endpoint or ""),
    )
    endpoint = endpoint_value.strip() or None

    return Settings(
        app_env=mode,
        aws_region=region,
        aws_profile=profile_value.strip() if profile_value else None,
        dynamodb_endpoint=endpoint,
        customers_table=os.getenv("CUSTOMERS_TABLE", "customers"),
        subscriptions_table=os.getenv("SUBSCRIPTIONS_TABLE", "subscriptions"),
        usage_table=os.getenv("USAGE_TABLE", "benefit_usage"),
        policies_table=os.getenv("POLICIES_TABLE", "refund_policies"),
        reasons_table=os.getenv("REASONS_TABLE", "cancellation_reasons"),
        cancellations_table=os.getenv("CANCELLATIONS_TABLE", "cancellations"),
    )


def clear_settings_cache() -> None:
    """Primarily for tests that change environment variables."""
    get_settings.cache_clear()
