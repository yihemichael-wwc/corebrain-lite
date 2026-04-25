from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Entity:
    id: str
    canonical_name: str
    entity_type: str
    domain: str = "core"
    subtype: str | None = None
    status: str = "active"
    summary: str | None = None
    description: str | None = None
    confidence: float = 0.7
    metadata_json: dict = field(default_factory=dict)
    primary_page_path: str | None = None


@dataclass
class Source:
    id: str
    source_type: str
    title: str | None = None
    url: str | None = None
    platform: str | None = None
    author: str | None = None
    external_ref: str | None = None
    captured_at: str | None = None
    imported_at: str | None = None
    content_hash: str | None = None
    raw_path: str | None = None
    normalized_path: str | None = None
    metadata_json: dict = field(default_factory=dict)


@dataclass
class EntityLink:
    id: str
    from_entity_id: str
    relation_type: str
    to_entity_id: str
    directionality: str = "directed"
    weight: float = 1.0
    confidence: float = 0.7
    source_id: str | None = None
    valid_from: str | None = None
    valid_to: str | None = None
    created_at: str | None = None
    updated_at: str | None = None


@dataclass
class TimelineEvent:
    id: str
    entity_id: str
    event_type: str
    event_time: str
    title: str | None = None
    description: str | None = None
    source_id: str | None = None
    page_id: str | None = None
    related_entity_id: str | None = None
    task_id: str | None = None
    importance: int = 3
    confidence: float = 0.7
    metadata_json: dict = field(default_factory=dict)
    created_at: str | None = None


@dataclass
class Page:
    id: str
    page_type: str
    title: str
    slug: str
    path: str
    entity_id: str | None = None
    domain: str = "core"
    template_name: str | None = None
    status: str = "active"
    summary: str | None = None
    hash: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    indexed_at: str | None = None


@dataclass
class Task:
    id: str
    title: str
    description: str | None = None
    task_type: str = "followup"
    status: str = "pending"
    priority: int = 3
    domain: str = "core"
    owner_entity_id: str | None = None
    related_entity_id: str | None = None
    source_id: str | None = None
    conversation_id: str | None = None
    due_at: str | None = None
    scheduled_at: str | None = None
    completed_at: str | None = None
    result_summary: str | None = None
    metadata_json: dict = field(default_factory=dict)
    created_at: str | None = None
    updated_at: str | None = None


@dataclass
class Job:
    id: str
    job_type: str
    status: str = "pending"
    payload_json: dict = field(default_factory=dict)
    result_json: dict = field(default_factory=dict)
    priority: int = 3
    scheduled_at: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    retry_count: int = 0
    error_message: str | None = None
    created_at: str | None = None
