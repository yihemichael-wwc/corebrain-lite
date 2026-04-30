# CoreBrain-Lite Architecture & Module Interfaces

## 1. Architecture Overview

CoreBrain-Lite is built as a lightweight memory layer with two operating loops:

- **Brain-Agent Loop**: handles live interaction, retrieval, response, and write-back
- **Dream Cycle**: handles offline consolidation, cleanup, and repair

```text
┌──────────────────────────────────────────────┐
│  Interaction Layer                           │
│  Chat / CLI / Web UI / API                   │
└──────────────────────┬───────────────────────┘
                       │
┌──────────────────────▼───────────────────────┐
│  Brain-Agent Loop                             │
│  retrieve → reason → act → extract → write    │
└──────────────────────┬───────────────────────┘
                       │
┌──────────────────────▼───────────────────────┐
│  Memory Core                                  │
│  entity / source / relation / event / task    │
│  page / search index / timeline               │
└──────────────────────┬───────────────────────┘
                       │
┌──────────────────────▼───────────────────────┐
│  Dream Cycle                                  │
│  dedupe / complete / repair / consolidate     │
└──────────────────────┬───────────────────────┘
                       │
┌──────────────────────▼───────────────────────┐
│  Persistence Layer                            │
│  SQLite / Markdown / filesystem               │
└──────────────────────────────────────────────┘
```

## 2. Module Boundaries

### 2.1 Interaction Layer
Owns input and output only.

Responsibilities:
- receive user commands
- render CLI / Web UI / API responses
- pass requests into the core

Non-responsibilities:
- business rules
- persistence decisions
- schema transforms

### 2.2 Brain-Agent Loop
Owns the live memory workflow.

Responsibilities:
- retrieve relevant background before response
- route requests to the correct services
- extract new facts from the interaction
- write updates back into the memory core

### 2.3 Memory Core
Owns structured memory.

Responsibilities:
- maintain canonical entities
- track sources and relationships
- store timeline events and tasks
- expose searchable pages
- keep search index in sync

### 2.4 Dream Cycle
Owns offline cleanup and consolidation.

Responsibilities:
- scan recent writes
- detect duplicates and gaps
- repair broken references
- enrich incomplete entities
- prompt for context capture before compression

### 2.5 Persistence Layer
Owns storage implementation.

Responsibilities:
- SQLite as the authoritative structure store
- Markdown as the presentation layer
- filesystem as the import/archive layer

## 3. Module Interface Summary

### 3.1 Core Commands

#### `corebrain init`
Initializes the working directory and storage.

Inputs:
- optional workspace path / config

Outputs:
- initialized database
- page directory
- index directory

#### `corebrain doctor`
Checks system health and basic counts.

Outputs:
- entity count
- page count
- task count
- source count

#### `corebrain source add`
Registers a source record.

Inputs:
- id
- type
- title
- url
- platform
- author

Outputs:
- stored source record
- refreshed indexes if applicable

#### `corebrain entity upsert`
Creates or updates an entity.

Inputs:
- id
- name
- type
- domain
- summary
- tags

Outputs:
- canonical entity row
- regenerated page when needed

#### `corebrain entity get|get|list`
Reads entity records.

Outputs:
- a single entity or a filtered list

#### `corebrain link`
Creates a relationship between entities.

Inputs:
- source entity
- target entity
- link type / note

Outputs:
- relation row
- page refresh
- search index refresh

#### `corebrain event`
Creates a timeline event.

Inputs:
- entity reference
- timestamp
- description
- source reference

Outputs:
- timeline row
- updated entity page if applicable

#### `corebrain task create|list|complete`
Creates and manages tasks.

Inputs:
- id
- title
- type
- priority
- description
- entity reference

Outputs:
- task row
- updated page and index if linked

#### `corebrain page render|get`
Generates and reads Markdown pages.

Outputs:
- human-readable page content
- rendered entity/source/task view
- machine-readable payloads via `page get --json`

#### `corebrain search`
Searches across structured records and pages.

Outputs:
- ranked matches
- snippets / references
- machine-readable payloads via `search --json`

#### `corebrain status`
Shows current runtime configuration.

Outputs:
- workspace path
- sqlite path
- pages directory

#### `corebrain dream scan|dedupe|repair|remind|notify|status|run|proposals`
Runs and inspects the Dream Cycle maintenance flow.

Outputs:
- scan / dedupe / repair / remind reports
- notification push status
- proposal review visibility
- recent job summaries

#### `corebrain import markdown|json`
Imports note/chat/content directories into sources, tasks, entities, and links.

Outputs:
- dry-run previews
- imported source/page paths
- candidate promotion summaries
- machine-readable JSON summaries

#### `corebrain enrich import`
Runs batch enrichment-oriented markdown import.

Outputs:
- JSON-first import summary
- optional applied writes when `--apply` is used

#### `corebrain jobs list|status`
Inspects recent background jobs.

Outputs:
- filtered job rows
- Dream Cycle status summary
- retry / report visibility

#### `corebrain backup create`
Creates a database snapshot plus manifest.

Outputs:
- copied sqlite file
- manifest with counts and exported metadata

#### `corebrain web serve`
Starts the local web UI.

Outputs:
- HTTP service for browsing entities, sources, tasks, and search

## 4. Canonical Data Objects

CoreBrain-Lite keeps the following objects as first-class concepts:

- **domain**: logical pack or namespace
- **entity**: person, company, project, product, concept
- **entity_alias**: alternate names for an entity
- **entity_link**: relationship between entities
- **source**: original material or provenance record
- **page**: Markdown presentation artifact
- **timeline_event**: dated event attached to an entity
- **task**: actionable follow-up item
- **search_index**: retrieval index for pages and records
- **job**: background work item

## 5. Data Flow

### Live Flow
```text
Input → Retrieve → Respond/Act → Extract → Write → Reindex → Render
```

### Offline Flow
```text
Recent writes → Scan → Dedupe → Repair → Consolidate → Remind
```

## 6. Phase 1 Focus

Phase 1 is intentionally small and should remain stable:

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

The goal is not feature breadth, but a complete and reliable memory loop.

## 7. Design Constraints

- Keep the core generic
- Keep domain-specific logic in packs or imports
- Avoid mixing presentation and authoritative state
- Refresh page and search index after writes
- Prefer traceable writes over hidden mutations
