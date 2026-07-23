import time
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.errors import OperationFailure

from app.config import get_settings
from app.exceptions import AppError
from app.services.bson_helper import require_object_id, serialize_bson
from app.services.query_parser import reject_blocked_operators, validate_pipeline

INVALID_NAME_CHARS = {'\x00', '/', '\\', '"'}


def validate_database_name(name: str) -> str:
    if not name or any(char in name for char in INVALID_NAME_CHARS):
        raise AppError("INVALID_DATABASE", "Tên database không hợp lệ")
    if name in {".", ".."} or "$" in name:
        raise AppError("INVALID_DATABASE", "Tên database không hợp lệ")
    return name


def validate_collection_name(name: str) -> str:
    if not name or any(char in name for char in INVALID_NAME_CHARS):
        raise AppError("INVALID_COLLECTION", "Tên collection không hợp lệ")
    if name.startswith("system.") or name in {".", ".."}:
        raise AppError("INVALID_COLLECTION", "Tên collection không hợp lệ")
    return name


class MongoDBService:
    def __init__(self, client: MongoClient):
        self.client = client
        self.settings = get_settings()

    def ping(self) -> dict[str, Any]:
        return self.client.admin.command("ping")

    def list_databases(self) -> list[dict[str, Any]]:
        try:
            databases = self.client.list_databases()
            return [
                {
                    "name": db.get("name"),
                    "size_on_disk": db.get("sizeOnDisk", 0),
                    "empty": db.get("empty", False),
                }
                for db in databases
            ]
        except TypeError:
            return [
                {"name": name, "size_on_disk": 0, "empty": False}
                for name in self.client.list_database_names()
            ]

    def list_collections(self, database: str) -> list[dict[str, Any]]:
        database = validate_database_name(database)
        db = self.client[database]
        return [
            {
                "name": name,
                "document_count": None,
                "size": None,
                "index_count": None,
            }
            for name in sorted(db.list_collection_names())
        ]

    def collection_stats(self, database: str, collection: str) -> dict[str, Any]:
        database = validate_database_name(database)
        collection = validate_collection_name(collection)
        db = self.client[database]
        coll = db[collection]
        try:
            stats = db.command("collstats", collection)
            size = stats.get("size", 0)
            count = stats.get("count", coll.count_documents({}))
        except (OperationFailure, TypeError):
            size = 0
            count = coll.count_documents({})
        return {
            "name": collection,
            "document_count": count,
            "size": size,
            "index_count": len(list(coll.list_indexes())),
        }

    def count_documents(self, database: str, collection: str, filter_doc: dict[str, Any]) -> int:
        coll = self._collection(database, collection)
        reject_blocked_operators(filter_doc)
        if not filter_doc:
            try:
                return coll.estimated_document_count(maxTimeMS=self.settings.mongodb_query_timeout_ms)
            except TypeError:
                return coll.estimated_document_count()
        return coll.count_documents(filter_doc, maxTimeMS=self.settings.mongodb_query_timeout_ms)

    def find_documents(
        self,
        database: str,
        collection: str,
        filter_doc: dict[str, Any] | None = None,
        projection: dict[str, Any] | None = None,
        sort: list[tuple[str, int]] | None = None,
        limit: int = 20,
        skip: int = 0,
    ) -> list[dict[str, Any]]:
        coll = self._collection(database, collection)
        reject_blocked_operators(filter_doc or {})
        reject_blocked_operators(projection or {})
        safe_limit = min(max(int(limit), 1), self.settings.max_query_limit)
        cursor = coll.find(filter_doc or {}, projection=projection, max_time_ms=self.settings.mongodb_query_timeout_ms)
        if sort:
            cursor = cursor.sort(sort)
        cursor = cursor.skip(max(int(skip), 0)).limit(safe_limit)
        return [serialize_bson(doc) for doc in cursor]

    def search_documents_any_value(
        self,
        database: str,
        collection: str,
        search_text: str,
        filter_doc: dict[str, Any] | None = None,
        projection: dict[str, Any] | None = None,
        sort: list[tuple[str, int]] | None = None,
        limit: int = 20,
        skip: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        needle = search_text.strip().lower()
        if not needle:
            total = self.count_documents(database, collection, filter_doc or {})
            docs = self.find_documents(database, collection, filter_doc, projection, sort, limit, skip)
            return docs, total
        scan_limit = self.settings.max_query_limit
        candidates = self.find_documents(database, collection, filter_doc, projection, None, scan_limit, 0)
        matched = [doc for doc in candidates if needle in str(serialize_bson(doc)).lower()]
        if sort:
            for field, direction in reversed(sort):
                matched = sorted(
                    matched,
                    key=lambda doc, sort_field=field: _sort_value(doc, sort_field),
                    reverse=direction == -1,
                )
        safe_skip = max(int(skip), 0)
        safe_limit = min(max(int(limit), 1), self.settings.max_query_limit)
        return matched[safe_skip : safe_skip + safe_limit], len(matched)

    def get_document(self, database: str, collection: str, document_id: str) -> dict[str, Any]:
        coll = self._collection(database, collection)
        document = _find_by_document_id(coll, document_id)
        if not document:
            raise AppError("DOCUMENT_NOT_FOUND", "Không tìm thấy document", 404)
        return serialize_bson(document)

    def insert_document(self, database: str, collection: str, document: dict[str, Any]) -> str:
        coll = self._collection(database, collection)
        result = coll.insert_one(document)
        return str(result.inserted_id)

    def update_document(
        self, database: str, collection: str, document_id: str, document: dict[str, Any]
    ) -> int:
        coll = self._collection(database, collection)
        current = _find_by_document_id(coll, document_id)
        if not current:
            raise AppError("DOCUMENT_NOT_FOUND", "Không tìm thấy document", 404)
        replacement = {key: value for key, value in document.items() if key != "_id"}
        result = coll.replace_one({"_id": current["_id"]}, replacement)
        if result.matched_count == 0:
            raise AppError("DOCUMENT_NOT_FOUND", "Không tìm thấy document", 404)
        return result.modified_count

    def delete_document(self, database: str, collection: str, document_id: str) -> int:
        coll = self._collection(database, collection)
        current = _find_by_document_id(coll, document_id)
        if not current:
            raise AppError("DOCUMENT_NOT_FOUND", "Không tìm thấy document", 404)
        result = coll.delete_one({"_id": current["_id"]})
        if result.deleted_count == 0:
            raise AppError("DOCUMENT_NOT_FOUND", "Không tìm thấy document", 404)
        return result.deleted_count

    def upsert_document(self, database: str, collection: str, document: dict[str, Any]) -> str:
        coll = self._collection(database, collection)
        if not document.get("_id"):
            return self.insert_document(database, collection, document)
        oid = document["_id"] if isinstance(document["_id"], ObjectId) else require_object_id(str(document["_id"]))
        replacement = {key: value for key, value in document.items() if key != "_id"}
        coll.replace_one({"_id": oid}, replacement, upsert=True)
        return str(oid)

    def aggregate(
        self, database: str, collection: str, pipeline: list[dict[str, Any]], limit: int = 20
    ) -> list[dict[str, Any]]:
        coll = self._collection(database, collection)
        validate_pipeline(pipeline)
        safe_limit = min(max(int(limit), 1), self.settings.max_query_limit)
        pipeline_with_limit = [*pipeline, {"$limit": safe_limit}]
        cursor = coll.aggregate(pipeline_with_limit, maxTimeMS=self.settings.mongodb_query_timeout_ms)
        return [serialize_bson(doc) for doc in cursor]

    def list_indexes(self, database: str, collection: str) -> list[dict[str, Any]]:
        coll = self._collection(database, collection)
        return [
            {
                "name": index.get("name"),
                "key": list(index.get("key", {}).items()),
                "unique": index.get("unique", False),
                "sparse": index.get("sparse", False),
            }
            for index in coll.list_indexes()
        ]

    def create_index(
        self,
        database: str,
        collection: str,
        keys: dict[str, int],
        unique: bool = False,
        sparse: bool = False,
        name: str | None = None,
    ) -> str:
        coll = self._collection(database, collection)
        for direction in keys.values():
            if direction not in {1, -1}:
                raise AppError("INVALID_INDEX", "Index direction chỉ nhận 1 hoặc -1")
        key_list = [(field, ASCENDING if direction == 1 else DESCENDING) for field, direction in keys.items()]
        return coll.create_index(key_list, unique=unique, sparse=sparse, name=name)

    def drop_index(self, database: str, collection: str, index_name: str) -> None:
        if index_name == "_id_":
            raise AppError("INDEX_PROTECTED", "Không được xóa index _id_", 400)
        self._collection(database, collection).drop_index(index_name)

    def time_call(self, func: Any, *args: Any, **kwargs: Any) -> tuple[Any, float]:
        start = time.perf_counter()
        result = func(*args, **kwargs)
        return result, round((time.perf_counter() - start) * 1000, 2)

    def _collection(self, database: str, collection: str):
        return self.client[validate_database_name(database)][validate_collection_name(collection)]


def _find_by_document_id(collection: Any, document_id: str) -> dict[str, Any] | None:
    candidates: list[Any] = [document_id]
    if ObjectId.is_valid(document_id):
        candidates.insert(0, ObjectId(document_id))
    if document_id.isdigit():
        candidates.extend([int(document_id), float(document_id)])

    for candidate in candidates:
        document = collection.find_one({"_id": candidate})
        if document:
            return document

    for document in collection.find({}, {"_id": 1}):
        if str(serialize_bson(document.get("_id"))) == document_id:
            return collection.find_one({"_id": document["_id"]})
    return None


def _sort_value(document: dict[str, Any], dotted_field: str) -> str:
    value: Any = document
    for part in dotted_field.split("."):
        if not isinstance(value, dict):
            return ""
        value = value.get(part)
    return str(value or "").lower()


def coerce_object_id_filter(filter_doc: dict[str, Any]) -> dict[str, Any]:
    result = dict(filter_doc)
    if isinstance(result.get("_id"), str) and ObjectId.is_valid(result["_id"]):
        result["_id"] = ObjectId(result["_id"])
    return result
