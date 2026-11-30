"""Versioned API integration tests through the Flask app and PostgreSQL models."""

from __future__ import annotations

from io import BytesIO
from typing import Any

from app import create_app
from app.models import db


class FakeCursor:
    def __init__(self, conn: FakeConnection) -> None:
        self.conn = conn
        self.description = None
        self.rows: list[tuple[Any, ...]] = []

    def __enter__(self) -> FakeCursor:
        return self

    def __exit__(self, *exc: object) -> bool:
        return False

    def execute(self, sql: str, params: Any = ()) -> None:
        self.conn.calls.append((" ".join(sql.split()), tuple(params)))
        result = self.conn.results.pop(0) if self.conn.results else []
        self.description = [(key,) for key in result[0]] if result else None
        self.rows = [tuple(row.values()) for row in result]

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self.rows


class FakeConnection:
    def __init__(self, results: list[list[dict[str, Any]]]) -> None:
        self.results = results
        self.calls: list[tuple[str, tuple[Any, ...]]] = []
        self.commits = 0

    def cursor(self) -> FakeCursor:
        return FakeCursor(self)

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        pass

    def close(self) -> None:
        pass


def test_factory_wires_postgres_bytea_upload_and_file_read(monkeypatch) -> None:
    pdf_bytes = b"%PDF-1.7 integration test"
    course_row = {
        "course_id": 5,
        "course_code": "SVRI261105",
        "course_name": "Basis Data",
    }
    created_row = {
        "material_id": 3,
        "title": "Catatan",
        "file_nm": "catatan.pdf",
        "file_sz": len(pdf_bytes),
        "mime_type": "application/pdf",
        "uploaded_at": "2026-11-29T14:00:00+07:00",
        "course_id": 5,
        "creator": "Ari",
    }
    joined_row = {
        **created_row,
        "course_code": "SVRI261105",
        "course_name": "Basis Data",
    }
    courses_conn = FakeConnection([[course_row]])
    upload_conn = FakeConnection([[course_row], [created_row], [joined_row]])
    file_conn = FakeConnection([[{"file_nm": "catatan.pdf", "file_data": pdf_bytes}]])
    connections = [courses_conn, upload_conn, file_conn]
    requested_urls: list[str] = []

    def open_connection(database_url: str):
        requested_urls.append(database_url)
        return connections.pop(0)

    monkeypatch.setattr(db, "get_connection", open_connection)
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_URL": "postgresql://test.invalid/db",
            "CRON_SECRET": "cron-test",
        }
    )
    client = app.test_client()

    courses = client.get("/api/v1/courses")
    assert courses.status_code == 200
    assert courses.get_json()["data"] == [course_row]

    uploaded = client.post(
        "/api/v1/materials",
        data={
            "course_id": "5",
            "title": "Catatan",
            "creator": "Ari",
            "file": (BytesIO(pdf_bytes), "catatan.pdf", "application/pdf"),
        },
        content_type="multipart/form-data",
    )

    assert uploaded.status_code == 201
    metadata = uploaded.get_json()["data"]
    assert metadata["file_url"] == "/api/v1/materials/3/file"
    assert "file_data" not in metadata
    assert "file_pth" not in metadata
    assert upload_conn.commits == 1
    assert pdf_bytes in upload_conn.calls[1][1]

    preview = client.get(metadata["file_url"])
    assert preview.status_code == 200
    assert preview.mimetype == "application/pdf"
    assert preview.data == pdf_bytes
    assert "attachment" not in preview.headers["Content-Disposition"]
    assert requested_urls == [
        "postgresql://test.invalid/db",
        "postgresql://test.invalid/db",
        "postgresql://test.invalid/db",
    ]

    unavailable_dispatch = client.post(
        "/api/v1/reminders/dispatch",
        headers={"Authorization": "Bearer cron-test"},
    )
    assert unavailable_dispatch.status_code == 503
    assert unavailable_dispatch.get_json()["error"]["code"] == "service_unavailable"


def test_factory_reports_database_adapter_unavailable_without_database_url() -> None:
    app = create_app({"TESTING": True, "DATABASE_URL": ""})

    response = app.test_client().get("/api/v1/courses")

    assert response.status_code == 503
    assert response.get_json()["error"]["code"] == "service_unavailable"
