import logging
from dataclasses import dataclass
from threading import RLock

from pymongo import MongoClient
from pymongo.errors import ServerSelectionTimeoutError

from app.config import get_settings
from app.security import sanitize_mongodb_uri
from app.services.mongodb_service import MongoDBService

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ActiveConnection:
    name: str
    safe_uri: str
    client: MongoClient


class ConnectionManager:
    def __init__(self) -> None:
        self._active: ActiveConnection | None = None
        self._lock = RLock()

    @property
    def active(self) -> ActiveConnection | None:
        with self._lock:
            return self._active

    def test(self, uri: str) -> None:
        settings = get_settings()
        client = MongoClient(
            uri,
            serverSelectionTimeoutMS=settings.mongodb_query_timeout_ms,
            connectTimeoutMS=settings.mongodb_query_timeout_ms,
        )
        try:
            client.admin.command("ping")
        finally:
            client.close()

    def connect(self, name: str, uri: str) -> ActiveConnection:
        settings = get_settings()
        safe_uri = sanitize_mongodb_uri(uri)
        client = MongoClient(
            uri,
            serverSelectionTimeoutMS=settings.mongodb_query_timeout_ms,
            connectTimeoutMS=settings.mongodb_query_timeout_ms,
        )
        try:
            client.admin.command("ping")
        except ServerSelectionTimeoutError:
            client.close()
            logger.warning("MongoDB connection failed: %s", safe_uri)
            raise
        with self._lock:
            previous = self._active
            self._active = ActiveConnection(name=name, safe_uri=safe_uri, client=client)
        if previous:
            previous.client.close()
        logger.info("MongoDB connected: %s", safe_uri)
        return self._active

    def service(self) -> MongoDBService:
        with self._lock:
            active = self._active
        if not active:
            raise RuntimeError("MongoDB chưa được kết nối")
        return MongoDBService(active.client)


connection_manager = ConnectionManager()
