"""Repository for Phase 2 analysis runs, routes, pages, repository analyses, and artifacts."""

from typing import Any

from pymongo import ASCENDING, DESCENDING

from app.core.constants import CollectionName, RouteCrawlStatus
from app.database.mongodb import MongoDBManager
from app.utils.serializers import serialize_mongo_doc, utc_now


class AnalysisRepository:
    """Organization-scoped data access for Phase 2 analysis collections."""

    def __init__(self, db_manager: MongoDBManager) -> None:
        self._db = db_manager

    @property
    def analyses(self) -> Any:
        return self._db.get_collection(CollectionName.SITE_ANALYSES)

    @property
    def routes(self) -> Any:
        return self._db.get_collection(CollectionName.SITE_ROUTES)

    @property
    def pages(self) -> Any:
        return self._db.get_collection(CollectionName.SITE_PAGES)

    @property
    def repo_analyses(self) -> Any:
        return self._db.get_collection(CollectionName.REPOSITORY_ANALYSES)

    @property
    def artifacts(self) -> Any:
        return self._db.get_collection(CollectionName.ANALYSIS_ARTIFACTS)

    async def create_analysis(self, doc: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        payload = {**doc, "created_at": now, "updated_at": now}
        await self.analyses.insert_one(payload)
        return serialize_mongo_doc(payload) or {}

    async def get_analysis(
        self,
        analysis_id: str,
        organization_id: str,
    ) -> dict[str, Any] | None:
        doc = await self.analyses.find_one(
            {"analysis_id": analysis_id, "organization_id": organization_id}
        )
        return serialize_mongo_doc(doc)

    async def get_analysis_unscoped(self, analysis_id: str) -> dict[str, Any] | None:
        doc = await self.analyses.find_one({"analysis_id": analysis_id})
        return serialize_mongo_doc(doc)

    async def get_analysis_by_thread(
        self,
        thread_id: str,
        organization_id: str,
    ) -> dict[str, Any] | None:
        cursor = (
            self.analyses.find({"thread_id": thread_id, "organization_id": organization_id})
            .sort("created_at", DESCENDING)
            .limit(1)
        )
        docs = await cursor.to_list(length=1)
        return serialize_mongo_doc(docs[0]) if docs else None

    async def update_analysis(
        self,
        analysis_id: str,
        organization_id: str,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        await self.analyses.update_one(
            {"analysis_id": analysis_id, "organization_id": organization_id},
            {"$set": {**updates, "updated_at": utc_now()}},
        )
        return await self.get_analysis(analysis_id, organization_id)

    async def upsert_route(self, doc: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        query = {
            "analysis_id": doc["analysis_id"],
            "canonical_url": doc["canonical_url"],
        }
        payload = {**doc, "updated_at": now}
        await self.routes.update_one(
            query,
            {"$set": payload, "$setOnInsert": {"created_at": now}},
            upsert=True,
        )
        stored = await self.routes.find_one(query)
        return serialize_mongo_doc(stored) or {}

    async def list_routes(
        self,
        analysis_id: str,
        organization_id: str,
        *,
        status: RouteCrawlStatus | str | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> tuple[list[dict[str, Any]], int]:
        query: dict[str, Any] = {
            "analysis_id": analysis_id,
            "organization_id": organization_id,
        }
        if status is not None:
            query["crawl_status"] = status.value if isinstance(status, RouteCrawlStatus) else status
        total = await self.routes.count_documents(query)
        cursor = (
            self.routes.find(query)
            .sort("depth", ASCENDING)
            .skip(skip)
            .limit(limit)
        )
        docs = await cursor.to_list(length=limit)
        return [item for d in docs if (item := serialize_mongo_doc(d)) is not None], total

    async def upsert_page(self, doc: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        query = {
            "analysis_id": doc["analysis_id"],
            "canonical_url": doc["canonical_url"],
        }
        payload = {**doc, "updated_at": now}
        await self.pages.update_one(
            query,
            {"$set": payload, "$setOnInsert": {"created_at": now}},
            upsert=True,
        )
        stored = await self.pages.find_one(query)
        return serialize_mongo_doc(stored) or {}

    async def list_pages(
        self,
        analysis_id: str,
        organization_id: str,
        *,
        skip: int = 0,
        limit: int = 100,
    ) -> tuple[list[dict[str, Any]], int]:
        query = {"analysis_id": analysis_id, "organization_id": organization_id}
        total = await self.pages.count_documents(query)
        cursor = self.pages.find(query).sort("route_path", ASCENDING).skip(skip).limit(limit)
        docs = await cursor.to_list(length=limit)
        return [item for d in docs if (item := serialize_mongo_doc(d)) is not None], total

    async def upsert_repo_analysis(self, doc: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        query = {
            "organization_id": doc["organization_id"],
            "analysis_id": doc["analysis_id"],
            "role": doc["role"],
        }
        payload = {**doc, "updated_at": now}
        await self.repo_analyses.update_one(
            query,
            {"$set": payload, "$setOnInsert": {"created_at": now}},
            upsert=True,
        )
        stored = await self.repo_analyses.find_one(query)
        return serialize_mongo_doc(stored) or {}

    async def list_repo_analyses(
        self,
        analysis_id: str,
        organization_id: str,
    ) -> list[dict[str, Any]]:
        cursor = self.repo_analyses.find(
            {"analysis_id": analysis_id, "organization_id": organization_id}
        )
        docs = await cursor.to_list(length=10)
        return [item for d in docs if (item := serialize_mongo_doc(d)) is not None]

    async def create_artifact(self, doc: dict[str, Any]) -> dict[str, Any]:
        payload = {**doc, "created_at": utc_now()}
        await self.artifacts.insert_one(payload)
        return serialize_mongo_doc(payload) or {}

    async def upsert_report_artifact(self, doc: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        query = {
            "organization_id": doc["organization_id"],
            "analysis_id": doc["analysis_id"],
            "artifact_type": "analysis_report",
        }
        payload = {**doc, "updated_at": now}
        await self.artifacts.update_one(
            query,
            {"$set": payload, "$setOnInsert": {"created_at": now}},
            upsert=True,
        )
        stored = await self.artifacts.find_one(query)
        return serialize_mongo_doc(stored) or {}

    async def list_artifacts(
        self,
        analysis_id: str,
        organization_id: str,
        *,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        cursor = (
            self.artifacts.find({"analysis_id": analysis_id, "organization_id": organization_id})
            .sort("created_at", DESCENDING)
            .limit(limit)
        )
        docs = await cursor.to_list(length=limit)
        return [item for d in docs if (item := serialize_mongo_doc(d)) is not None]
