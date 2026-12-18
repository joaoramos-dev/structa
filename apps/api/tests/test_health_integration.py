"""Integration test against a real PostgreSQL with pgvector.

Run with `uv run pytest -m integration`. Fails (does not skip) without DATABASE_URL,
so a misconfigured CI job cannot pass silently.
"""

import os

import pytest

from structa_api.health import PsycopgProbe


@pytest.mark.integration
def test_real_database_reports_pgvector_version() -> None:
    dsn = os.environ.get("DATABASE_URL")
    assert dsn, "DATABASE_URL must be set for integration tests"

    version = PsycopgProbe(dsn, connect_timeout_s=5).pgvector_version()

    assert version is not None
    assert version[0].isdigit()
