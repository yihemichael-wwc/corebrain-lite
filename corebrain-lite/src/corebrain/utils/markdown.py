from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


@dataclass(frozen=True)
class HeadingLink:
    level: int
    text: str
    anchor: str


@dataclass(frozen=True)
class SectionLink:
    text: str
    anchor: str
    href: str


def markdown_anchor(text: str) -> str:
    """Generate a GitHub-style markdown anchor slug."""
    text = text.strip().lower()
    text = re.sub(r"[^\w\u4e00-\u9fff\s-]", "", text)
    text = re.sub(r"\s+", "-", text)
    return re.sub(r"-+", "-", text).strip("-")


def extract_heading_links(markdown_text: str) -> list[HeadingLink]:
    headings: list[HeadingLink] = []
    for line in markdown_text.splitlines():
        match = _HEADING_RE.match(line)
        if not match:
            continue
        level = len(match.group(1))
        text = match.group(2).strip()
        if level < 2:
            continue
        headings.append(HeadingLink(level=level, text=text, anchor=markdown_anchor(text)))
    return headings


def render_section_links(page_path: str | None, markdown_text: str, max_links: int = 6) -> list[str]:
    links: list[str] = []
    for heading in extract_heading_links(markdown_text)[:max_links]:
        url = f"{page_path}#{heading.anchor}" if page_path else f"#{heading.anchor}"
        links.append(f"- [{heading.text}]({url})")
    return links


def render_book_section_links(page_path: str | None, chapters: Iterable[dict], max_links: int = 24) -> list[str]:
    links: list[str] = []
    for chapter in list(chapters)[:max_links]:
        title = str(chapter.get("title") or chapter.get("name") or chapter.get("heading") or "Chapter")
        anchor = str(chapter.get("anchor") or markdown_anchor(title))
        href = chapter.get("href") or chapter.get("url")
        if not href:
            href = f"{page_path}#{anchor}" if page_path else f"#{anchor}"
        links.append(f"- [{title}]({href})")
    return links


def _extract_section_items(markdown_text: str, heading: str, max_items: int = 3) -> list[str]:
    lines = markdown_text.splitlines()
    target = heading.strip().lower()
    in_section = False
    items: list[str] = []
    for raw in lines:
        line = raw.rstrip()
        if _HEADING_RE.match(line):
            current_heading = _HEADING_RE.match(line).group(2).strip().lower()
            if in_section and current_heading != target:
                break
            in_section = current_heading == target
            continue
        if not in_section:
            continue
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("- "):
            items.append(stripped)
        elif not items and len(stripped) <= 160:
            items.append(stripped)
        if len(items) >= max_items:
            break
    return items


def build_summary_preview(markdown_text: str, max_lines: int = 5) -> str:
    lines: list[str] = []
    for heading in ("Timeline", "Relationships", "Related Entities", "Candidate Groups", "Decision", "Merge Diff Summary", "Recommended Actions", "Current Truth", "Key Facts"):
        items = _extract_section_items(markdown_text, heading, max_items=2)
        if items:
            if heading == "Current Truth" and lines:
                continue
            lines.extend(items)
        if len(lines) >= max_lines:
            break
    if not lines:
        for raw in markdown_text.splitlines():
            stripped = raw.strip()
            if not stripped or stripped.startswith("#") or stripped == "---":
                continue
            lines.append(stripped)
            if len(lines) >= max_lines:
                break
    return " | ".join(lines[:max_lines])


def read_text_file(path: str | Path | None) -> str:
    if not path:
        return ""
    file_path = Path(path)
    return file_path.read_text(encoding="utf-8") if file_path.exists() else ""


def read_markdown_text(page_path: str | None) -> str:
    return read_text_file(page_path)


def render_human_readable_result(
    *,
    title: str,
    target_type: str,
    target_id: str,
    summary: str | None = None,
    page_path: str | None = None,
    markdown_text: str = "",
) -> str:
    lines: list[str] = [f"{title} [{target_type}:{target_id}]"]
    if summary:
        lines.append(f"Summary: {summary}")
    if page_path:
        lines.append(f"Page: {page_path}")
    highlight_sections = [
        ("Timeline", "Timeline"),
        ("Relationships", "Relationships"),
        ("Related Entities", "Related Entities"),
        ("Candidate Groups", "Candidate Groups"),
        ("Decision", "Decision"),
        ("Merge Diff Summary", "Merge Diff Summary"),
        ("Recommended Actions", "Recommended Actions"),
    ]
    for heading, label in highlight_sections:
        items = _extract_section_items(markdown_text, heading)
        if items:
            lines.append(f"{label}:")
            lines.extend(items)
    section_links = render_section_links(page_path, markdown_text)
    if section_links:
        lines.append("Sections:")
        lines.extend(section_links)
    return "\n".join(lines)


def render_page_result(*, page: dict, markdown_text: str = "") -> str:
    title = page.get("title") or page.get("canonical_name") or page.get("name") or "Untitled"
    target_type = page.get("page_type") or page.get("target_type") or "page"
    target_id = page.get("id") or page.get("target_id") or ""
    summary = page.get("summary") or ""
    page_path = page.get("path") or page.get("page_path")
    return render_human_readable_result(
        title=title,
        target_type=target_type,
        target_id=target_id,
        summary=summary,
        page_path=page_path,
        markdown_text=markdown_text,
    )


def render_source_result(*, source: dict) -> str:
    lines = [
        f"{source['title'] or source['id']} [source:{source['id']}]",
        f"Type: {source.get('source_type') or ''}",
        f"Platform: {source.get('platform') or ''}",
        f"Author: {source.get('author') or ''}",
        f"URL: {source.get('url') or ''}",
        f"External ref: {source.get('external_ref') or ''}",
        f"Imported at: {source.get('imported_at') or source.get('captured_at') or ''}",
    ]
    return "\n".join(lines)
