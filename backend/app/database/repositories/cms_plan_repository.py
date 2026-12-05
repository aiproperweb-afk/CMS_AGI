"""Repository for Phase 3 CMSPlans and CMS generation artifact manifests."""

from typing import Any

from pymongo import DESCENDING

from app.core.constants import CollectionName
from app.database.mongodb import MongoDBManager
from app.utils.serializers import serialize_mongo_doc, utc_now


class CMSPlanRepository:
    """Organization-scoped data access for cms_plans and cms_generation_runs."""

    def __init__(self, db_manager: MongoDBManager) -> None:
        self._db = db_manager

    @property
    def plans(self) -> Any:
        return self._db.get_collection(CollectionName.CMS_PLANS)

    @property
    def generation_runs(self) -> Any:
        return self._db.get_collection(CollectionName.CMS_GENERATION_RUNS)

    async def create_plan(self, doc: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        payload = {**doc, "created_at": now, "updated_at": now}
        await self.plans.insert_one(payload)
        return serialize_mongo_doc(payload) or {}

    async def get_plan(self, cms_plan_id: str, organization_id: str) -> dict[str, Any] | None:
        doc = await self.plans.find_one(
            {"cms_plan_id": cms_plan_id, "organization_id": organization_id}
        )
        return serialize_mongo_doc(doc)

    async def get_plan_unscoped(self, cms_plan_id: str) -> dict[str, Any] | None:
        doc = await self.plans.find_one({"cms_plan_id": cms_plan_id})
        return serialize_mongo_doc(doc)

    async def get_latest_plan_for_project(
        self,
        project_id: str,
        organization_id: str,
    ) -> dict[str, Any] | None:
        cursor = (
            self.plans.find({"project_id": project_id, "organization_id": organization_id})
            .sort("plan_version", DESCENDING)
            .limit(1)
        )
        docs = await cursor.to_list(length=1)
        return serialize_mongo_doc(docs[0]) if docs else None

    async def update_plan(
        self,
        cms_plan_id: str,
        organization_id: str,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        await self.plans.update_one(
            {"cms_plan_id": cms_plan_id, "organization_id": organization_id},
            {"$set": {**updates, "updated_at": utc_now()}},
        )
        return await self.get_plan(cms_plan_id, organization_id)

    async def upsert_generation_run(self, doc: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        query = {
            "organization_id": doc["organization_id"],
            "generation_id": doc["generation_id"],
        }
        payload = {**doc, "updated_at": now}
        await self.generation_runs.update_one(
            query,
            {"$set": payload, "$setOnInsert": {"created_at": now}},
            upsert=True,
        )
        stored = await self.generation_runs.find_one(query)
        return serialize_mongo_doc(stored) or {}

    async def get_latest_generation_for_project(
        self,
        project_id: str,
        organization_id: str,
    ) -> dict[str, Any] | None:
        cursor = (
            self.generation_runs.find(
                {"project_id": project_id, "organization_id": organization_id}
            )
            .sort("created_at", DESCENDING)
            .limit(1)
        )
        docs = await cursor.to_list(length=1)
        return serialize_mongo_doc(docs[0]) if docs else None
