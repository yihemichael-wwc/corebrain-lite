# CoreBrain-Lite Phase 1

## 1. Goal

Phase 1 is the smallest stable end-to-end loop for CoreBrain-Lite.

The goal is not feature breadth. The goal is a complete and reliable memory loop.

## 2. In Scope

- generic entities
- relations / links
- sources
- timeline events
- tasks
- Markdown pages
- SQLite schema
- CLI skeleton
- search and reindex flow
- doctor / health checks

## 3. Delivered Concepts

### 3.1 Data model
- entity
- source
- relation/link
- event
- task
- page
- search index

### 3.2 UX surface
- CLI commands
- Markdown templates
- readable page output

## 4. Implementation Targets

Phase 1 should include working implementations for:

- repository layer
- service layer
- init command
- entity upsert/get/list
- source add
- link creation
- event creation
- task create/list/complete
- page render/get
- search
- doctor
- index refresh

## 5. Out of Scope

Phase 1 does not need:

- domain packs
- advanced graph traversal
- workflow automation beyond the core loop
- offline dream-cycle automation
- rich UI beyond the basic web surface

## 6. Acceptance Criteria

Phase 1 is complete when:

- a fresh workspace can be initialized
- a source can be added
- an entity can be created or updated
- a link can be created
- an event can be recorded
- a task can be created and completed
- a page can be rendered and read back
- search returns expected matches
- doctor reports sensible counts
- tests pass

## 7. Notes

- Markdown is the presentation layer.
- SQLite is the authoritative structure.
- Writes should refresh the page and search index when relevant.
- Keep the core generic and push domain-specific logic into packs or imports.
- Phase 3 should build on this baseline, not replace it.
