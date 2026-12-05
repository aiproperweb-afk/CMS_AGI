"""Approval repository for human-in-the-loop workflow checkpoints."""

from typing import Any

from pymongo import DESCENDING

from app.core.constants import CollectionName
from app.database.mongodb import MongoDBManager
from app.utils.serializers import serialize_mongo_doc, utc_now


class ApprovalRepository:
    """Data access layer for approvals collection."""

    def __init__(self, db_manager: MongoDBManager) -> None:
        self._db = db_manager

    @property
    def collection(self) -> Any:
        return self._db.get_collection(CollectionName.APPROVALS)

    async def create(self, doc: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        payload = {**doc, "created_at": now, "updated_at": now}
        await self.collection.insert_one(payload)
        return serialize_mongo_doc(payload) or {}

    async def get_by_id(self, approval_id: str, organization_id: str) -> dict[str, Any] | None:
        doc = await self.collection.find_one(
            {"approval_id": approval_id, "organization_id": organization_id}
        )
        return serialize_mongo_doc(doc)

    async def get_latest_for_thread(
        self,
        thread_id: str,
        organization_id: str,
    ) -> dict[str, Any] | None:
        cursor = (
            self.collection.find({"thread_id": thread_id, "organization_id": organization_id})
            .sort("created_at", DESCENDING)
            .limit(1)
        )
        docs = await cursor.to_list(length=1)
        return serialize_mongo_doc(docs[0]) if docs else None

    async def list_for_organization(
        self,
        organization_id: str,
        *,
        status: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"organization_id": organization_id}
        if status:
            query["status"] = status
        cursor = self.collection.find(query).sort("created_at", DESCENDING).limit(limit)
        docs = await cursor.to_list(length=limit)
        return [item for d in docs if (item := serialize_mongo_doc(d)) is not None]

    async def update_decision(
        self,
        approval_id: str,
        organization_id: str,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        now = utc_now()
        update_doc = {**updates, "updated_at": now, "decided_at": now}
        await self.collection.update_one(
            {"approval_id": approval_id, "organization_id": organization_id},
            {"$set": update_doc},
        )
        return await self.get_by_id(approval_id, organization_id)
