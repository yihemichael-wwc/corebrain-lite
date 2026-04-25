from __future__ import annotations

from pydantic import BaseModel, Field


class Task(BaseModel):
    id: str
    title: str
    task_type: str
    status: str = "pending"
    priority: int = 3
    domain: str = "core"
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)
    metadata_json: dict = Field(default_factory=dict)
