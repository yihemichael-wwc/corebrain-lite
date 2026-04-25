from __future__ import annotations

from pathlib import Path

from corebrain.services.entity_service import EntityService, TaskService
from corebrain.config import load_config
from corebrain.db import connect
from corebrain.models import Entity, Source, TimelineEvent, Task, EntityLink
from corebrain.utils.time import now_iso
from corebrain.utils.slug import slugify
from corebrain.utils.files import ensure_workspace
from corebrain.utils.jsonx import dumps
from corebrain.repositories import SourceRepository


def add_source(source: Source):
    cfg = load_config()
    ensure_workspace(cfg.workspace)
    conn = connect(cfg.sqlite_path)
    try:
        repo = SourceRepository(conn)
        result = repo.add(source)
        conn.commit()
        return result
    finally:
        conn.close()


def upsert_entity(entity: Entity):
    cfg = load_config()
    ensure_workspace(cfg.workspace)
    conn = connect(cfg.sqlite_path)
    try:
        service = EntityService(conn, cfg.workspace / "brain" / "pages")
        return service.upsert_entity(entity)
    finally:
        conn.close()


def add_event(event: TimelineEvent):
    cfg = load_config()
    ensure_workspace(cfg.workspace)
    conn = connect(cfg.sqlite_path)
    try:
        service = EntityService(conn, cfg.workspace / "brain" / "pages")
        return service.add_event(event)
    finally:
        conn.close()


def add_link(link: EntityLink):
    cfg = load_config()
    ensure_workspace(cfg.workspace)
    conn = connect(cfg.sqlite_path)
    try:
        service = EntityService(conn, cfg.workspace / "brain" / "pages")
        return service.link(link)
    finally:
        conn.close()


def create_task(task: Task):
    cfg = load_config()
    ensure_workspace(cfg.workspace)
    conn = connect(cfg.sqlite_path)
    try:
        service = TaskService(conn)
        return service.create_task(task)
    finally:
        conn.close()
