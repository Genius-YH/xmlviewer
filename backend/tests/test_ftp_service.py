import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from pyftpdlib.authorizers import DummyAuthorizer
from pyftpdlib.handlers import FTPHandler
from pyftpdlib.servers import ThreadedFTPServer

from app.services import ftp_service
from app.services.ftp_service import FtpError

SAMPLE_XML = b"<?xml version='1.0' encoding='utf-8'?><root><status>OK</status><value>42</value></root>"


class FakeTLS:
    instances: list["FakeTLS"] = []

    def __init__(self) -> None:
        self.connected = None
        self.logged_in = None
        self.protected = False
        FakeTLS.instances.append(self)

    def connect(self, host, port, timeout=None):
        self.connected = (host, port)

    def login(self, username, password):
        self.logged_in = (username, password)

    def protect_p(self):
        self.protected = True


@pytest.fixture()
def ftp_env(tmp_path):
    home = tmp_path / "ftp_home"
    home.mkdir()
    (home / "report.xml").write_bytes(SAMPLE_XML)
    (home / "notes.txt").write_text("not xml")

    authorizer = DummyAuthorizer()
    authorizer.add_user("user", "pw", str(home), perm="elradfmwMT")
    handler = FTPHandler
    handler.authorizer = authorizer
    handler.banner = "test ready"

    server = ThreadedFTPServer(("127.0.0.1", 0), handler)
    port = server.socket.getsockname()[1]
    thread = threading.Thread(target=server.serve_forever, kwargs={"timeout": 0.1}, daemon=True)
    thread.start()

    yield SimpleNamespace(port=port, home=home, xml_dir=tmp_path / "local_xml")

    server.close_all()


def make_server(port, use_tls=False, username="user", password="pw"):
    return SimpleNamespace(
        id=1,
        host="127.0.0.1",
        port=port,
        username=username,
        password=password,
        use_tls=use_tls,
        remote_dir="/",
    )


def patch_local_dir(monkeypatch, base: Path):
    monkeypatch.setattr(ftp_service, "local_xml_dir", lambda sid: (base / str(sid)).mkdir(parents=True, exist_ok=True) or base / str(sid))


def test_list_xml_files_filters_non_xml(ftp_env):
    files = ftp_service.list_xml_files(make_server(ftp_env.port))
    assert len(files) == 1
    assert files[0].endswith("report.xml")


def test_download_success_writes_identical_bytes(ftp_env, monkeypatch):
    patch_local_dir(monkeypatch, ftp_env.xml_dir)
    dest, downloaded = ftp_service.download_file(make_server(ftp_env.port), "report.xml")
    assert downloaded is True
    assert Path(dest).read_bytes() == SAMPLE_XML
    assert str(dest).startswith(str(ftp_env.xml_dir))


def test_download_same_content_skips_rewrite(ftp_env, monkeypatch):
    patch_local_dir(monkeypatch, ftp_env.xml_dir)
    server = make_server(ftp_env.port)
    _, first = ftp_service.download_file(server, "report.xml")
    _, second = ftp_service.download_file(server, "report.xml")
    assert (first, second) == (True, False)


def test_connection_failure_raises_korean_error():
    unreachable = make_server(1, username="nobody")
    with pytest.raises(FtpError, match="FTP 연결 실패"):
        ftp_service.list_xml_files(unreachable)


def test_test_connection_reports_ok_and_fail(ftp_env):
    ok, message =ftp_service.test_connection(make_server(ftp_env.port))
    assert ok is True
    assert "연결 성공" in message

    bad, message =ftp_service.test_connection(
        make_server(ftp_env.port, username="user", password="wrong-password")
    )
    assert bad is False
    assert message


def test_tls_flag_routes_through_ftp_tls_with_protection(monkeypatch):
    FakeTLS.instances.clear()
    monkeypatch.setattr(ftp_service, "FTP_TLS", FakeTLS)
    conn = ftp_service._connect(make_server(21, use_tls=True))
    conn.quit() if hasattr(conn, "quit") else None

    fake = FakeTLS.instances[-1]
    assert fake.connected == ("127.0.0.1", 21)
    assert fake.logged_in == ("user", "pw")
    assert fake.protected is True
