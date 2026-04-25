from __future__ import annotations

from pathlib import Path
import yaml


class Config:
    def __init__(self, data: dict):
        self.data = data

    @property
    def workspace(self) -> Path:
        return Path(self.data["workspace"])

    @property
    def sqlite_path(self) -> Path:
        return Path(self.data["sqlite_path"])


def load_config(path: str | Path = "config/default.yaml") -> Config:
    with open(path, "r", encoding="utf-8") as f:
        return Config(yaml.safe_load(f) or {})
