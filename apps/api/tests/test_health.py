"""Unit tests for GET /health. The database is replaced by fake probes."""

from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from structa_api.health import DatabaseUnavailableError, get_probe
from structa_api.main import create_app

MakeClient = Callable[["FakeProbe"], TestClient]


class FakeProbe:
    def __init__(self, version: str | None = None, *, unreachable: bool = False) -> None:
        self._version = version
        self._unreachable = unreachable

    def pgvector_version(self) -> str | None:
        if self._unreachable:
            raise DatabaseUnavailableError("connection refused: host=db password=secret")
        return self._version


@pytest.fixture
def client_with() -> Iterator[MakeClient]:
    app = create_app()

    def make(probe: FakeProbe) -> TestClient:
        app.dependency_overrides[get_probe] = lambda: probe
        return TestClient(app)

    yield make
    app.dependency_overrides.clear()


def test_ok_when_database_and_pgvector_are_available(client_with: MakeClient) -> None:
    response = client_with(FakeProbe("0.8.1")).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok", "pgvector": "0.8.1"}


def test_503_when_database_is_unreachable(client_with: MakeClient) -> None:
    response = client_with(FakeProbe(unreachable=True)).get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "database": "unavailable", "pgvector": None}


def test_503_when_pgvector_extension_is_missing(client_with: MakeClient) -> None:
    response = client_with(FakeProbe(None)).get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "database": "ok", "pgvector": None}


def test_error_details_do_not_leak_into_the_response(client_with: MakeClient) -> None:
    response = client_with(FakeProbe(unreachable=True)).get("/health")

    assert "secret" not in response.text
    assert "host=" not in response.text
