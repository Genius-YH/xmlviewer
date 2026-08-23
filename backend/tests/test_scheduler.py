from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from apscheduler.schedulers.background import BackgroundScheduler

from app.services import scheduler as sched
from app.models import CollectedValue, FtpServer, MonitorItem, XmlFile

SAMPLE_XML = b"<root><status>UP</status><hidden>secret</hidden></root>"


def make_server(**overrides):
    base = dict(id=1, name="srv", host="127.0.0.1", port=21, username="u", password="p",
                use_tls=False, remote_dir="/", active=True)
    base.update(overrides)
    return SimpleNamespace(**base)


def seed_server(session):
    server = FtpServer(name="srv", host="127.0.0.1")
    session.add(server)
    session.commit()
    return server


def fake_remote(monkeypatch, names_by_call, tmp_path):
    """ftp_service를 대체: 항상 같은 내용의 파일을 '다운로드'한 것으로 처리."""
    calls = {"n": 0}

    def fake_list(server):
        result = names_by_call[min(calls["n"], len(names_by_call) - 1)]
        calls["n"] += 1
        return result

    def fake_download(server, name):
        dest = tmp_path / "dl" / str(server.id)
        dest.mkdir(parents=True, exist_ok=True)
        path = dest / Path(name).name
        path.write_bytes(SAMPLE_XML)
        return path, True

    monkeypatch.setattr(sched.ftp_service, "list_xml_files", fake_list)
    monkeypatch.setattr(sched.ftp_service, "download_file", fake_download)
    return fake_list


def test_poll_creates_xmlfile_rows(db_env, monkeypatch, tmp_path):
    server = seed_server(db_env.session)
    fake_remote(monkeypatch, [["/a.xml"]], tmp_path)

    sched.poll_all_servers()

    rows = db_env.session.query(XmlFile).all()
    assert [r.remote_name for r in rows] == ["/a.xml"]
    assert rows[0].content_hash and rows[0].local_path.endswith("a.xml")


def test_poll_unchanged_file_does_not_duplicate_rows(db_env, monkeypatch, tmp_path):
    server = seed_server(db_env.session)
    fake_remote(monkeypatch, [["/a.xml"], ["/a.xml"]], tmp_path)

    sched.poll_all_servers()
    first_count = db_env.session.query(XmlFile).count()
    sched.poll_all_servers()
    second_count = db_env.session.query(XmlFile).count()

    assert first_count == 1
    assert second_count == 1


def test_inactive_server_is_skipped(db_env, monkeypatch, tmp_path):
    server = seed_server(db_env.session)
    server.active = False
    db_env.session.commit()
    listed = []

    def fake_list(server):
        listed.append(server.name)
        return ["/x.xml"]

    def fake_download(server, name):
        raise AssertionError("비활성 서버는 다운로드하면 안 됩니다")

    monkeypatch.setattr(sched.ftp_service, "list_xml_files", fake_list)
    monkeypatch.setattr(sched.ftp_service, "download_file", fake_download)

    sched.poll_all_servers()
    assert listed == []
    assert db_env.session.query(XmlFile).count() == 0


def test_run_monitor_once_inserts_value_and_updates_last(db_env, tmp_path):
    from app.services.xml_service import parse_bytes, build_tree_json

    server = seed_server(db_env.session)
    local = tmp_path / "report.xml"
    local.write_bytes(SAMPLE_XML)
    db_env.session.add(
        XmlFile(
            server_id=server.id,
            remote_name="report.xml",
            local_path=str(local),
            size=len(SAMPLE_XML),
            content_hash="x" * 64,
            fetched_at=datetime.now(timezone.utc),
        )
    )
    monitor = MonitorItem(name="status", server_id=server.id, xpath="/root/status[1]")
    db_env.session.add(monitor)
    db_env.session.commit()

    value = sched.run_monitor_once(monitor)

    assert value == "UP"
    stored = db_env.session.query(CollectedValue).one()
    assert stored.value_text == "UP"
    assert stored.source_file == "report.xml"
    db_env.session.expire_all()
    refreshed = db_env.session.get(MonitorItem, monitor.id)
    assert refreshed.last_value == "UP"
    assert refreshed.last_checked_at is not None
    assert refreshed.id == monitor.id


def test_run_monitor_once_without_match_skips_storage(db_env, tmp_path):
    server = seed_server(db_env.session)
    local = tmp_path / "report.xml"
    local.write_bytes(SAMPLE_XML)
    db_env.session.add(
        XmlFile(server_id=server.id, remote_name="report.xml", local_path=str(local),
                size=10, content_hash="h", fetched_at=datetime.now(timezone.utc))
    )
    monitor = MonitorItem(name="none", server_id=server.id, xpath="/root/missing[1]")
    db_env.session.add(monitor)
    db_env.session.commit()

    value = sched.run_monitor_once(monitor)

    assert value is None
    assert db_env.session.query(CollectedValue).count() == 0
    db_env.session.expire_all()
    refreshed = db_env.session.get(MonitorItem, monitor.id)
    assert refreshed.last_checked_at is not None


def test_refresh_monitors_registers_only_enabled_jobs(db_env):
    scheduler = BackgroundScheduler(timezone="UTC")
    try:
        server = seed_server(db_env.session)
        db_env.session.add_all([
            MonitorItem(name="on", server_id=server.id, xpath="//a", interval_seconds=30),
            MonitorItem(name="off", server_id=server.id, xpath="//b", interval_seconds=30,
                        enabled=False),
        ])
        db_env.session.commit()

        sched.refresh_monitors(scheduler)

        job_ids = {job.id for job in scheduler.get_jobs()}
        assert job_ids == {f"{sched.MONITOR_JOB_PREFIX}1"}
    finally:
        if scheduler.running:
            scheduler.shutdown(wait=False)


def test_start_scheduler_registers_global_poll_and_shuts_down(db_env):
    started = sched.start_scheduler()
    try:
        assert started.get_job(sched.GLOBAL_POLL_JOB_ID) is not None
    finally:
        sched.shutdown_scheduler()
    assert sched._scheduler is None
