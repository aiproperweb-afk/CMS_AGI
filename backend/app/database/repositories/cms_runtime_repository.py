"""Repository for Phase 3 runtime CMS pages, versions, collection items, media, and settings."""

from typing import Any

from pymongo import ASCENDING, DESCENDING

from app.core.constants import CollectionName, ContentPublishStatus
from app.database.mongodb import MongoDBManager
from app.utils.serializers import serialize_mongo_doc, utc_now


class CMSRuntimeRepository:
    """Organization- and project-scoped persistence for generated CMS content."""

    def __init__(self, db_manager: MongoDBManager) -> None:
        self._db = db_manager

    @property
    def pages(self) -> Any:
        return self._db.get_collection(CollectionName.CMS_PAGES)

    @property
    def page_versions(self) -> Any:
        return self._db.get_collection(CollectionName.CMS_PAGE_VERSIONS)

    @property
    def collection_items(self) -> Any:
        return self._db.get_collection(CollectionName.CMS_COLLECTION_ITEMS)

    @property
    def media(self) -> Any:
        return self._db.get_collection(CollectionName.CMS_MEDIA)

    @property
    def settings(self) -> Any:
        return self._db.get_collection(CollectionName.CMS_SETTINGS)

    async def upsert_page(self, doc: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        query = {
            "organization_id": doc["organization_id"],
            "project_id": doc["project_id"],
            "route": doc["route"],
        }
        payload = {**doc, "updated_at": now}
        await self.pages.update_one(
            query,
            {"$set": payload, "$setOnInsert": {"created_at": now}},
            upsert=True,
        )
        stored = await self.pages.find_one(query)
        return serialize_mongo_doc(stored) or {}

    async def insert_page(self, doc: dict[str, Any]) -> dict[str, Any]:
        """Insert a new page; the unique route index rejects duplicates instead of overwriting."""
        now = utc_now()
        payload = {**doc, "created_at": now, "updated_at": now}
        await self.pages.insert_one(payload)
        return serialize_mongo_doc(payload) or {}

    async def get_page(
        self,
        page_id: str,
        project_id: str,
        organization_id: str,
    ) -> dict[str, Any] | None:
        doc = await self.pages.find_one(
            {
                "page_id": page_id,
                "project_id": project_id,
                "organization_id": organization_id,
            }
        )
        return serialize_mongo_doc(doc)

    async def get_page_by_route(
        self,
        route: str,
        project_id: str,
        organization_id: str,
    ) -> dict[str, Any] | None:
        doc = await self.pages.find_one(
            {"route": route, "project_id": project_id, "organization_id": organization_id}
        )
        return serialize_mongo_doc(doc)

    async def get_published_page_by_route(
        self,
        route: str,
        project_id: str,
        organization_id: str,
    ) -> dict[str, Any] | None:
        doc = await self.pages.find_one(
            {
                "route": route,
                "project_id": project_id,
                "organization_id": organization_id,
                "status": ContentPublishStatus.PUBLISHED.value,
            }
        )
        return serialize_mongo_doc(doc)

    async def list_pages(
        self,
        project_id: str,
        organization_id: str,
        *,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        cursor = (
            self.pages.find({"project_id": project_id, "organization_id": organization_id})
            .sort("route", ASCENDING)
            .limit(limit)
        )
        docs = await cursor.to_list(length=limit)
        return [item for d in docs if (item := serialize_mongo_doc(d)) is not None]

    async def update_page(
        self,
        page_id: str,
        project_id: str,
        organization_id: str,
        updates: dict[str, Any],
        *,
        expected_version: int | None = None,
    ) -> dict[str, Any] | None:
        """Update a page. With expected_version, return None if another write got there first."""
        query: dict[str, Any] = {
            "page_id": page_id,
            "project_id": project_id,
            "organization_id": organization_id,
        }
        if expected_version is not None:
            query["current_version"] = expected_version
        result = await self.pages.update_one(query, {"$set": {**updates, "updated_at": utc_now()}})
        if expected_version is not None and result.matched_count != 1:
            return None
        return await self.get_page(page_id, project_id, organization_id)

    async def create_page_version(self, doc: dict[str, Any]) -> dict[str, Any]:
        payload = {**doc, "created_at": utc_now()}
        await self.page_versions.insert_one(payload)
        return serialize_mongo_doc(payload) or {}

    async def list_page_versions(
        self,
        page_id: str,
        project_id: str,
        organization_id: str,
        *,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        cursor = (
            self.page_versions.find(
                {
                    "page_id": page_id,
                    "project_id": project_id,
                    "organization_id": organization_id,
                }
            )
            .sort("version_number", DESCENDING)
            .limit(limit)
        )
        docs = await cursor.to_list(length=limit)
        return [item for d in docs if (item := serialize_mongo_doc(d)) is not None]

    async def get_page_version(
        self,
        page_id: str,
        version_number: int,
        project_id: str,
        organization_id: str,
    ) -> dict[str, Any] | None:
        doc = await self.page_versions.find_one(
            {
                "page_id": page_id,
                "version_number": version_number,
                "project_id": project_id,
                "organization_id": organization_id,
            }
        )
        return serialize_mongo_doc(doc)

    async def create_collection_item(self, doc: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        payload = {**doc, "created_at": now, "updated_at": now}
        await self.collection_items.insert_one(payload)
        return serialize_mongo_doc(payload) or {}

    async def list_collection_items(
        self,
        project_id: str,
        organization_id: str,
        collection_name: str,
        *,
        published_only: bool = False,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {
            "project_id": project_id,
            "organization_id": organization_id,
            "collection_name": collection_name,
        }
        if published_only:
            query["status"] = ContentPublishStatus.PUBLISHED.value
        cursor = self.collection_items.find(query).sort("created_at", DESCENDING).limit(limit)
        docs = await cursor.to_list(length=limit)
        return [item for d in docs if (item := serialize_mongo_doc(d)) is not None]

    async def get_collection_item(
        self,
        item_id: str,
        project_id: str,
        organization_id: str,
    ) -> dict[str, Any] | None:
        doc = await self.collection_items.find_one(
            {
                "item_id": item_id,
                "project_id": project_id,
                "organization_id": organization_id,
            }
        )
        return serialize_mongo_doc(doc)

    async def update_collection_item(
        self,
        item_id: str,
        project_id: str,
        organization_id: str,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        await self.collection_items.update_one(
            {
                "item_id": item_id,
                "project_id": project_id,
                "organization_id": organization_id,
            },
            {"$set": {**updates, "updated_at": utc_now()}},
        )
        return await self.get_collection_item(item_id, project_id, organization_id)

    async def delete_collection_item(
        self,
        item_id: str,
        project_id: str,
        organization_id: str,
    ) -> bool:
        existing = await self.get_collection_item(item_id, project_id, organization_id)
        if existing is None:
            return False
        await self.collection_items.delete_many(
            {
                "item_id": item_id,
                "project_id": project_id,
                "organization_id": organization_id,
            }
        )
        return True

    async def create_media(self, doc: dict[str, Any]) -> dict[str, Any]:
        payload = {**doc, "created_at": utc_now()}
        await self.media.insert_one(payload)
        return serialize_mongo_doc(payload) or {}

    async def list_media(
        self,
        project_id: str,
        organization_id: str,
        *,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        cursor = (
            self.media.find({"project_id": project_id, "organization_id": organization_id})
            .sort("created_at", DESCENDING)
            .limit(limit)
        )
        docs = await cursor.to_list(length=limit)
        return [item for d in docs if (item := serialize_mongo_doc(d)) is not None]

    async def upsert_settings(self, doc: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        query = {
            "organization_id": doc["organization_id"],
            "project_id": doc["project_id"],
        }
        payload = {**doc, "updated_at": now}
        await self.settings.update_one(
            query,
            {"$set": payload, "$setOnInsert": {"created_at": now}},
            upsert=True,
        )
        stored = await self.settings.find_one(query)
        return serialize_mongo_doc(stored) or {}

    async def get_settings(
        self,
        project_id: str,
        organization_id: str,
    ) -> dict[str, Any] | None:
        doc = await self.settings.find_one(
            {"project_id": project_id, "organization_id": organization_id}
        )
        return serialize_mongo_doc(doc)
