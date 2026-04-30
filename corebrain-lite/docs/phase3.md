# CoreBrain-Lite Phase 3

## 1. Goal

Phase 3 is the next expansion step after the Phase 1 memory loop and the Dream Cycle have stabilized.

The goal is to move from a reliable memory core to a more adaptive memory system: better ingestion, better consolidation, richer retrieval, and cleaner operational hooks.

## 2. Focus

Phase 3 should focus on:

- stronger Brain-Agent write-back flow
- structured extraction from chat / notes / imports
- better dedupe and repair heuristics
- richer background jobs and scheduling hooks
- pack/import boundaries for domain-specific knowledge
- safer web/runtime behavior under real usage ✅

## 3. Likely Additions

### 3.1 Ingestion and extraction
- source parsers
- conversation/note import pipelines
- extraction batches with confidence metadata
- source-to-entity promotion rules
- content-hash dedupe before ingestion
- frontmatter-aware import metadata
- light task-candidate extraction from imported notes with scoring
- configurable minimum score for task promotion
- message-level task candidates with independent task pages
- source-backed message/task page backreferences (`chat_id` / `message_id`)
- explicit candidate reasons and matched signals for reviewability
- dry-run import preview mode
- JSON output for import preview
- configurable mention-link weight / confidence
- preview of planned mention links
- batch enrichment command entrypoint
- source page and search refresh after import
- stronger source summary pages for imported notes
- explicit entity candidates from related_entities / entities fields
- lightweight source -> entity mention links
- dry-run candidate previews split into promoted vs filtered entity candidates
- configurable entity promotion threshold (`entity_import.min_confidence`)

### 3.2 Memory consolidation
- deeper dedupe passes
- entity merge suggestions
- broken reference repair
- page refresh reconciliation
- stale task cleanup
- multi-group dedupe proposals with per-group approve/reject tracking
- merge diff audit: report relink counts for links, timeline events, tasks, and pages

### 3.3 Retrieval and surfacing
- better search ranking ✅
- query expansion ✅
- grouped results ✅
- timeline and related-entity views ✅
- lighter summaries for fast retrieval ✅

Current shipped retrieval behavior:
- search results expose `result_group`
- search CLI shows grouped sections plus numeric relevance scores
- search result type ordering is configurable through `search.result_type_order`
- `search --json` returns machine-readable result metadata
- `page get --json` returns machine-readable page content and rendered text
- CLI docs now call out the JSON switches for agent-friendly consumption
- query expansion supports phrase + token-prefix matching
- rendered result cards surface Relationships / Timeline / Related Entities snippets when present
- governance pages now surface Candidate Groups / Decision / Merge Diff / Recommended Actions snippets in search previews

Current slice shipped in this repo:
- search now expands multi-term queries into phrase + token-prefix matching
- search results now expose a lightweight `result_group` (`knowledge` / `evidence` / `action`)
- default ordering now prefers entities first, then sources, then tasks, to keep recall useful in operator flows

### 3.4 Runtime and operations
- job execution visibility ✅
- `corebrain jobs list|status` exposes recent job runs and Dream Cycle status
- safer retry semantics ✅
- Dream notify now retries transient Telegram push failures with bounded backoff and records retry_count/error_message in jobs
- export/backup hooks ✅
- config isolation across environments ✅
- web runtime hardening ✅

## 4. Out of Scope for Phase 3

Phase 3 should still avoid:

- domain-specific business logic in the core
- heavy graph database dependencies
- large UI surface expansion
- accidental coupling between imports and canonical schema

## 4.5 Current Implementation Notes

- entrypoint runtime helpers have been introduced so command layers can share config/workspace/db setup
- page / task / entity / search / job / dream / import commands are moving toward the shared runtime path
- `open_runtime()` now centralizes config loading, workspace preparation, and database connection lifecycle
- the latest cleanup keeps behavior stable while reducing repeated command boilerplate

## 5. Suggested Acceptance Criteria

Phase 3 is ready when:

- the existing Phase 1 loop still passes tests
- the Dream Cycle remains stable under repeated runs
- imported sources can be promoted into entities with traceable provenance
- dedupe and repair can run without corrupting canonical state
- retrieval quality improves without breaking the CLI contract

## 6. Working Rule

Keep Phase 3 incremental.

No rewrite-first moves. Add capability in small slices, keep the stable core intact, and prove each step with tests or real command runs.
