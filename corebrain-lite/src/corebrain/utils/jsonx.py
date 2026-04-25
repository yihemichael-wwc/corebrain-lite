from __future__ import annotations

import json


def dumps(data) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True)


def loads(text: str, default=None):
    if not text:
        return default if default is not None else {}
    return json.loads(text)
