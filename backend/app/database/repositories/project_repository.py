"""Project repository enforcing organization-level data isolation."""

from typing import Any

from pymongo import DESCENDING

from app.core.constants import CollectionName
from app.database.mongodb import MongoDBManager
from app.utils.serializers import serialize_mongo_doc, utc_now


class ProjectRepository:
    """Data access layer for projects collection."""

    def __init__(self, db_manager: MongoDBManager) -> None:
        self._db = db_manager

    @property
    def collection(self) -> Any:
        return self._db.get_collection(CollectionName.PROJECTS)

    async def create(self, doc: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        payload = {**doc, "created_at": now, "updated_at": now}
        await self.collection.insert_one(payload)
        return serialize_mongo_doc(payload) or {}

    async def get_by_id(self, project_id: str, organization_id: str) -> dict[str, Any] | None:
        doc = await self.collection.find_one(
            {"project_id": project_id, "organization_id": organization_id}
        )
        return serialize_mongo_doc(doc)

    async def list_by_organization(
        self,
        organization_id: str,
        *,
        limit: int = 50,
        skip: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        query = {"organization_id": organization_id}
        total = await self.collection.count_documents(query)
        cursor = (
            self.collection.find(query)
            .sort("created_at", DESCENDING)
            .skip(skip)
            .limit(limit)
        )
        docs = await cursor.to_list(length=limit)
        items = [serialize_mongo_doc(d) for d in docs if d is not None]
        return [item for item in items if item is not None], total

    async def update_by_id(
        self,
        project_id: str,
        organization_id: str,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        update_doc = {**updates, "updated_at": utc_now()}
        await self.collection.update_one(
            {"project_id": project_id, "organization_id": organization_id},
            {"$set": update_doc},
        )
        return await self.get_by_id(project_id, organization_id)
