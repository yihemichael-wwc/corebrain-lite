from __future__ import annotations

import os
from pathlib import Path
import yaml

_ACTIVE_ENV: str | None = None


def set_env(env: str | None) -> None:
    global _ACTIVE_ENV
    _ACTIVE_ENV = env
    if env:
        os.environ["COREBRAIN_ENV"] = env


class Config:
    def __init__(self, data: dict):
        self.data = data

    def _get_nested(self, *keys, default=None):
        cur = self.data
        for key in keys:
            if not isinstance(cur, dict):
                return default
            cur = cur.get(key)
            if cur is None:
                return default
        return cur

    @property
    def workspace(self) -> Path:
        return Path(self.data["workspace"])

    @property
    def sqlite_path(self) -> Path:
        return Path(self.data["sqlite_path"])

    @property
    def pages_dir(self) -> Path:
        return Path(self.data.get("pages_dir", ""))

    @property
    def artifacts_dir(self) -> Path:
        return Path(self.data.get("artifacts_dir", ""))

    @property
    def logs_dir(self) -> Path:
        return Path(self.data.get("logs_dir", ""))

    @property
    def jobs_dir(self) -> Path:
        return Path(self.data.get("jobs_dir", ""))

    @property
    def task_import_min_score(self) -> int:
        value = self._get_nested("task_import", "min_score", default=2)
        try:
            return int(value)
        except Exception:
            return 2

    @property
    def message_task_min_score(self) -> int:
        value = self._get_nested("message_task_import", "min_score", default=2)
        try:
            return int(value)
        except Exception:
            return 2

    @property
    def entity_promotion_min_confidence(self) -> float:
        value = self._get_nested("entity_import", "min_confidence", default=0.6)
        try:
            return float(value)
        except Exception:
            return 0.6

    @property
    def import_mentions_weight(self) -> float:
        value = self._get_nested("import_links", "mentions_weight", default=0.6)
        try:
            return float(value)
        except Exception:
            return 0.6

    @property
    def import_mentions_confidence(self) -> float:
        value = self._get_nested("import_links", "mentions_confidence", default=0.72)
        try:
            return float(value)
        except Exception:
            return 0.72

    @property
    def search_result_type_order(self) -> list[str]:
        value = self._get_nested("search", "result_type_order", default=["entity", "source", "task", "other"])
        if isinstance(value, str):
            candidates = [part.strip() for part in value.replace(",", " ").split() if part.strip()]
        elif isinstance(value, (list, tuple)):
            candidates = [str(item).strip() for item in value if str(item).strip()]
        else:
            candidates = []
        order: list[str] = []
        seen: set[str] = set()
        for item in [*candidates, "entity", "source", "task", "other"]:
            if item and item not in seen:
                seen.add(item)
                order.append(item)
        return order


def load_config(path: str | Path | None = None, *, env: str | None = None) -> Config:
    env_name = env or _ACTIVE_ENV or os.environ.get("COREBRAIN_ENV") or "default"
    if path is None:
        config_base = Path.cwd() / "config"
        path = config_base / f"{env_name}.yaml"
        if not path.exists():
            path = config_base / "default.yaml"
        if not path.exists():
            path = Path(__file__).resolve().parents[2] / "config" / "default.yaml"
    else:
        path = Path(path)
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    # The default config stores paths relative to the project root.
    base = path.parent.parent
    for key in ("workspace", "sqlite_path", "artifacts_dir", "logs_dir", "jobs_dir", "pages_dir"):
        value = data.get(key)
        if isinstance(value, str) and value and not Path(value).is_absolute():
            data[key] = str((base / value).resolve())
    return Config(data)
