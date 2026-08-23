from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import get_db
from app.main import app
from app.models import Base, CollectedValue, FtpServer, MonitorItem, XmlFile


@pytest.fixture()
def client(db_env, monkeypatch):
    def override_get_db():
        yield db_env.session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(get_db, None)


def create_server(client, **overrides):
    payload = dict(name="srv1", host="127.0.0.1", port=21, username="u",
                   password="secret", use_tls=False, remote_dir="/")
    payload.update(overrides)
    return client.post("/api/servers", json=payload)


def seed_file(session, server_id, tmp_path, name="report.xml", minutes_ago=0):
    path = tmp_path / f"{server_id}_{name}"
    path.write_bytes(b"<root><status>UP</status></root>")
    row = XmlFile(
        server_id=server_id,
        remote_name=name,
        local_path=str(path),
        size=path.stat().st_size,
        content_hash="h" * 64,
        fetched_at=datetime.now(timezone.utc) - timedelta(minutes=minutes_ago),
    )
    session.add(row)
    session.commit()
    return row


def test_create_server_returns_without_password(client, db_env):
    response = create_server(client)
    assert response.status_code == 201
    body = response.json()
    assert "password" not in body
    stored = db_env.session.query(FtpServer).filter_by(name="srv1").one()
    assert stored.password == "secret"


def test_list_servers(client):
    create_server(client)
    create_server(client, name="srv2", use_tls=True)
    names = [s["name"] for s in client.get("/api/servers").json()]
    assert names == ["srv1", "srv2"]


def test_patch_server_password_null_keeps_old(client, db_env):
    create_server(client)
    server = db_env.session.query(FtpServer).one()
    patched = client.patch(f"/api/servers/{server.id}", json={"password": None})
    assert patched.status_code == 200
    db_env.session.expire_all()
    assert db_env.session.get(FtpServer, server.id).password == "secret"


def test_duplicate_server_name_rejected(client):
    create_server(client)
    second = create_server(client)
    assert second.status_code == 400


def test_delete_server_cascades_related_rows(client, db_env, tmp_path):
    created = create_server(client).json()
    monitor = MonitorItem(name="m", server_id=created["id"], xpath="/root/status[1]")
    db_env.session.add(monitor)
    db_env.session.commit()
    file_row = seed_file(db_env.session, created["id"], tmp_path)
    db_env.session.add(
        CollectedValue(monitor_id=monitor.id, value_text="UP",
                       source_file=file_row.remote_name)
    )
    db_env.session.commit()

    deleted = client.delete(f"/api/servers/{created['id']}")
    assert deleted.status_code == 204
    db_env.session.expire_all()
    assert db_env.session.query(MonitorItem).count() == 0
    assert db_env.session.query(XmlFile).count() == 0
    assert db_env.session.query(CollectedValue).count() == 0


def test_connection_test_endpoint_reports_result(client, monkeypatch):
    created = create_server(client).json()

    monkeypatch.setattr("app.api.servers.ftp_service.test_connection",
                        lambda server: (True, "연결 성공"))
    ok = client.post(f"/api/servers/{created['id']}/test").json()
    assert ok["ok"] is True

    monkeypatch.setattr("app.api.servers.ftp_service.test_connection",
                        lambda server: (False, "FTP 연결 실패: 거부"))
    bad = client.post(f"/api/servers/{created['id']}/test").json()
    assert bad["ok"] is False and "실패" in bad["message"]


def test_files_listing_requires_server_id(client):
    assert client.get("/api/files").status_code == 422


def test_files_listing_sorted_fetched_desc(client, db_env, tmp_path):
    created = create_server(client).json()
    seed_file(db_env.session, created["id"], tmp_path, name="old.xml", minutes_ago=30)
    seed_file(db_env.session, created["id"], tmp_path, name="new.xml", minutes_ago=1)

    names = [f["remote_name"] for f in
             client.get("/api/files", params={"server_id": created["id"]}).json()]
    assert names == ["new.xml", "old.xml"]


def test_tree_and_raw_endpoints(client, db_env, tmp_path):
    created = create_server(client).json()
    row = seed_file(db_env.session, created["id"], tmp_path)

    tree = client.get(f"/api/files/{row.id}/tree").json()
    assert tree["tag"] == "root"
    assert tree["children"][0]["text"] == "UP"

    raw = client.get(f"/api/files/{row.id}/raw")
    assert raw.status_code == 200
    assert "text/plain" in raw.headers["content-type"]
    assert "<status>UP</status>" in raw.text


def test_xpath_preview_ok_and_invalid(client, db_env, tmp_path):
    created = create_server(client).json()
    row = seed_file(db_env.session, created["id"], tmp_path)

    values = client.get(
        f"/api/files/{row.id}/xpath", params={"expr": "/root/status[1]"}
    ).json()["values"]
    assert values == ["UP"]

    invalid = client.get(
        f"/api/files/{row.id}/xpath", params={"expr": "//[["}
    )
    assert invalid.status_code == 400


def test_missing_file_returns_404(client):
    assert client.get("/api/files/999/tree").status_code == 404


def test_monitor_create_rejects_unknown_server(client):
    response = client.post("/api/monitors", json={
        "name": "m", "server_id": 424242, "xpath": "/root/status[1]"})
    assert response.status_code == 400


def test_monitor_crud_and_toggle(client, db_env):
    created = create_server(client).json()
    made = client.post("/api/monitors", json={
        "name": "status-watch", "server_id": created["id"],
        "xpath": "/root/status[1]", "interval_seconds": 30})
    assert made.status_code == 201
    monitor_id = made.json()["id"]

    toggled = client.patch(f"/api/monitors/{monitor_id}", json={"enabled": False})
    assert toggled.json()["enabled"] is False

    listed = client.get("/api/monitors").json()
    assert listed[0]["xpath"] == "/root/status[1]"
    assert listed[0]["last_value"] is None


def test_monitor_values_ordered_asc_with_limit(client, db_env):
    created = create_server(client).json()
    monitor = MonitorItem(name="m", server_id=created["id"], xpath="/x")
    db_env.session.add(monitor)
    db_env.session.commit()
    for i, minute in enumerate([40, 20, 5]):
        db_env.session.add(CollectedValue(
            monitor_id=monitor.id, value_text=f"v{i}",
            source_file="f.xml",
            collected_at=datetime.now(timezone.utc) - timedelta(minutes=minute)))
    db_env.session.commit()

    rows = client.get(f"/api/monitors/{monitor.id}/values").json()
    assert [r["value_text"] for r in rows] == ["v0", "v1", "v2"]

    limited = client.get(f"/api/monitors/{monitor.id}/values", params={"limit": 2}).json()
    assert [r["value_text"] for r in limited] == ["v1", "v2"]


def test_collect_now_endpoint(client, db_env, monkeypatch):
    created = create_server(client).json()
    monitor = MonitorItem(name="m", server_id=created["id"], xpath="/x")
    db_env.session.add(monitor)
    db_env.session.commit()

    monkeypatch.setattr("app.api.monitors.scheduler_service.run_monitor_once",
                        lambda m: "42")

    result = client.post(f"/api/monitors/{monitor.id}/collect-now").json()
    assert result == {"value": "42"}


def test_server_series_batch_shape(client, db_env):
    created = create_server(client).json()
    monitor = MonitorItem(name="cpu", server_id=created["id"], xpath="/root/cpu[1]")
    db_env.session.add(monitor)
    db_env.session.commit()
    db_env.session.add(CollectedValue(
        monitor_id=monitor.id, value_text="12.5", source_file="f.xml",
        collected_at=datetime.now(timezone.utc)))
    db_env.session.commit()

    batch = client.get(
        f"/api/servers/{created['id']}/monitors/values", params={"hours": 6}).json()
    assert batch["monitors"][0]["name"] == "cpu"
    assert len(batch["monitors"][0]["points"]) == 1
    assert batch["monitors"][0]["points"][0]["value"] == "12.5"


def test_missing_server_series_returns_404(client):
    assert client.get("/api/servers/987654/monitors/values").status_code == 404
