"""데모 시딩: 로컬 FTP 서버 기동 + 샘플 XML 수집 + 모니터 등록 (개발/QA 전용)."""

import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pyftpdlib.authorizers import DummyAuthorizer
from pyftpdlib.handlers import FTPHandler
from pyftpdlib.servers import ThreadedFTPServer

from app.database import SessionLocal, init_db
from app.models import CollectedValue, FtpServer, MonitorItem
from app.services import scheduler as sched

DEMO_DIR = Path(__file__).resolve().parent.parent / "data" / "demo_ftp"
DEMO_PORT = 2121

SAMPLE_XML = b"""<?xml version='1.0' encoding='utf-8'?>
<server>
  <meta id="1" region="kr"/>
  <status>UP</status>
  <metrics>
    <cpu>23.4</cpu>
    <mem>61.2</mem>
  </metrics>
</server>"""


def start_ftp():
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    (DEMO_DIR / "report.xml").write_bytes(SAMPLE_XML)

    authorizer = DummyAuthorizer()
    authorizer.add_user("demo", "demo", str(DEMO_DIR), perm="elradfmwMT")
    handler = FTPHandler
    handler.authorizer = authorizer
    server = ThreadedFTPServer(("127.0.0.1", DEMO_PORT), handler)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"timeout": 0.1}, daemon=True
    )
    thread.start()
    return server


def main() -> None:
    init_db()
    ftp = start_ftp()

    session = SessionLocal()
    try:
        row = session.query(FtpServer).filter_by(name="demo").one_or_none()
        if row is None:
            row = FtpServer(
                name="demo",
                host="127.0.0.1",
                port=DEMO_PORT,
                username="demo",
                password="demo",
                remote_dir="/",
            )
            session.add(row)
            session.commit()
            print("서버 등록: demo")

        sched.poll_all_servers()
        print("폴링 완료")

        monitors = {}
        for name, xpath in [
            ("service-status", "/server/status[1]"),
            ("cpu", "/server/metrics/cpu[1]"),
        ]:
            monitor = session.query(MonitorItem).filter_by(name=name).one_or_none()
            if monitor is None:
                monitor = MonitorItem(
                    name=name, server_id=row.id, xpath=xpath, interval_seconds=60
                )
                session.add(monitor)
                session.commit()
                print(f"모니터 등록: {name}")
            monitors[name] = monitor

        for minutes_ago in (120, 90, 60, 30, 5):
            for monitor in monitors.values():
                value = sched.run_monitor_once(monitor)
                if value is None:
                    continue
                latest = (
                    session.query(CollectedValue)
                    .filter_by(monitor_id=monitor.id)
                    .order_by(CollectedValue.id.desc())
                    .first()
                )
                latest.collected_at = datetime.now(timezone.utc) - timedelta(
                    minutes=minutes_ago
                )
                session.commit()
        print("시계열 시딩 완료")
        print("READY: FTP 데모는 스크립트 종료와 함께 중단됩니다(폴링은 로컬 파일 사용).")
    finally:
        session.close()
        ftp.close_all()


if __name__ == "__main__":
    main()
