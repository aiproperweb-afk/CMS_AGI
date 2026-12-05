"""Official MongoDB LangGraph checkpointer integration (langgraph-checkpoint-mongodb)."""

from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.mongodb import MongoDBSaver
from pymongo import MongoClient

from app.core.config import Settings, get_settings
from app.core.constants import CollectionName
from app.core.exceptions import DatabaseError
from app.core.logging import get_logger

logger = get_logger(__name__)


class CheckpointerManager:
    """Manages lifecycle of LangGraph's MongoDBSaver checkpointer."""

    def __init__(self) -> None:
        self._sync_client: Any | None = None
        self._saver: BaseCheckpointSaver | None = None

    @property
    def saver(self) -> BaseCheckpointSaver:
        if self._saver is None:
            raise DatabaseError("LangGraph checkpointer is not initialized")
        return self._saver

    def initialize(
        self,
        settings: Settings | None = None,
        *,
        sync_client_override: Any | None = None,
        saver_override: BaseCheckpointSaver | None = None,
    ) -> BaseCheckpointSaver:
        """Initialize MongoDBSaver backed by the configured MongoDB Atlas database."""
        if self._saver is not None:
            return self._saver

        if saver_override is not None:
            self._saver = saver_override
            return self._saver

        cfg = settings or get_settings()
        if sync_client_override is not None:
            self._sync_client = sync_client_override
        else:
            if not cfg.mongodb_uri:
                raise DatabaseError(
                    "MONGODB_URI is required to initialize MongoDBSaver checkpointer."
                )
            self._sync_client = MongoClient(
                cfg.mongodb_uri,
                connectTimeoutMS=cfg.mongodb_connect_timeout_ms,
                serverSelectionTimeoutMS=cfg.mongodb_server_selection_timeout_ms,
                maxPoolSize=50,
                minPoolSize=5,
            )

        try:
            self._saver = MongoDBSaver(
                client=self._sync_client,
                db_name=cfg.mongodb_database,
                checkpoint_collection_name=CollectionName.AGENT_CHECKPOINTS.value,
                writes_collection_name="agent_checkpoint_writes",
            )
        except Exception:
            if sync_client_override is None and self._sync_client is not None:
                self._sync_client.close()
                self._sync_client = None
            raise
        logger.info(
            "Initialized LangGraph MongoDBSaver checkpointer",
            extra={
                "extra_fields": {
                    "database": cfg.mongodb_database,
                    "collection": CollectionName.AGENT_CHECKPOINTS.value,
                }
            },
        )
        return self._saver

    def close(self) -> None:
        """Close underlying sync MongoClient used by MongoDBSaver."""
        if self._sync_client is not None:
            close_fn = getattr(self._sync_client, "close", None)
            if close_fn is not None:
                close_fn()
            self._sync_client = None
        self._saver = None


checkpointer_manager = CheckpointerManager()
