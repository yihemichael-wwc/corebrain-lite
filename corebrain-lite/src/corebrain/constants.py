from __future__ import annotations

ENTITY_TYPES = {
    "person", "organization", "project", "document", "concept",
    "task", "conversation", "note", "source", "event", "asset",
}

TASK_STATUSES = {"pending", "scheduled", "running", "blocked", "done", "failed", "canceled"}
SOURCE_TYPES = {"note", "webpage", "file", "email", "chat", "meeting", "csv", "json", "api"}
PAGE_TYPES = {"entity", "task", "conversation", "report", "note", "domain-definition"}

CORE_RELATIONS = {
    "related_to", "belongs_to", "mentions", "references", "created_by",
    "assigned_to", "sourced_from", "follows", "supports", "derived_from", "involved_in", "part_of",
}
