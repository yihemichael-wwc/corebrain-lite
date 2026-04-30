from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
import json
import re
from collections import defaultdict

from corebrain.repositories import EntityRepository, PageRepository, SearchRepository, TaskRepository, TimelineRepository
from corebrain.runtime import open_runtime
from corebrain.services import ensure_workspace_tree
from corebrain.models import Entity, Task, TimelineEvent
from corebrain.utils.markdown import build_summary_preview
from corebrain.utils.slug import slugify
from corebrain.utils.time import now_iso


@dataclass
class DreamDedupeReport:
    job_id: str
    groups: list[list[str]]
    report_path: str
    proposal_task_id: str | None = None


class DreamDedupeService:
    _STOPWORDS = {"the", "and", "of", "co", "corp", "inc", "ltd", "limited", "llc", "sl", "sau", "sa", "s.a.", "s.a.u.", "group"}

    @classmethod
    def _choose_canonical(cls, group: list[str], name_map: dict[str, dict[str, Any]]) -> str | None:
        ranked = []
        for entity_id in group:
            entity = name_map.get(entity_id, {})
            name = entity.get("canonical_name") or entity_id
            confidence = float(entity.get("confidence") or 0.0)
            ranked.append((entity_id, confidence, len(name)))
        if not ranked:
            return None
        ranked.sort(key=lambda item: (-item[1], -item[2], item[0]))
        return ranked[0][0]

    @classmethod
    def _build_group_info(cls, idx: int, group: list[str], name_map: dict[str, dict[str, Any]]) -> dict[str, Any]:
        labels = [f"{entity_id}: {name_map.get(entity_id, {}).get('canonical_name', entity_id)}" for entity_id in group]
        names = [name_map.get(entity_id, {}).get("canonical_name") or entity_id for entity_id in group]
        similarity_scores: list[float] = []
        exact_name = False
        normalized_match = False
        shared_tokens: set[str] = set()
        token_sets: list[set[str]] = []
        for name in names:
            tokens = set(cls._tokenize(name))
            if tokens:
                token_sets.append(tokens)
        if token_sets:
            shared_tokens = set.intersection(*token_sets) if len(token_sets) > 1 else token_sets[0]
        for i, left in enumerate(names):
            for right in names[i + 1 :]:
                similarity_scores.append(cls._name_similarity(left, right))
                if left.strip().lower() == right.strip().lower():
                    exact_name = True
                if cls._normalize_name(left) == cls._normalize_name(right):
                    normalized_match = True
        why: list[str] = []
        if exact_name:
            why.append("exact_name_match")
        if normalized_match and not exact_name:
            why.append("normalized_name_match")
        if shared_tokens:
            why.append("shared_tokens=" + ",".join(sorted(shared_tokens)))
        max_similarity = max(similarity_scores) if similarity_scores else 1.0
        if max_similarity >= 0.9:
            why.append("high_name_similarity")
        elif max_similarity >= 0.75:
            why.append("moderate_name_similarity")
        confidence = round(min(0.99, max(0.6, max_similarity if similarity_scores else 0.95)), 2)
        suggested_canonical = cls._choose_canonical(group, name_map)
        return {
            "group_index": idx,
            "group_size": len(group),
            "entity_ids": group,
            "entity_labels": labels,
            "why_matched": why,
            "confidence": confidence,
            "suggested_canonical": suggested_canonical,
        }

    def __init__(self, conn, workspace: Path):
        self.conn = conn
        self.workspace = workspace
        self.entities = EntityRepository(conn)
        self.pages = PageRepository(conn)
        self.search = SearchRepository(conn)
        self.tasks = TaskRepository(conn)
        self.timeline = TimelineRepository(conn)

    @staticmethod
    def _normalize_name(name: str) -> str:
        return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")

    @classmethod
    def _tokenize(cls, name: str) -> list[str]:
        raw = re.sub(r"[^a-z0-9]+", " ", name.lower()).split()
        tokens: list[str] = []
        for token in raw:
            if token in cls._STOPWORDS:
                continue
            if len(token) > 3 and token.endswith("s"):
                token = token[:-1]
            tokens.append(token)
        return tokens

    @classmethod
    def _name_similarity(cls, left: str, right: str) -> float:
        left_tokens = cls._tokenize(left)
        right_tokens = cls._tokenize(right)
        if not left_tokens or not right_tokens:
            return 0.0
        left_set = set(left_tokens)
        right_set = set(right_tokens)
        jaccard = len(left_set & right_set) / len(left_set | right_set)
        first_match = 1.0 if left_tokens[0] == right_tokens[0] else 0.0
        last_match = 1.0 if left_tokens[-1] == right_tokens[-1] else 0.0
        prefix_match = 0.0
        if left_tokens[0][:4] == right_tokens[0][:4]:
            prefix_match = 1.0
        return (0.45 * jaccard) + (0.25 * first_match) + (0.15 * last_match) + (0.15 * prefix_match)

    def _insert_job(self, payload: dict[str, Any], result: dict[str, Any]) -> str:
        job_id = f"job-{now_iso().replace(':', '').replace('-', '').replace('.', '')}"
        self.conn.execute(
            """
            INSERT INTO jobs (id, job_type, status, payload_json, result_json, priority, created_at)
            VALUES (?, 'dream_cycle_dedupe', 'done', ?, ?, 3, ?)
            """,
            (job_id, json.dumps(payload), json.dumps(result), now_iso()),
        )
        self.conn.commit()
        return job_id

    def scan(self) -> DreamDedupeReport:
        entities = self.entities.list()
        name_map: dict[str, dict[str, Any]] = {entity.get("id"): entity for entity in entities if entity.get("id")}
        groups: list[list[str]] = []
        seen_pairs: set[tuple[str, str]] = set()

        exact_buckets: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
        for entity in entities:
            canonical = entity.get("canonical_name") or ""
            key = self._normalize_name(canonical)
            if key:
                exact_buckets[(key, entity.get("entity_type") or "", entity.get("domain") or "")].append(entity)

        for bucket in exact_buckets.values():
            if len(bucket) > 1:
                groups.append(sorted({item["id"] for item in bucket if item.get("id")}))

        for i, left in enumerate(entities):
            left_id = left.get("id")
            left_name = left.get("canonical_name") or ""
            if not left_id or not left_name:
                continue
            for right in entities[i + 1 :]:
                right_id = right.get("id")
                right_name = right.get("canonical_name") or ""
                if not right_id or not right_name:
                    continue
                pair = tuple(sorted((left_id, right_id)))
                if pair in seen_pairs:
                    continue
                seen_pairs.add(pair)
                if left.get("entity_type") != right.get("entity_type"):
                    continue
                if left.get("domain") != right.get("domain"):
                    continue
                score = self._name_similarity(left_name, right_name)
                if score >= 0.75 and left_id != right_id:
                    groups.append([left_id, right_id])

        normalized_groups: list[list[str]] = []
        for group in groups:
            unique = sorted(dict.fromkeys(group))
            if len(unique) > 1 and unique not in normalized_groups:
                normalized_groups.append(unique)
        groups = normalized_groups

        report_dir = self.workspace / "brain" / "reports"
        report_dir.mkdir(parents=True, exist_ok=True)
        report_path = report_dir / f"dream-dedupe-{now_iso().replace(':', '').replace('-', '').replace('.', '')}.md"
        lines = [
            "# Dream Dedupe Candidates",
            "",
            f"- scanned_entities: {len(entities)}",
            f"- duplicate_groups: {len(groups)}",
            "",
        ]
        if groups:
            lines.append("## Groups")
            group_infos = [self._build_group_info(idx, group, name_map) for idx, group in enumerate(groups, start=1)]
            for group_info in group_infos:
                names = ", ".join(group_info["entity_labels"])
                lines.append(f"- group {group_info['group_index']}: {names}")
                lines.append(f"  - suggested_canonical: {group_info['suggested_canonical']}")
                lines.append(f"  - confidence: {group_info['confidence']}")
                if group_info.get("why_matched"):
                    lines.append(f"  - why_matched: {', '.join(group_info['why_matched'])}")
        else:
            lines.append("No duplicate candidates found.")
        report_text = "\n".join(lines) + "\n"
        report_path.write_text(report_text, encoding="utf-8")

        page_id = f"rep_{now_iso().replace(':', '').replace('-', '').replace('.', '')}"
        page_slug = slugify(f"dream dedupe candidates {page_id}")
        page_path = report_dir / f"{page_slug}.md"
        page_path.write_text(report_text, encoding="utf-8")
        self.pages.upsert(type("PageLike", (), {
            "id": page_id,
            "page_type": "report",
            "title": "Dream Dedupe Candidates",
            "slug": page_slug,
            "path": str(page_path),
            "entity_id": None,
            "domain": "core",
            "template_name": "report.md.j2",
            "status": "active",
            "summary": build_summary_preview(report_text),
            "hash": None,
            "indexed_at": now_iso(),
        })())
        self.search.upsert("report", page_id, "Dream Dedupe Candidates", build_summary_preview(report_text), report_text, "dream")

        proposal_task_id = None
        if groups:
            proposal_task = Task(
                id=f"task_merge_{page_id}",
                title="Review dedupe candidates and propose merges",
                description=f"Review {len(groups)} duplicate candidate groups from {page_path.name} and propose safe merges.",
                task_type="review",
                status="pending",
                priority=2,
                domain="core",
                metadata_json={
                    "dedupe_report_page_id": page_id,
                    "dedupe_report_page_path": str(page_path),
                    "candidate_groups": [
                    self._build_group_info(idx, group, name_map)
                    for idx, group in enumerate(groups, start=1)
                ],
                },
            )
            created_task = self.tasks.create(proposal_task)
            proposal_task_id = created_task["id"]
            task_page_path = self.workspace / "brain" / "pages" / "tasks" / f"{slugify(proposal_task.title)}.md"
            task_page_path.parent.mkdir(parents=True, exist_ok=True)
            task_lines = [
                "---",
                "page_type: task",
                f"page_id: pag_{proposal_task_id}",
                f"task_id: {proposal_task_id}",
                "task_type: review",
                "status: pending",
                "priority: 2",
                "---",
                "",
                f"# {proposal_task.title}",
                "",
                "## Description",
                proposal_task.description or "",
                "",
                "## Recommended Actions",
                "- confirm whether each candidate group is the same real-world entity",
                "- merge obvious duplicates only after checking source evidence",
                "- leave uncertain groups pending for another review round",
                "",
                "## Candidate Groups",
            ]
            for group_info in proposal_task.metadata_json.get("candidate_groups", []):
                group_names = ", ".join(group_info.get("entity_labels") or group_info.get("entity_ids") or [])
                task_lines.append(f"- group {group_info.get('group_index')}: {group_names}")
                task_lines.append(f"  - suggested_canonical: {group_info.get('suggested_canonical')}")
                task_lines.append(f"  - confidence: {group_info.get('confidence')}")
                why_matched = group_info.get("why_matched") or []
                if why_matched:
                    task_lines.append(f"  - why_matched: {', '.join(why_matched)}")
            task_lines.extend([
                "",
                "## Source",
                f"- [Dream Dedupe Candidates]({page_path.as_posix()}) [{page_id}]",
                f"- report_page_id: {page_id}",
            ])
            task_text = "\n".join(task_lines) + "\n"
            task_page_path.write_text(task_text, encoding="utf-8")
            self.pages.upsert(type("PageLike", (), {
                "id": f"pag_{proposal_task_id}",
                "page_type": "task",
                "title": proposal_task.title,
                "slug": slugify(proposal_task.title),
                "path": str(task_page_path),
                "entity_id": None,
                "domain": "core",
                "template_name": "task.md.j2",
                "status": "active",
                "summary": proposal_task.description,
                "hash": None,
                "indexed_at": now_iso(),
            })())
            self.search.upsert("task", proposal_task_id, proposal_task.title, build_summary_preview(task_text), task_text, "core")
            self.timeline.add(TimelineEvent(
                id=f"evt_{proposal_task_id}",
                entity_id=groups[0][0],
                event_type="dedupe_proposal",
                event_time=now_iso(),
                title="Deduplication merge proposal created",
                description=proposal_task.description,
                task_id=proposal_task_id,
                page_id=page_id,
                metadata_json={"dedupe_report_page_id": page_id, "candidate_groups": groups},
            ))
        self.conn.commit()

        job_id = self._insert_job(
            {"workspace": str(self.workspace)},
            {"report_path": str(report_path), "report_page_path": str(page_path), "duplicate_groups": groups, "proposal_task_id": proposal_task_id},
        )
        return DreamDedupeReport(job_id=job_id, groups=groups, report_path=str(report_path), proposal_task_id=proposal_task_id)


def run_dream_dedupe():
    with open_runtime() as (cfg, conn):
        ensure_workspace_tree(cfg.workspace)
        return DreamDedupeService(conn, cfg.workspace).scan()
