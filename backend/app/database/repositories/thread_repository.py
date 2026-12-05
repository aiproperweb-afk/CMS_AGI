"""Thread, execution log, and audit log repository with organization isolation."""

from typing import Any

from pymongo import ASCENDING, DESCENDING

from app.core.constants import CollectionName
from app.database.mongodb import MongoDBManager
from app.utils.serializers import serialize_mongo_doc, utc_now


class ThreadRepository:
    """Data access layer for agent_threads, execution_logs, and audit_logs."""

    def __init__(self, db_manager: MongoDBManager) -> None:
        self._db = db_manager

    @property
    def threads(self) -> Any:
        return self._db.get_collection(CollectionName.AGENT_THREADS)

    @property
    def execution_logs(self) -> Any:
        return self._db.get_collection(CollectionName.EXECUTION_LOGS)

    @property
    def audit_logs(self) -> Any:
        return self._db.get_collection(CollectionName.AUDIT_LOGS)

    async def create_thread(self, doc: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        payload = {**doc, "created_at": now, "updated_at": now}
        await self.threads.insert_one(payload)
        return serialize_mongo_doc(payload) or {}

    async def get_thread(self, thread_id: str, organization_id: str) -> dict[str, Any] | None:
        doc = await self.threads.find_one(
            {"thread_id": thread_id, "organization_id": organization_id}
        )
        return serialize_mongo_doc(doc)

    async def get_thread_unscoped(self, thread_id: str) -> dict[str, Any] | None:
        """Internal lookup used strictly to distinguish 404 vs 403 ownership denial."""
        doc = await self.threads.find_one({"thread_id": thread_id})
        return serialize_mongo_doc(doc)

    async def list_threads_by_organization(
        self,
        organization_id: str,
        *,
        project_id: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"organization_id": organization_id}
        if project_id:
            query["project_id"] = project_id
        cursor = self.threads.find(query).sort("created_at", DESCENDING).limit(limit)
        docs = await cursor.to_list(length=limit)
        return [item for d in docs if (item := serialize_mongo_doc(d)) is not None]

    async def update_thread(
        self,
        thread_id: str,
        organization_id: str,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        update_doc = {**updates, "updated_at": utc_now()}
        await self.threads.update_one(
            {"thread_id": thread_id, "organization_id": organization_id},
            {"$set": update_doc},
        )
        return await self.get_thread(thread_id, organization_id)

    async def append_execution_log(self, log_doc: dict[str, Any]) -> dict[str, Any]:
        payload = {**log_doc, "created_at": utc_now()}
        await self.execution_logs.insert_one(payload)
        return serialize_mongo_doc(payload) or {}

    async def get_execution_logs(
        self,
        thread_id: str,
        organization_id: str,
        *,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        cursor = (
            self.execution_logs.find(
                {"thread_id": thread_id, "organization_id": organization_id}
            )
            .sort("created_at", ASCENDING)
            .limit(limit)
        )
        docs = await cursor.to_list(length=limit)
        return [item for d in docs if (item := serialize_mongo_doc(d)) is not None]

    async def append_audit_log(self, audit_doc: dict[str, Any]) -> dict[str, Any]:
        payload = {**audit_doc, "created_at": utc_now()}
        await self.audit_logs.insert_one(payload)
        return serialize_mongo_doc(payload) or {}
