"""Centralized PyMongo Async connection manager for MongoDB Atlas."""

import time
from typing import Any

from pymongo import AsyncMongoClient
from pymongo.errors import PyMongoError

from app.core.config import Settings, get_settings
from app.core.constants import CollectionName
from app.core.exceptions import DatabaseError
from app.core.logging import get_logger
from app.database.collections import initialize_active_collections
from app.database.indexes import ensure_active_indexes

logger = get_logger(__name__)


class MongoDBManager:
    """Manages the singleton AsyncMongoClient connection pool and database handle."""

    def __init__(self) -> None:
        self._client: Any | None = None
        self._db: Any | None = None
        self._database_name: str = ""
        self._initialized: bool = False

    @property
    def is_connected(self) -> bool:
        return self._client is not None and self._db is not None

    @property
    def client(self) -> Any:
        if self._client is None:
            raise DatabaseError("MongoDB client is not initialized. Call connect() first.")
        return self._client

    @property
    def database(self) -> Any:
        if self._db is None:
            raise DatabaseError("MongoDB database is not initialized. Call connect() first.")
        return self._db

    @property
    def database_name(self) -> str:
        return self._database_name

    async def connect(
        self,
        settings: Settings | None = None,
        *,
        client_override: Any | None = None,
        initialize_schema: bool = True,
    ) -> Any:
        """Initialize reusable PyMongo Async connection and optionally verify collections/indexes."""
        if self._client is not None and self._db is not None:
            return self._db

        cfg = settings or get_settings()
        self._database_name = cfg.mongodb_database

        if client_override is not None:
            self._client = client_override
            self._db = self._client[self._database_name]
        else:
            if not cfg.mongodb_uri:
                raise DatabaseError(
                    "MONGODB_URI is not configured. Provide a valid MongoDB Atlas connection string."
                )
            try:
                self._client = AsyncMongoClient(
                    cfg.mongodb_uri,
                    connectTimeoutMS=cfg.mongodb_connect_timeout_ms,
                    serverSelectionTimeoutMS=cfg.mongodb_server_selection_timeout_ms,
                    maxPoolSize=50,
                    minPoolSize=5,
                )
                self._db = self._client[self._database_name]
                await self._db.command("ping")
            except PyMongoError as exc:
                self._client = None
                self._db = None
                logger.error(
                    "Failed to connect to MongoDB Atlas",
                    extra={"extra_fields": {"database": self._database_name, "error": str(exc)}},
                )
                raise DatabaseError(f"Unable to connect to MongoDB Atlas: {exc}") from exc

        if initialize_schema and not self._initialized:
            await initialize_active_collections(self._db)
            await ensure_active_indexes(self._db)
            self._initialized = True

        logger.info(
            "Connected to MongoDB Atlas",
            extra={"extra_fields": {"database": self._database_name}},
        )
        return self._db

    def get_collection(self, name: CollectionName | str) -> Any:
        """Return a typed collection handle from the active database."""
        col_name = name.value if isinstance(name, CollectionName) else str(name)
        return self.database[col_name]

    async def health_check(self) -> dict[str, Any]:
        """Ping MongoDB Atlas and measure round-trip latency."""
        if not self.is_connected:
            return {
                "connected": False,
                "database": self._database_name or get_settings().mongodb_database,
                "latency_ms": None,
                "error": "Database connection not initialized",
            }

        start = time.perf_counter()
        try:
            await self._db.command("ping")
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            return {
                "connected": True,
                "database": self._database_name,
                "latency_ms": latency_ms,
            }
        except Exception as exc:
            return {
                "connected": False,
                "database": self._database_name,
                "latency_ms": None,
                "error": str(exc),
            }

    async def close(self) -> None:
        """Gracefully close the PyMongo Async client."""
        if self._client is not None:
            close_fn = getattr(self._client, "close", None)
            if close_fn is not None:
                result = close_fn()
                if hasattr(result, "__await__"):
                    await result
            self._client = None
            self._db = None
            self._initialized = False
            logger.info("Closed MongoDB Atlas connection")


mongodb_manager = MongoDBManager()
