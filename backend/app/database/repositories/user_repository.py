"""User and Organization repository with unique constraints and tenant isolation."""

from typing import Any

from app.core.constants import CollectionName
from app.database.mongodb import MongoDBManager
from app.utils.serializers import serialize_mongo_doc, utc_now


class UserRepository:
    """Data access layer for users and organizations collections."""

    def __init__(self, db_manager: MongoDBManager) -> None:
        self._db = db_manager

    @property
    def users(self) -> Any:
        return self._db.get_collection(CollectionName.USERS)

    @property
    def organizations(self) -> Any:
        return self._db.get_collection(CollectionName.ORGANIZATIONS)

    async def create_organization(self, doc: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        payload = {**doc, "created_at": now, "updated_at": now}
        await self.organizations.insert_one(payload)
        return serialize_mongo_doc(payload) or {}

    async def get_organization_by_id(self, organization_id: str) -> dict[str, Any] | None:
        doc = await self.organizations.find_one({"organization_id": organization_id})
        return serialize_mongo_doc(doc)

    async def get_organization_by_slug(self, slug: str) -> dict[str, Any] | None:
        doc = await self.organizations.find_one({"slug": slug})
        return serialize_mongo_doc(doc)

    async def create_user(self, doc: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        payload = {**doc, "created_at": now, "updated_at": now}
        await self.users.insert_one(payload)
        return serialize_mongo_doc(payload) or {}

    async def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        doc = await self.users.find_one({"email": email.lower().strip()})
        return serialize_mongo_doc(doc)

    async def get_user_by_id(
        self,
        user_id: str,
        *,
        organization_id: str | None = None,
    ) -> dict[str, Any] | None:
        query: dict[str, Any] = {"user_id": user_id}
        if organization_id is not None:
            query["organization_id"] = organization_id
        doc = await self.users.find_one(query)
        return serialize_mongo_doc(doc)
