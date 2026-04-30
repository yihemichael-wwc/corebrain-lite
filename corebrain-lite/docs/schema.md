# CoreBrain-Lite Schema

## 1. Core Principles

- The core stores only generic entities, relations, sources, timelines, tasks, pages, and jobs.
- Domain packs extend types, templates, and import logic.
- Markdown is the presentation layer.
- SQLite is the authoritative structure store.
- Search indexes are derived and must be refreshed after writes.

## 2. Canonical Tables

### `domains`
Namespace / pack definitions.

### `entities`
Canonical records for people, companies, projects, products, and concepts.

### `entity_aliases`
Alternate names or spellings for entities.

### `entity_links`
Relationships between entities.

### `sources`
Provenance records for imported or observed information.

Source rows should retain enough metadata to explain where imported content came from, including conversation-level identifiers when the import originated from chat/message data.

### `pages`
Markdown presentation artifacts for human reading.

Task pages should surface provenance when the underlying task originated from a message candidate, including `message_id`, `sender`, `timestamp`, `score`, `reason`, and a backreference to the originating conversation/message when available.

### `timeline_events`
Chronological events associated with entities or sources.

### `tasks`
Actionable follow-up items linked to entities or sources.

Task metadata may include extraction context such as candidate type, scoring signals, and source backreferences. For message-derived candidates, keep `candidate_type`, `message_id`, `sender`, `timestamp`, `score`, `reason`, and `matched_signals` available for review and page rendering.

Imported entity candidates should use a structured shape rather than flat strings when surfaced through preview/report payloads:
- `name`: canonical candidate label
- `source`: where the candidate came from (`payload`, `participants`, `sender_name`, `chat`, `frontmatter`, etc.)
- `confidence`: promotion confidence used by import rules
- `hint`: optional type/source hint from upstream input
- `promoted`: derived preview flag indicating whether `confidence >= entity_import.min_confidence`

### `search_index`
Derived text index for retrieval.

### `jobs`
Background work items for deferred processing.

## 3. Table Purposes

### 3.1 Structure tables
These tables hold canonical state:
- domains
- entities
- entity_aliases
- entity_links
- sources
- timeline_events
- tasks
- pages

### 3.2 Derived tables
These tables are generated or refreshed from canonical state:
- search_index
- jobs

## 4. Data Modeling Rules

- Use stable IDs for all primary records.
- Prefer upsert semantics for entities and sources.
- Keep source references attached whenever information is imported or inferred.
- Refresh page content after writes that affect presentation.
- Refresh search index after writes that affect retrieval.
- Avoid storing domain-specific assumptions in the core schema.

## 5. Phase 1 Scope

Phase 1 keeps the model intentionally small and stable:

- init
- source add
- entity upsert
- link
- event
- task create
- page render
- page get
- search
- doctor

## 6. Relationship to Modules

- The CLI exposes write/read commands.
- Services implement repository and workflow logic.
- Templates render pages from canonical records.
- Background jobs handle deferred cleanup and consolidation.
