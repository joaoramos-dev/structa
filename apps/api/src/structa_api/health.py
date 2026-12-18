"""Liveness and readiness: is the database reachable and is pgvector installed?"""

import logging
from typing import Annotated, Literal, Protocol

import psycopg
from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel

from structa_api.settings import get_settings

logger = logging.getLogger(__name__)

router = APIRouter()


class DatabaseUnavailableError(Exception):
    """The database could not be reached."""


class DatabaseProbe(Protocol):
    def pgvector_version(self) -> str | None:
        """Installed pgvector version, or None if the extension is missing.

        Raises DatabaseUnavailableError when the database cannot be reached.
        """
        ...


class PsycopgProbe:
    def __init__(self, dsn: str, connect_timeout_s: int) -> None:
        self._dsn = dsn
        self._connect_timeout_s = connect_timeout_s

    def pgvector_version(self) -> str | None:
        try:
            with psycopg.connect(self._dsn, connect_timeout=self._connect_timeout_s) as conn:
                row = conn.execute(
                    "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
                ).fetchone()
        except psycopg.Error as exc:
            raise DatabaseUnavailableError(str(exc)) from exc
        return None if row is None else str(row[0])


def get_probe() -> DatabaseProbe:
    settings = get_settings()
    return PsycopgProbe(settings.database_url, settings.db_connect_timeout_s)


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["ok", "unavailable"]
    pgvector: str | None


@router.get("/health")
def health(
    response: Response, probe: Annotated[DatabaseProbe, Depends(get_probe)]
) -> HealthResponse:
    try:
        version = probe.pgvector_version()
    except DatabaseUnavailableError as exc:
        # Details go to the log only: they can contain host names or credentials.
        logger.warning("health: database unavailable: %s", exc)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthResponse(status="degraded", database="unavailable", pgvector=None)

    if version is None:
        logger.warning("health: pgvector extension is not installed")
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthResponse(status="degraded", database="ok", pgvector=None)

    return HealthResponse(status="ok", database="ok", pgvector=version)
