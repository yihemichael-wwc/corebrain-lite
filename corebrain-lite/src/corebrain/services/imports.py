from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
import json

from corebrain.config import load_config
from corebrain.db import connect
from corebrain.models import Entity, EntityLink, Source, Task, TimelineEvent
from corebrain.runtime import open_runtime
from corebrain.services.ingest import add_event, add_link, add_source, create_task, upsert_entity
from corebrain.services.entity_service import EntityService, TaskService
from corebrain.services.indexing import reindex_all
from corebrain.utils.slug import slugify
from corebrain.utils.time import now_iso


def _source_page_path(workspace: Path, title: str, source_id: str) -> str:
    return str(workspace / "brain" / "pages" / "sources" / f"{slugify(title or source_id)}.md")


@dataclass
class MarkdownImportReport:
    scanned_files: int = 0
    imported_sources: int = 0
    deduped_sources: int = 0
    skipped_sources: int = 0
    planned_sources: int = 0
    planned_tasks: int = 0
    planned_entities: int = 0
    planned_links: int = 0
    imported_tasks: int = 0
    imported_entities: int = 0
    imported_links: int = 0
    entity_promotion_min_confidence: float = 0.0
    entity_candidate_summary: list[dict] = field(default_factory=list)
    applied_entity_candidates: list[dict] = field(default_factory=list)
    imported_paths: list[str] = field(default_factory=list)
    deduped_paths: list[str] = field(default_factory=list)
    skipped_paths: list[str] = field(default_factory=list)
    planned_paths: list[str] = field(default_factory=list)
    planned_source_pages: list[dict] = field(default_factory=list)
    planned_link_paths: list[dict] = field(default_factory=list)
    imported_source_pages: list[dict] = field(default_factory=list)


def _read_title(text: str, fallback: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return fallback


def _parse_frontmatter(text: str) -> tuple[dict, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text

    meta: dict[str, object] = {}
    end_idx = None
    current_key: str | None = None
    for idx in range(1, len(lines)):
        stripped = lines[idx].rstrip()
        trimmed = stripped.strip()
        if trimmed == "---":
            end_idx = idx
            break
        if not trimmed or trimmed.startswith("#"):
            continue
        if trimmed.startswith("-") and current_key:
            meta.setdefault(current_key, [])
            if isinstance(meta[current_key], list):
                meta[current_key].append(trimmed.lstrip("-").strip())
            continue
        if ":" not in trimmed:
            continue
        key, value = trimmed.split(":", 1)
        key = key.strip().lower()
        value = value.strip().strip('"').strip("'")
        current_key = key
        if value:
            meta[key] = value
        else:
            meta[key] = []

    if end_idx is None:
        return {}, text
    body = "\n".join(lines[end_idx + 1 :]).lstrip("\n")
    return meta, body


def _stable_source_id(path: Path) -> str:
    digest = sha256(str(path).encode("utf-8")).hexdigest()[:12]
    return f"md-{digest}"


def _task_signals(text: str) -> tuple[int, list[dict]]:
    lowered = text.lower()
    score = 0
    matched: list[dict] = []
    signals = {
        "todo": 2,
        "next step": 2,
        "action item": 2,
        "follow up": 1,
        "follow-up": 1,
        "task:": 2,
        "deadline": 1,
        "due ": 1,
        "remind": 1,
        "need to": 1,
        "please send": 1,
        "prepare quote": 2,
        "quote": 1,
        "call": 1,
    }
    for token, weight in signals.items():
        if token in lowered:
            score += weight
            matched.append({"token": token, "weight": weight})
    return score, matched


def _task_score(text: str) -> int:
    score, _ = _task_signals(text)
    return score


def _message_task_candidates(messages: list[dict], *, min_score: int = 2) -> list[dict]:
    candidates: list[dict] = []
    for index, msg in enumerate(messages, start=1):
        text = (msg.get("text") or "").strip()
        if not text:
            continue
        score, matched_signals = _task_signals(text)
        if score < min_score:
            continue
        matched_tokens = [signal["token"] for signal in matched_signals]
        reason = ", ".join(matched_tokens) if matched_tokens else "score threshold met"
        candidates.append({
            "message_id": msg.get("message_id"),
            "sender": msg.get("sender"),
            "text": text,
            "timestamp": msg.get("timestamp"),
            "score": score,
            "reason": reason,
            "matched_signals": matched_signals,
            "candidate_id": f"msg-{index}",
        })
    return candidates


def _summarize(text: str, limit: int = 220) -> str:
    compact = " ".join(line.strip() for line in text.splitlines() if line.strip())
    return compact[:limit].rstrip()


def _source_summary(title: str, body: str, frontmatter: dict, rel_path: Path) -> str:
    details = [title]
    if frontmatter.get("platform"):
        details.append(f"platform={frontmatter['platform']}")
    if frontmatter.get("author"):
        details.append(f"author={frontmatter['author']}")
    if frontmatter.get("url"):
        details.append(f"url={frontmatter['url']}")
    details.append(f"path={rel_path}")
    first_line = _summarize(body, limit=180)
    return " | ".join(details) + (f"\n{first_line}" if first_line else "")


def _normalize_name_list(value) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        parts = [p.strip() for p in value.replace(";", ",").split(",")]
        return [p for p in parts if p]
    if isinstance(value, (list, tuple, set)):
        return [str(item).strip() for item in value if str(item).strip()]
    return [str(value).strip()] if str(value).strip() else []


def _guess_entity_type(name: str) -> str:
    lowered = name.lower()
    org_tokens = ["inc", "ltd", "llc", "gmbh", "s.a.", "sa ", "s.l.", "co.", "company", "group", "foods", "seafood", "import", "trade", "corp"]
    if any(tok in lowered for tok in org_tokens):
        return "organization"
    return "person"


def _json_value(payload: dict, *keys, default=None):
    for key in keys:
        value = payload.get(key)
        if value not in (None, "", []):
            return value
    return default


def _normalize_candidate_entities(value) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        parts = [part.strip() for part in value.replace(";", ",").split(",")]
        return [part for part in parts if part]
    if isinstance(value, list):
        collected: list[str] = []
        for item in value:
            if isinstance(item, dict):
                collected.extend(_normalize_candidate_entities(item))
            else:
                text = str(item).strip()
                if text:
                    collected.append(text)
        return collected
    if isinstance(value, dict):
        collected: list[str] = []
        for key, raw in value.items():
            if isinstance(raw, dict):
                collected.extend(_normalize_candidate_entities(raw))
                continue
            text = str(raw).strip() if raw not in (None, "") else str(key).strip()
            if text:
                collected.append(text)
        return collected
    text = str(value).strip()
    return [text] if text else []


def _normalize_entity_candidates(value, *, source: str, base_confidence: float = 0.6) -> list[dict]:
    candidates: list[dict] = []
    if not value:
        return candidates
    if isinstance(value, dict):
        items = list(value.items())
        for key, raw in items:
            name = str(raw).strip() if raw not in (None, "") else str(key).strip()
            if not name:
                continue
            candidates.append({"name": name, "source": source, "confidence": base_confidence, "hint": str(key).strip() or None})
        return candidates
    for raw in _normalize_candidate_entities(value):
        if not raw:
            continue
        candidates.append({"name": raw, "source": source, "confidence": base_confidence, "hint": None})
    return candidates


def _candidate_entity_type(name: str, hint: str | None = None) -> str:
    if hint in {"person", "organization", "project", "document", "concept"}:
        return hint
    lowered = name.lower()
    if any(token in lowered for token in ["inc", "ltd", "llc", "gmbh", "corp", "company", "group", "foods", "seafood", "import", "trade"]):
        return "organization"
    return "person"



@dataclass
class JsonImportReport(MarkdownImportReport):
    planned_conversations: int = 0
    imported_conversations: int = 0
    planned_note_tasks: int = 0
    message_task_min_score: int = 0
    task_import_min_score: int = 0
    entity_promotion_min_confidence: float = 0.0
    planned_message_excerpts: list[dict] = field(default_factory=list)
    message_task_candidates: list[dict] = field(default_factory=list)
    entity_candidate_summary: list[dict] = field(default_factory=list)
    applied_message_task_candidates: list[dict] = field(default_factory=list)


def _conversation_title(payload: dict, fallback: str) -> str:
    return _json_value(payload, "title", "subject", "name", default=fallback) or fallback


def _conversation_messages(payload: dict) -> list[dict]:
    messages = payload.get("messages") or []
    if not isinstance(messages, list):
        return []
    normalized: list[dict] = []
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        sender_value = _json_value(msg, "sender_name", "author", default=None)
        sender_raw = msg.get("sender")
        if sender_value is None:
            if isinstance(sender_raw, dict):
                sender_value = _json_value(sender_raw, "name", "display_name", "username", "label", default=None)
            elif isinstance(sender_raw, str):
                sender_value = sender_raw
        normalized.append({
            "message_id": _json_value(msg, "id", "message_id", default=None),
            "sender": sender_value,
            "text": _json_value(msg, "text", "body", "content", default="") or "",
            "timestamp": _json_value(msg, "timestamp", "time", default=None),
            "links": _normalize_candidate_entities(msg.get("links") or msg.get("urls") or []),
        })
    return normalized


def _conversation_body(payload: dict) -> str:
    body = _json_value(payload, "body", "text", "content", default="") or ""
    messages = _conversation_messages(payload)
    if not body and messages:
        parts = []
        for msg in messages:
            text = msg.get("text") or ""
            sender = msg.get("sender") or ""
            if text:
                parts.append(f"{sender}: {text}".strip(": "))
        body = "\n".join(parts)
    return body


def _conversation_entities(payload: dict) -> list[dict]:
    base = _normalize_entity_candidates(_json_value(payload, "related_entities", "entities", "mentions", default=[]), source="payload")
    participants = _normalize_entity_candidates(payload.get("participants") or payload.get("contacts") or [], source="participants")
    sender_raw = payload.get("sender")
    sender_name = _json_value(payload, "sender_name", default=None)
    sender_label = _json_value(payload, "sender_label", default=None)
    if isinstance(sender_raw, dict):
        sender_name = sender_name or _json_value(sender_raw, "name", "display_name", "username", default=None)
        sender_label = sender_label or _json_value(sender_raw, "label", default=None)
    elif isinstance(sender_raw, str):
        sender_name = sender_name or sender_raw
    chat_raw = payload.get("chat")
    chat_name = _json_value(payload, "chat_name", "chat_title", default=None)
    if isinstance(chat_raw, dict):
        chat_name = chat_name or _json_value(chat_raw, "title", "name", default=None)
    extras = []
    for item, source in [(sender_name or "", "sender_name"), (sender_label or "", "sender_label"), (chat_name or "", "chat")]:
        if isinstance(item, str) and item.strip():
            extras.append({"name": item.strip(), "source": source, "confidence": 0.6, "hint": None})
    combined: list[dict] = []
    seen: set[str] = set()
    for item in [*base, *participants, *extras]:
        name = item.get("name") if isinstance(item, dict) else str(item).strip()
        if not name or name in seen:
            continue
        seen.add(name)
        if isinstance(item, dict):
            combined.append(item)
        else:
            combined.append({"name": name, "source": "payload", "confidence": 0.6, "hint": None})
    return combined


def _conversation_source_type(payload: dict) -> str:
    kind = str(_json_value(payload, "type", "kind", "source_type", default="conversation") or "conversation").lower()
    if kind in {"conversation", "chat", "note", "message", "thread"}:
        return kind if kind != "message" else "chat"
    return "conversation"


def _conversation_meta(payload: dict) -> dict:
    participants = _normalize_candidate_entities(payload.get("participants") or payload.get("contacts") or [])
    sender_raw = payload.get("sender")
    sender_id = _json_value(payload, "sender_id", default=None)
    sender_name = _json_value(payload, "sender_name", default=None)
    sender_label = _json_value(payload, "sender_label", default=None)
    if isinstance(sender_raw, dict):
        sender_id = sender_id or _json_value(sender_raw, "id", "user_id", default=None)
        sender_name = sender_name or _json_value(sender_raw, "name", "display_name", "username", default=None)
        sender_label = sender_label or _json_value(sender_raw, "label", default=None)
    elif isinstance(sender_raw, str):
        sender_name = sender_name or sender_raw
    chat_raw = payload.get("chat")
    chat_id = _json_value(payload, "chat_id", default=None)
    chat_name = _json_value(payload, "chat_name", "chat_title", default=None)
    if isinstance(chat_raw, dict):
        chat_id = chat_id or _json_value(chat_raw, "id", "chat_id", default=None)
        chat_name = chat_name or _json_value(chat_raw, "title", "name", default=None)
    message_id = _json_value(payload, "message_id", default=None)
    links = _normalize_candidate_entities(payload.get("links") or payload.get("urls") or payload.get("attachments") or [])
    return {
        "chat_id": chat_id,
        "chat_name": chat_name,
        "message_id": message_id,
        "sender_id": sender_id,
        "sender_name": sender_name,
        "sender_label": sender_label,
        "participants": participants,
        "links": links,
    }


def _import_json_payload(file_path: Path, payload: dict, *, dry_run: bool, platform: str = "import", author: str = "CoreBrain Import") -> dict:
    cfg = load_config()
    title = _conversation_title(payload, file_path.stem.replace("_", " ").replace("-", " ").title() or file_path.stem)
    body = _conversation_body(payload)
    meta = _conversation_meta(payload)
    messages = _conversation_messages(payload)
    related_entities = _conversation_entities(payload)
    source_type = _conversation_source_type(payload)
    task_score = _task_score(body)
    source_id = payload.get("id") or payload.get("source_id") or f"json-{sha256(str(file_path).encode('utf-8')).hexdigest()[:12]}"
    page_path = _source_page_path(cfg.workspace, title, source_id)
    message_task_candidates = _message_task_candidates(messages, min_score=cfg.message_task_min_score)
    entity_candidate_summary = []
    for candidate in related_entities:
        confidence = float(candidate.get("confidence") or cfg.entity_promotion_min_confidence)
        entity_candidate_summary.append({
            "name": candidate.get("name"),
            "source": candidate.get("source"),
            "confidence": confidence,
            "hint": candidate.get("hint"),
            "promoted": confidence >= cfg.entity_promotion_min_confidence,
        })
    preview = {
        "source_id": source_id,
        "title": title,
        "page_path": page_path,
        "related_entities": related_entities,
        "entity_candidate_summary": entity_candidate_summary,
        "entity_promotion_min_confidence": cfg.entity_promotion_min_confidence,
        "task_score": task_score,
        "source_type": source_type,
        "conversation": meta,
        "excerpt": _summarize(body, limit=220),
        "links": meta.get("links") or [],
        "messages": messages,
        "planned_mentions": len(related_entities),
        "message_task_candidates": message_task_candidates,
        "planned_message_excerpts": [
            {
                "message_id": msg.get("message_id"),
                "sender": msg.get("sender"),
                "excerpt": _summarize(msg.get("text") or "", limit=120),
            }
            for msg in messages[:10]
            if msg.get("text")
        ],
    }
    if dry_run:
        return preview

    metadata_json = {
        "import_root": str(file_path.parent),
        "imported_via": "corebrain import json",
        "raw_payload": payload,
        "conversation": meta,
        "body_preview": _summarize(body, limit=320),
        "related_entities": related_entities,
        "followup_task_id": f"task-{source_id}" if task_score >= cfg.task_import_min_score else None,
    }
    author_value = _json_value(payload, "author", default=None)
    if author_value is None:
        sender_raw = payload.get("sender")
        if isinstance(sender_raw, str):
            author_value = sender_raw
        elif isinstance(sender_raw, dict):
            author_value = _json_value(sender_raw, "name", "display_name", "username", "label", default=None)
    source = Source(
        id=source_id,
        source_type=source_type,
        title=title,
        url=_json_value(payload, "url", "link"),
        platform=_json_value(payload, "platform", default=platform),
        author=author_value or author,
        external_ref=_json_value(payload, "external_ref", "conversation_id", "message_id", default=str(file_path.name)),
        captured_at=_json_value(payload, "captured_at", "timestamp", default=now_iso()),
        imported_at=now_iso(),
        content_hash=sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest(),
        raw_path=str(file_path),
        normalized_path=str(file_path.name),
        metadata_json=metadata_json,
    )
    add_source(source)

    if related_entities:
        source_anchor_id = f"ent-source-{source_id}"
        upsert_entity(
            Entity(
                id=source_anchor_id,
                canonical_name=title,
                entity_type="source",
                domain=platform or "import",
                summary=_summarize(body, limit=180) or title,
                metadata_json={"source_id": source_id, "imported_via": "corebrain import json"},
            )
        )
        for candidate in related_entities:
            name = candidate.get("name")
            if not name:
                continue
            confidence = float(candidate.get("confidence") or cfg.entity_promotion_min_confidence)
            if confidence < cfg.entity_promotion_min_confidence:
                continue
            entity_id = f"ent-{slugify(name)}"
            upsert_entity(
                Entity(
                    id=entity_id,
                    canonical_name=name,
                    entity_type=_candidate_entity_type(name, _json_value(payload, "entity_type", default=None)),
                    domain=platform or "import",
                    summary=f"Mentioned in {title}",
                    metadata_json={
                        "source_id": source_id,
                        "imported_via": "corebrain import json",
                        "candidate_source": candidate.get("source"),
                        "candidate_confidence": confidence,
                        "candidate_hint": candidate.get("hint"),
                    },
                )
            )
            add_event(
                TimelineEvent(
                    id=f"event-{source_id}-{slugify(name)}",
                    entity_id=entity_id,
                    event_type="source_mention",
                    event_time=now_iso(),
                    title=f"Mentioned in {title}",
                    description=_summarize(body, limit=240),
                    source_id=source_id,
                    related_entity_id=source_anchor_id,
                    confidence=confidence,
                    metadata_json={
                        "imported_via": "corebrain import json",
                        "candidate_source": candidate.get("source"),
                        "candidate_confidence": confidence,
                        "candidate_hint": candidate.get("hint"),
                    },
                )
            )
            add_link(
                EntityLink(
                    id=f"link-{source_id}-{slugify(name)}",
                    from_entity_id=source_anchor_id,
                    relation_type="mentions",
                    to_entity_id=entity_id,
                    directionality="one-way",
                    weight=cfg.import_mentions_weight,
                    confidence=confidence,
                    source_id=source_id,
                )
            )

    if task_score >= cfg.task_import_min_score:
        create_task(
            Task(
                id=f"task-{source_id}",
                title=title,
                description=_summarize(body),
                domain=platform or "import",
                source_id=source_id,
                metadata_json={"imported_via": "corebrain import json", "raw_payload": payload},
            )
        )
    for candidate in message_task_candidates:
        create_task(
            Task(
                id=f"task-{source_id}-{candidate['candidate_id']}",
                title=f"{title} — message {candidate['candidate_id']}",
                description=_summarize(candidate["text"], limit=280),
                domain=platform or "import",
                source_id=source_id,
                metadata_json={
                    "imported_via": "corebrain import json",
                    "raw_payload": payload,
                    "message_id": candidate.get("message_id"),
                    "sender": candidate.get("sender"),
                    "timestamp": candidate.get("timestamp"),
                    "score": candidate.get("score"),
                    "reason": candidate.get("reason"),
                    "matched_signals": candidate.get("matched_signals"),
                    "candidate_type": "message_task",
                },
            )
        )
    return preview


def import_json_directory(root: Path, *, dry_run: bool = False, platform: str = "import", author: str = "CoreBrain Import") -> JsonImportReport:
    with open_runtime() as (cfg, _conn):
        report = JsonImportReport()
        root = root.expanduser().resolve()
        if not root.exists():
            return report

        json_files = sorted([p for p in root.rglob("*.json") if p.is_file()])
        for file_path in json_files:
            report.scanned_files += 1
            try:
                payload = json.loads(file_path.read_text(encoding="utf-8"))
            except Exception:
                report.skipped_sources += 1
                report.skipped_paths.append(str(file_path))
                continue
            if not isinstance(payload, dict):
                report.skipped_sources += 1
                report.skipped_paths.append(str(file_path))
                continue
            preview = _import_json_payload(file_path, payload, dry_run=True, platform=platform, author=author)
            report.planned_sources += 1
            report.planned_conversations += 1
            report.planned_paths.append(str(file_path))
            report.planned_source_pages.append({"source": str(file_path), "source_id": preview["source_id"], "title": preview["title"], "page_path": preview["page_path"]})
            report.planned_entities += len(preview["related_entities"])
            report.planned_links += len(preview["related_entities"])
            report.planned_note_tasks += 1 if preview.get("messages") else 0
            report.planned_tasks += 1 if preview["task_score"] >= cfg.task_import_min_score else 0
            report.planned_tasks += len(preview.get("message_task_candidates") or [])
            report.message_task_min_score = cfg.message_task_min_score
            report.task_import_min_score = cfg.task_import_min_score
            report.planned_message_excerpts.extend(preview.get("planned_message_excerpts") or [])
            report.message_task_candidates.extend(preview.get("message_task_candidates") or [])
            report.planned_entities = report.planned_entities
            if not hasattr(report, "entity_candidate_summary"):
                report.entity_candidate_summary = []
            report.entity_candidate_summary.extend(preview.get("entity_candidate_summary") or [])
            report.entity_promotion_min_confidence = cfg.entity_promotion_min_confidence
            if dry_run:
                continue
            _import_json_payload(file_path, payload, dry_run=False, platform=platform, author=author)
            report.imported_sources += 1
            report.imported_conversations += 1
            report.imported_paths.append(str(file_path))
            report.imported_source_pages.append({"source": str(file_path), "source_id": preview["source_id"], "title": preview["title"], "page_path": preview["page_path"]})
        reindex_all()
        report.search_refreshed = True
        return report


def import_markdown_directory(root: Path, *, platform: str = "import", author: str = "CoreBrain Import", dry_run: bool = False) -> MarkdownImportReport:
    with open_runtime() as (cfg, _conn):
        report = MarkdownImportReport()
        root = root.expanduser().resolve()
        if not root.exists():
            return report

        conn = None
        source_repo = None
        if not dry_run:
            conn = connect(cfg.sqlite_path)
            from corebrain.repositories import SourceRepository
            source_repo = SourceRepository(conn)

        try:
            files = sorted([p for p in root.rglob("*.md") if p.is_file()])
            for file_path in files:
                report.scanned_files += 1
                text = file_path.read_text(encoding="utf-8")
                frontmatter, body = _parse_frontmatter(text)
                content_hash = sha256(text.encode("utf-8")).hexdigest()
                existing = source_repo.find_by_hash(content_hash) if source_repo else None
                if existing:
                    report.deduped_sources += 1
                    report.deduped_paths.append(str(file_path))
                    continue

                rel_path = file_path.relative_to(root)
                source_id = _stable_source_id(rel_path)
                title = frontmatter.get("title") or _read_title(body, file_path.stem.replace("_", " ").replace("-", " ").title() or file_path.stem)
                related_entities = _normalize_entity_candidates(frontmatter.get("related_entities"), source="frontmatter") + _normalize_entity_candidates(frontmatter.get("entities"), source="frontmatter")
                entity_candidate_summary = []
                for candidate in related_entities:
                    confidence = float(candidate.get("confidence") or cfg.entity_promotion_min_confidence)
                    entity_candidate_summary.append({
                        "name": candidate.get("name"),
                        "source": candidate.get("source"),
                        "confidence": confidence,
                        "hint": candidate.get("hint"),
                        "promoted": confidence >= cfg.entity_promotion_min_confidence,
                    })
                task_score = _task_score(body)
                report.entity_promotion_min_confidence = cfg.entity_promotion_min_confidence
                report.entity_candidate_summary.extend(entity_candidate_summary)
                if dry_run:
                    report.planned_sources += 1
                    report.planned_paths.append(str(file_path))
                    report.planned_source_pages.append({
                        "source": str(file_path),
                        "source_id": source_id,
                        "title": title,
                        "page_path": _source_page_path(cfg.workspace, title, source_id),
                    })
                    report.planned_entities += len(related_entities)
                    report.planned_links += len(related_entities)
                    for candidate in related_entities:
                        name = candidate.get("name")
                        if not name:
                            continue
                        report.planned_link_paths.append({
                            "source": str(file_path),
                            "from": f"ent-source-{source_id}",
                            "to": f"ent-{slugify(name)}",
                            "relation": "mentions",
                            "confidence": candidate.get("confidence"),
                            "candidate_source": candidate.get("source"),
                        })
                    if task_score >= cfg.task_import_min_score:
                        report.planned_tasks += 1
                    continue

                source = Source(
                    id=source_id,
                    source_type=frontmatter.get("source_type") or "document",
                    title=title,
                    url=frontmatter.get("url"),
                    platform=frontmatter.get("platform") or platform,
                    author=frontmatter.get("author") or author,
                    external_ref=frontmatter.get("external_ref") or str(rel_path),
                    captured_at=frontmatter.get("captured_at") or now_iso(),
                    imported_at=now_iso(),
                    content_hash=content_hash,
                    raw_path=str(file_path),
                    normalized_path=str(rel_path),
                    metadata_json={
                        "frontmatter": frontmatter,
                        "source_path": str(file_path),
                        "import_root": str(root),
                        "imported_via": "corebrain import markdown",
                        "related_entities": related_entities,
                        "entity_candidate_summary": entity_candidate_summary,
                        "entity_promotion_min_confidence": cfg.entity_promotion_min_confidence,
                        "followup_task_id": f"task-{source_id}" if task_score >= cfg.task_import_min_score else None,
                        "body_preview": _summarize(body, limit=320),
                        "body_headings": [line.strip()[2:].strip() for line in body.splitlines() if line.strip().startswith("## ")][:6],
                    },
                )
                add_source(source, conn=conn, cfg=cfg)
                report.imported_sources += 1
                report.imported_paths.append(str(file_path))
                report.imported_source_pages.append({
                    "source": str(file_path),
                    "source_id": source_id,
                    "title": title,
                    "page_path": _source_page_path(cfg.workspace, title, source_id),
                })

                if related_entities:
                    entity_service = EntityService(conn, cfg.workspace / "brain" / "pages")
                    source_anchor_id = f"ent-source-{source_id}"
                    entity_service.upsert_entity(
                        Entity(
                            id=source_anchor_id,
                            canonical_name=title,
                            entity_type="source",
                            domain=frontmatter.get("platform") or platform or "import",
                            summary=_source_summary(title, body, frontmatter, rel_path),
                            metadata_json={
                                "source_id": source_id,
                                "source_path": str(file_path),
                                "import_root": str(root),
                                "imported_via": "corebrain import markdown",
                            },
                        )
                    )
                    for candidate in related_entities:
                        name = candidate.get("name")
                        if not name:
                            continue
                        confidence = float(candidate.get("confidence") or cfg.entity_promotion_min_confidence)
                        candidate_snapshot = {
                            "source": str(file_path),
                            "name": name,
                            "confidence": confidence,
                            "hint": candidate.get("hint"),
                            "source_label": candidate.get("source"),
                            "promoted": confidence >= cfg.entity_promotion_min_confidence,
                        }
                        report.applied_entity_candidates.append(candidate_snapshot)
                        if confidence < cfg.entity_promotion_min_confidence:
                            continue
                        entity_id = f"ent-{slugify(name)}"
                        entity = Entity(
                            id=entity_id,
                            canonical_name=name,
                            entity_type=_guess_entity_type(name),
                            domain=frontmatter.get("platform") or platform or "import",
                            summary=f"Mentioned in {title}",
                            metadata_json={
                                "source_id": source_id,
                                "source_path": str(file_path),
                                "import_root": str(root),
                                "imported_via": "corebrain import markdown",
                                "candidate_source": candidate.get("source"),
                                "candidate_confidence": confidence,
                                "candidate_hint": candidate.get("hint"),
                            },
                        )
                        entity_service.upsert_entity(entity)
                        entity_service.add_event(
                            TimelineEvent(
                                id=f"event-{source_id}-{slugify(name)}",
                                entity_id=entity_id,
                                event_type="source_mention",
                                event_time=now_iso(),
                                title=f"Mentioned in {title}",
                                description=_source_summary(title, body, frontmatter, rel_path),
                                source_id=source_id,
                                related_entity_id=source_anchor_id,
                                confidence=confidence,
                                metadata_json={
                                    "source_path": str(file_path),
                                    "import_root": str(root),
                                    "imported_via": "corebrain import markdown",
                                    "candidate_source": candidate.get("source"),
                                    "candidate_confidence": confidence,
                                    "candidate_hint": candidate.get("hint"),
                                },
                            )
                        )
                        entity_service.link(
                            EntityLink(
                                id=f"link-{source_id}-{slugify(name)}",
                                from_entity_id=source_anchor_id,
                                relation_type="mentions",
                                to_entity_id=entity_id,
                                directionality="one-way",
                                weight=cfg.import_mentions_weight,
                                confidence=confidence,
                                source_id=source_id,
                            )
                        )
                        report.imported_entities += 1
                        report.imported_links += 1

                if task_score >= cfg.task_import_min_score:
                    task_service = TaskService(conn, cfg.workspace / "brain" / "pages")
                    task = Task(
                        id=f"task-{source_id}",
                        title=title,
                        description=_summarize(body),
                        domain=platform or "import",
                        source_id=source_id,
                        metadata_json={
                            "source_path": str(file_path),
                            "import_root": str(root),
                            "imported_via": "corebrain import markdown",
                        },
                    )
                    task_service.create_task(task)
                    report.imported_tasks += 1
            reindex_all()
            report.search_refreshed = True
            return report
        finally:
            if conn:
                conn.close()
