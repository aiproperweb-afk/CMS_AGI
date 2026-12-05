"""Serialization helpers for MongoDB documents, Pydantic models, and API payloads."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from bson import ObjectId


def utc_now() -> datetime:
    """Return timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def to_serializable(value: Any) -> Any:
    """Convert BSON/datetime/Enum/Pydantic values into JSON-safe Python primitives."""
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc).isoformat()
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {str(k): to_serializable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [to_serializable(item) for item in value]
    return value


def serialize_mongo_doc(doc: dict[str, Any] | None) -> dict[str, Any] | None:
    """Convert a MongoDB document into an API-safe dictionary without internal _id leakage."""
    if doc is None:
        return None
    cleaned = dict(doc)
    cleaned.pop("_id", None)
    return to_serializable(cleaned)
