"""Repository for unified Phase 2 SiteModel persistence scoped by organization."""

from typing import Any

from pymongo import DESCENDING

from app.core.constants import CollectionName
from app.database.mongodb import MongoDBManager
from app.utils.serializers import serialize_mongo_doc, utc_now


class SiteModelRepository:
    """Organization-scoped data access for site_models collection."""

    def __init__(self, db_manager: MongoDBManager) -> None:
        self._db = db_manager

    @property
    def collection(self) -> Any:
        return self._db.get_collection(CollectionName.SITE_MODELS)

    async def upsert_site_model(self, doc: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        query = {
            "organization_id": doc["organization_id"],
            "analysis_id": doc["analysis_id"],
        }
        payload = {**doc, "updated_at": now}
        await self.collection.update_one(
            query,
            {"$set": payload, "$setOnInsert": {"created_at": now}},
            upsert=True,
        )
        stored = await self.collection.find_one(query)
        return serialize_mongo_doc(stored) or {}

    async def get_by_analysis(
        self,
        analysis_id: str,
        organization_id: str,
    ) -> dict[str, Any] | None:
        doc = await self.collection.find_one(
            {"analysis_id": analysis_id, "organization_id": organization_id}
        )
        return serialize_mongo_doc(doc)

    async def get_by_id(
        self,
        site_model_id: str,
        organization_id: str,
    ) -> dict[str, Any] | None:
        doc = await self.collection.find_one(
            {"site_model_id": site_model_id, "organization_id": organization_id}
        )
        return serialize_mongo_doc(doc)

    async def get_latest_for_project(
        self,
        project_id: str,
        organization_id: str,
    ) -> dict[str, Any] | None:
        cursor = (
            self.collection.find({"project_id": project_id, "organization_id": organization_id})
            .sort("created_at", DESCENDING)
            .limit(1)
        )
        docs = await cursor.to_list(length=1)
        return serialize_mongo_doc(docs[0]) if docs else None
