from typing import Any, Literal

from pydantic import BaseModel, Field


class ConnectionRequest(BaseModel):
    name: str = Field(default="local", min_length=1, max_length=80)
    uri: str = Field(min_length=10)


class QueryRequest(BaseModel):
    filter: dict[str, Any] = Field(default_factory=dict)
    projection: dict[str, Any] | None = None
    sort: dict[str, int] | None = None
    limit: int = 20
    skip: int = 0


class AggregateRequest(BaseModel):
    pipeline: list[dict[str, Any]] = Field(default_factory=list)
    limit: int = 20


class SimpleCondition(BaseModel):
    field: str
    operator: Literal[
        "equals",
        "not equals",
        "contains",
        "starts with",
        "greater than",
        "less than",
        "exists",
        "in",
    ]
    value: Any = None


class SimpleFilterRequest(BaseModel):
    mode: Literal["AND", "OR"] = "AND"
    conditions: list[SimpleCondition] = Field(default_factory=list)


class IndexRequest(BaseModel):
    keys: dict[str, int]
    unique: bool = False
    sparse: bool = False
    name: str | None = None
