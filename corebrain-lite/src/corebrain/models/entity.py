from __future__ import annotations

from pydantic import BaseModel, Field


class Entity(BaseModel):
    id: str
    canonical_name: str
    entity_type: str
    domain: str = "core"
    subtype: str | None = None
    status: str = "active"
    summary: str | None = None
    description: str | None = None
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)
    metadata_json: dict = Field(default_factory=dict)
    primary_page_path: str | None = None
