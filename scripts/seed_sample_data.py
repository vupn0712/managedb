from datetime import UTC, datetime, timedelta

from pymongo import MongoClient

from app.config import get_settings
from app.security import sanitize_mongodb_uri


settings = get_settings()
uri = "mongodb://localhost:27017"
client = MongoClient(uri, serverSelectionTimeoutMS=settings.mongodb_query_timeout_ms)
db = client["managedb_sample"]

users = [
    {"name": "Ada Lovelace", "email": "ada@example.com", "status": "active", "age": 28, "department": "Research", "created_at": datetime.now(UTC) - timedelta(days=5)},
    {"name": "Grace Hopper", "email": "grace@example.com", "status": "active", "age": 35, "department": "Engineering", "created_at": datetime.now(UTC) - timedelta(days=3)},
    {"name": "Alan Turing", "email": "alan@example.com", "status": "inactive", "age": 31, "department": "Research", "created_at": datetime.now(UTC) - timedelta(days=1)},
]
products = [
    {"sku": "MDB-001", "name": "Compass Notes", "price": 19.9, "tags": ["tool", "mongodb"]},
    {"sku": "MDB-002", "name": "Query Pad", "price": 29.5, "tags": ["editor", "json"]},
]
orders = [
    {"order_no": "ORD-1001", "status": "paid", "items": [{"sku": "MDB-001", "qty": 2}], "total": 39.8},
    {"order_no": "ORD-1002", "status": "pending", "items": [{"sku": "MDB-002", "qty": 1}], "total": 29.5},
]

for name, records in {"users": users, "products": products, "orders": orders}.items():
    db[name].delete_many({})
    db[name].insert_many(records)

print(f"Seeded managedb_sample via {sanitize_mongodb_uri(uri)}")
