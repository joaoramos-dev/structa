"""Keys from the environment or from a local, gitignored .env."""

from __future__ import annotations

import os
from pathlib import Path


def read_setting(name: str, env_file: Path = Path(".env")) -> str:
    value = os.environ.get(name, "").strip()
    if not value and env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            found, sep, text = line.strip().partition("=")
            if sep and found.strip() == name:
                value = text.strip().strip("\"'")
    return value
