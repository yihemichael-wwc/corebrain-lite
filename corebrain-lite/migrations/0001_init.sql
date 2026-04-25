CREATE TABLE IF NOT EXISTS domains (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL UNIQUE,
  description TEXT,
  status TEXT NOT NULL DEFAULT 'active',
  config_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS entities (
  id TEXT PRIMARY KEY,
  canonical_name TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  domain TEXT NOT NULL DEFAULT 'core',
  subtype TEXT,
  status TEXT NOT NULL DEFAULT 'active',
  summary TEXT,
  description TEXT,
  confidence REAL DEFAULT 0.7,
  metadata_json TEXT NOT NULL DEFAULT '{}',
  primary_page_path TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  last_seen_at TEXT,
  last_verified_at TEXT,
  archived_at TEXT
);

CREATE TABLE IF NOT EXISTS entity_aliases (
  id TEXT PRIMARY KEY,
  entity_id TEXT NOT NULL,
  alias TEXT NOT NULL,
  alias_type TEXT NOT NULL DEFAULT 'alias',
  source_id TEXT,
  confidence REAL DEFAULT 0.7,
  created_at TEXT NOT NULL,
  FOREIGN KEY (entity_id) REFERENCES entities(id)
);

CREATE TABLE IF NOT EXISTS sources (
  id TEXT PRIMARY KEY,
  source_type TEXT NOT NULL,
  title TEXT,
  url TEXT,
  platform TEXT,
  author TEXT,
  external_ref TEXT,
  captured_at TEXT,
  imported_at TEXT NOT NULL,
  content_hash TEXT,
  raw_path TEXT,
  normalized_path TEXT,
  metadata_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS entity_links (
  id TEXT PRIMARY KEY,
  from_entity_id TEXT NOT NULL,
  relation_type TEXT NOT NULL,
  to_entity_id TEXT NOT NULL,
  directionality TEXT NOT NULL DEFAULT 'directed',
  weight REAL DEFAULT 1.0,
  confidence REAL DEFAULT 0.7,
  source_id TEXT,
  valid_from TEXT,
  valid_to TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  FOREIGN KEY (from_entity_id) REFERENCES entities(id),
  FOREIGN KEY (to_entity_id) REFERENCES entities(id),
  FOREIGN KEY (source_id) REFERENCES sources(id)
);

CREATE TABLE IF NOT EXISTS pages (
  id TEXT PRIMARY KEY,
  page_type TEXT NOT NULL,
  title TEXT NOT NULL,
  slug TEXT NOT NULL,
  path TEXT NOT NULL,
  entity_id TEXT,
  domain TEXT NOT NULL DEFAULT 'core',
  template_name TEXT,
  status TEXT NOT NULL DEFAULT 'active',
  summary TEXT,
  hash TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  indexed_at TEXT,
  FOREIGN KEY (entity_id) REFERENCES entities(id)
);

CREATE TABLE IF NOT EXISTS timeline_events (
  id TEXT PRIMARY KEY,
  entity_id TEXT NOT NULL,
  event_type TEXT NOT NULL,
  event_time TEXT NOT NULL,
  title TEXT,
  description TEXT,
  source_id TEXT,
  page_id TEXT,
  related_entity_id TEXT,
  task_id TEXT,
  importance INTEGER DEFAULT 3,
  confidence REAL DEFAULT 0.7,
  metadata_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL,
  FOREIGN KEY (entity_id) REFERENCES entities(id),
  FOREIGN KEY (source_id) REFERENCES sources(id),
  FOREIGN KEY (page_id) REFERENCES pages(id),
  FOREIGN KEY (related_entity_id) REFERENCES entities(id)
);

CREATE TABLE IF NOT EXISTS tasks (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  description TEXT,
  task_type TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  priority INTEGER NOT NULL DEFAULT 3,
  domain TEXT NOT NULL DEFAULT 'core',
  owner_entity_id TEXT,
  related_entity_id TEXT,
  source_id TEXT,
  conversation_id TEXT,
  due_at TEXT,
  scheduled_at TEXT,
  completed_at TEXT,
  result_summary TEXT,
  metadata_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  FOREIGN KEY (owner_entity_id) REFERENCES entities(id),
  FOREIGN KEY (related_entity_id) REFERENCES entities(id),
  FOREIGN KEY (source_id) REFERENCES sources(id)
);

CREATE VIRTUAL TABLE IF NOT EXISTS search_index USING fts5(
  target_type,
  target_id,
  title,
  summary,
  body,
  tags,
  tokenize = 'unicode61'
);

CREATE INDEX IF NOT EXISTS idx_entities_type ON entities(entity_type);
CREATE INDEX IF NOT EXISTS idx_entities_domain ON entities(domain);
CREATE INDEX IF NOT EXISTS idx_entities_status ON entities(status);
CREATE INDEX IF NOT EXISTS idx_aliases_entity_id ON entity_aliases(entity_id);
CREATE INDEX IF NOT EXISTS idx_aliases_alias ON entity_aliases(alias);
CREATE INDEX IF NOT EXISTS idx_links_from ON entity_links(from_entity_id);
CREATE INDEX IF NOT EXISTS idx_links_to ON entity_links(to_entity_id);
CREATE INDEX IF NOT EXISTS idx_pages_entity_id ON pages(entity_id);
CREATE INDEX IF NOT EXISTS idx_pages_type ON pages(page_type);
CREATE INDEX IF NOT EXISTS idx_sources_type ON sources(source_type);
CREATE INDEX IF NOT EXISTS idx_timeline_entity_id ON timeline_events(entity_id);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_due_at ON tasks(due_at);
