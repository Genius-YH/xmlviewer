from sqlalchemy import inspect

from fastapi.testclient import TestClient

from app.database import DATA_DIR, engine, init_db
from app.main import app

EXPECTED_TABLES = {"ftp_servers", "xml_files", "monitor_items", "collected_values"}


def test_app_imports() -> None:
    assert app.title


def test_init_db_creates_all_tables_and_db_file() -> None:
    init_db()
    inspector = inspect(engine)
    names = set(inspector.get_table_names())
    assert EXPECTED_TABLES <= names, f"missing tables: {EXPECTED_TABLES - names}"
    assert (DATA_DIR / "app.db").exists()


def test_health_endpoint() -> None:
    with TestClient(app) as client:
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
