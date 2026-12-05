"""In-memory MongoDB Async + Sync test double compatible with PyMongo and MongoDBSaver."""

import copy
from collections import defaultdict
from threading import RLock
from types import SimpleNamespace
from typing import Any

from bson import ObjectId
from pymongo import IndexModel, UpdateOne
from pymongo.errors import DuplicateKeyError


def _get_nested(doc: dict[str, Any], dotted_key: str) -> Any:
    curr: Any = doc
    for part in dotted_key.split("."):
        if not isinstance(curr, dict) or part not in curr:
            return None
        curr = curr[part]
    return curr


def _matches(doc: dict[str, Any], query: dict[str, Any]) -> bool:
    for key, expected in query.items():
        if key == "$and":
            if not all(_matches(doc, sub) for sub in expected):
                return False
            continue
        if key == "$or":
            if not any(_matches(doc, sub) for sub in expected):
                return False
            continue

        actual = _get_nested(doc, key)
        if isinstance(expected, dict) and any(k.startswith("$") for k in expected):
            for op, val in expected.items():
                if op == "$eq" and actual != val:
                    return False
                elif op == "$ne" and actual == val:
                    return False
                elif op == "$lt" and not (actual is not None and actual < val):
                    return False
                elif op == "$lte" and not (actual is not None and actual <= val):
                    return False
                elif op == "$gt" and not (actual is not None and actual > val):
                    return False
                elif op == "$gte" and not (actual is not None and actual >= val):
                    return False
                elif op == "$in" and actual not in val:
                    return False
        else:
            if actual != expected:
                return False
    return True


def _apply_update(target: dict[str, Any], update: dict[str, Any], *, is_insert: bool) -> None:
    if "$set" in update:
        for k, v in update["$set"].items():
            target[k] = copy.deepcopy(v)
    if "$setOnInsert" in update and is_insert:
        for k, v in update["$setOnInsert"].items():
            target[k] = copy.deepcopy(v)


class _SharedMongoState:
    """Thread-safe shared backing store for sync and async in-memory clients."""

    def __init__(self) -> None:
        self.lock = RLock()
        self.dbs: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(dict)
        self.indexes: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(
            lambda: defaultdict(list)
        )


class _SyncCursor:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = docs

    def sort(self, key_or_list: Any, direction: int | None = None) -> "_SyncCursor":
        if isinstance(key_or_list, str):
            specs = [(key_or_list, direction or 1)]
        else:
            specs = list(key_or_list)
        for key, dir_val in reversed(specs):
            self._docs.sort(
                key=lambda d: (d.get(key) is None, d.get(key)),
                reverse=(dir_val == -1),
            )
        return self

    def limit(self, count: int) -> "_SyncCursor":
        if count and count > 0:
            self._docs = self._docs[:count]
        return self

    def skip(self, count: int) -> "_SyncCursor":
        if count and count > 0:
            self._docs = self._docs[count:]
        return self

    def __iter__(self):
        return iter(self._docs)


class InMemorySyncCollection:
    """Sync PyMongo Collection subset sufficient for MongoDBSaver."""

    def __init__(self, state: _SharedMongoState, db_name: str, name: str) -> None:
        self._state = state
        self._db_name = db_name
        self._name = name
        with self._state.lock:
            self._state.dbs[db_name].setdefault(name, [])

    def _docs(self) -> list[dict[str, Any]]:
        return self._state.dbs[self._db_name][self._name]

    def list_indexes(self) -> list[dict[str, Any]]:
        with self._state.lock:
            return copy.deepcopy(self._state.indexes[self._db_name][self._name])

    def create_index(self, keys: Any, unique: bool = False, name: str | None = None, **kwargs: Any) -> str:
        if isinstance(keys, str):
            key_list = [(keys, 1)]
        else:
            key_list = list(keys)
        idx_name = name or "_".join(f"{k}_{v}" for k, v in key_list)
        with self._state.lock:
            key_dict = {k: v for k, v in key_list}
            existing = self._state.indexes[self._db_name][self._name]
            for idx in existing:
                if idx["key"] == key_dict:
                    return idx["name"]
            existing.append({"name": idx_name, "key": key_dict, "unique": unique, **kwargs})
        return idx_name

    def _check_unique(self, candidate: dict[str, Any], ignore_idx: int | None = None) -> None:
        for idx in self._state.indexes[self._db_name][self._name]:
            if not idx.get("unique"):
                continue
            keys = list(idx["key"].keys())
            cand_vals = tuple(_get_nested(candidate, k) for k in keys)
            if all(v is None for v in cand_vals):
                continue
            for pos, existing in enumerate(self._docs()):
                if ignore_idx is not None and pos == ignore_idx:
                    continue
                if tuple(_get_nested(existing, k) for k in keys) == cand_vals:
                    raise DuplicateKeyError(f"Duplicate key error on index {idx['name']}")

    def find(
        self,
        query: dict[str, Any] | None = None,
        *,
        sort: list[tuple[str, int]] | None = None,
        limit: int | None = None,
    ) -> _SyncCursor:
        with self._state.lock:
            matched = [
                copy.deepcopy(doc)
                for doc in self._docs()
                if _matches(doc, query or {})
            ]
        cursor = _SyncCursor(matched)
        if sort:
            cursor.sort(sort)
        if limit:
            cursor.limit(limit)
        return cursor

    def find_one(self, query: dict[str, Any] | None = None) -> dict[str, Any] | None:
        with self._state.lock:
            for doc in self._docs():
                if _matches(doc, query or {}):
                    return copy.deepcopy(doc)
        return None

    def insert_one(self, doc: dict[str, Any]) -> None:
        with self._state.lock:
            item = copy.deepcopy(doc)
            item.setdefault("_id", ObjectId())
            self._check_unique(item)
            self._docs().append(item)

    def update_one(
        self,
        query: dict[str, Any],
        update: dict[str, Any],
        upsert: bool = False,
    ) -> SimpleNamespace:
        with self._state.lock:
            for idx, doc in enumerate(self._docs()):
                if _matches(doc, query):
                    candidate = copy.deepcopy(doc)
                    _apply_update(candidate, update, is_insert=False)
                    self._check_unique(candidate, ignore_idx=idx)
                    self._docs()[idx] = candidate
                    return SimpleNamespace(matched_count=1)
            if upsert:
                new_doc = {k: copy.deepcopy(v) for k, v in query.items() if not k.startswith("$")}
                new_doc.setdefault("_id", ObjectId())
                _apply_update(new_doc, update, is_insert=True)
                self._check_unique(new_doc)
                self._docs().append(new_doc)
            return SimpleNamespace(matched_count=0)

    def bulk_write(self, operations: list[UpdateOne]) -> None:
        for op in operations:
            self.update_one(op._filter, op._doc, upsert=op._upsert)

    def delete_many(self, query: dict[str, Any]) -> None:
        with self._state.lock:
            self._state.dbs[self._db_name][self._name] = [
                doc for doc in self._docs() if not _matches(doc, query)
            ]


class _AsyncCursor:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._cursor = _SyncCursor(docs)

    def sort(self, key_or_list: Any, direction: int | None = None) -> "_AsyncCursor":
        self._cursor.sort(key_or_list, direction)
        return self

    def skip(self, count: int) -> "_AsyncCursor":
        self._cursor.skip(count)
        return self

    def limit(self, count: int) -> "_AsyncCursor":
        self._cursor.limit(count)
        return self

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        docs = list(self._cursor)
        if length is not None and length > 0:
            return docs[:length]
        return docs


class InMemoryAsyncCollection:
    """Async PyMongo Collection subset wrapping InMemorySyncCollection."""

    def __init__(self, sync_col: InMemorySyncCollection) -> None:
        self._sync = sync_col

    async def create_indexes(self, indexes: list[IndexModel]) -> list[str]:
        names: list[str] = []
        for model in indexes:
            doc = model.document
            keys = list(doc["key"].items())
            unique = bool(doc.get("unique", False))
            name = doc.get("name")
            names.append(self._sync.create_index(keys, unique=unique, name=name))
        return names

    async def list_indexes_list(self) -> list[dict[str, Any]]:
        return self._sync.list_indexes()

    async def insert_one(self, doc: dict[str, Any]) -> None:
        self._sync.insert_one(doc)

    async def find_one(self, query: dict[str, Any] | None = None) -> dict[str, Any] | None:
        return self._sync.find_one(query)

    def find(self, query: dict[str, Any] | None = None) -> _AsyncCursor:
        return _AsyncCursor(list(self._sync.find(query)))

    async def count_documents(self, query: dict[str, Any] | None = None) -> int:
        return len(list(self._sync.find(query)))

    async def update_one(
        self,
        query: dict[str, Any],
        update: dict[str, Any],
        upsert: bool = False,
    ) -> SimpleNamespace:
        return self._sync.update_one(query, update, upsert=upsert)

    async def delete_many(self, query: dict[str, Any]) -> None:
        self._sync.delete_many(query)


class InMemorySyncDatabase:
    def __init__(self, state: _SharedMongoState, name: str) -> None:
        self._state = state
        self._name = name

    def __getitem__(self, col_name: str) -> InMemorySyncCollection:
        return InMemorySyncCollection(self._state, self._name, col_name)


class InMemoryAsyncDatabase:
    def __init__(self, state: _SharedMongoState, name: str) -> None:
        self._state = state
        self._name = name

    async def command(self, cmd: str) -> dict[str, Any]:
        if cmd == "ping":
            return {"ok": 1.0}
        return {"ok": 1.0}

    async def list_collection_names(self) -> list[str]:
        with self._state.lock:
            return list(self._state.dbs[self._name].keys())

    async def create_collection(self, name: str) -> None:
        with self._state.lock:
            self._state.dbs[self._name].setdefault(name, [])

    def __getitem__(self, col_name: str) -> InMemoryAsyncCollection:
        return InMemoryAsyncCollection(InMemorySyncCollection(self._state, self._name, col_name))


class InMemorySyncMongoClient:
    def __init__(self, state: _SharedMongoState) -> None:
        self._state = state

    def __getitem__(self, db_name: str) -> InMemorySyncDatabase:
        return InMemorySyncDatabase(self._state, db_name)

    def close(self) -> None:
        pass


class InMemoryAsyncMongoClient:
    def __init__(self, state: _SharedMongoState | None = None) -> None:
        self.state = state or _SharedMongoState()

    def __getitem__(self, db_name: str) -> InMemoryAsyncDatabase:
        return InMemoryAsyncDatabase(self.state, db_name)

    def sync_client(self) -> InMemorySyncMongoClient:
        return InMemorySyncMongoClient(self.state)

    def close(self) -> None:
        pass
