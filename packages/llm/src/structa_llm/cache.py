"""Response cache on disk, keyed by everything that determines the answer (ADR 0006).

Committed to the repository, so reports regenerate without calling the API and CI never
needs a key. A different model, effort, prompt version or input is a different key.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


class ResponseCache:
    def __init__(self, directory: Path) -> None:
        self.directory = directory

    @staticmethod
    def key(request: dict[str, Any]) -> str:
        canonical = json.dumps(request, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        # 128 bits: no collision in practice, and short enough for Windows path limits.
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:32]

    def get(self, key: str) -> dict[str, Any] | None:
        path = self.directory / f"{key}.json"
        if not path.exists():
            return None
        record: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        return record

    def put(self, key: str, record: dict[str, Any]) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        text = json.dumps(record, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
        (self.directory / f"{key}.json").write_bytes(text.encode("utf-8"))
