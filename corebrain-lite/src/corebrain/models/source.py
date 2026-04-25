from __future__ import annotations

from pydantic import BaseModel, Field


class Source(BaseModel):
    id: str
    source_type: str
    title: str | None = None
    url: str | None = None
    platform: str | None = None
    author: str | None = None
    external_ref: str | None = None
    content_hash: str | None = None
    metadata_json: dict = Field(default_factory=dict)
