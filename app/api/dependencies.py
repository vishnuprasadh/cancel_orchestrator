from functools import lru_cache

from app.config import get_settings
from app.database.repository import DynamoDBRepository


@lru_cache(maxsize=1)
def get_repository() -> DynamoDBRepository:
    # Constructed lazily on first request, not during module import.
    return DynamoDBRepository(get_settings())
