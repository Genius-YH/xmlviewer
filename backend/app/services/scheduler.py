import logging
from datetime import datetime, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from pathlib import Path

from app.config import get_settings
from app.services import ftp_service, xml_service
from app.services.xml_service import XmlServiceError

logger = logging.getLogger(__name__)

MONITOR_JOB_PREFIX = "monitor-"
GLOBAL_POLL_JOB_ID = "global-poll"

_scheduler: BackgroundScheduler | None = None


def poll_all_servers() -> None:
    """전역 폴링 잡: active 서버의 .xml 파일을 수집해 XmlFile 테이블에 반영."""
    from app.database import SessionLocal
    from app.models import FtpServer, XmlFile

    session = SessionLocal()
    try:
        servers = session.query(FtpServer).filter(FtpServer.active.is_(True)).all()
        for server in servers:
            try:
                remote_names = ftp_service.list_xml_files(server)
            except ftp_service.FtpError as exc:
                logger.warning("폴링 실패(server=%s): %s", server.name, exc)
                continue
            existing = {f.remote_name: f for f in server.files}
            for name in remote_names:
                try:
                    dest, downloaded = ftp_service.download_file(server, name)
                except ftp_service.FtpError as exc:
                    logger.warning("다운로드 실패(server=%s, %s): %s", server.name, name, exc)
                    continue
                row = existing.get(name)
                if downloaded or row is None:
                    if row is None:
                        row = XmlFile(server_id=server.id, remote_name=name)
                        session.add(row)
                    row.local_path = str(dest)
                    row.size = dest.stat().st_size
                    row.content_hash = _file_hash(dest)
                    row.fetched_at = datetime.now(timezone.utc)
        session.commit()
        logger.info("폴링 완료: %s개 서버 확인", len(servers))
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _file_hash(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_monitor_once(monitor) -> str | None:
    """모니터 1회 평가: 최신 파일에서 XPath 추출 → CollectedValue 적재.

    매칭 결과가 없으면 저장하지 않고 None 반환(last_checked_at만 갱신).
    """
    from app.database import SessionLocal
    from app.models import CollectedValue, MonitorItem, XmlFile

    session = SessionLocal()
    try:
        monitor = session.merge(monitor)
        source = (
            session.query(XmlFile)
            .filter_by(server_id=monitor.server_id)
            .order_by(XmlFile.fetched_at.desc())
            .first()
        )
        if source is None:
            logger.info("수집 대상 파일 없음(monitor=%s)", monitor.name)
            monitor.last_checked_at = datetime.now(timezone.utc)
            session.commit()
            return None

        try:
            matches = xml_service.evaluate_xpath(Path(source.local_path), monitor.xpath)
        except XmlServiceError as exc:
            logger.warning("XPath 평가 실패(monitor=%s): %s", monitor.name, exc)
            monitor.last_checked_at = datetime.now(timezone.utc)
            session.commit()
            return None

        monitor.last_checked_at = datetime.now(timezone.utc)
        if not matches:
            logger.info("매칭 값 없음(monitor=%s, xpath=%s)", monitor.name, monitor.xpath)
            session.commit()
            return None

        import json

        for value in matches:
            session.add(
                CollectedValue(
                    monitor_id=monitor.id,
                    value_text=value,
                    source_file=source.remote_name,
                )
            )
        # 전체 수집을 반영: 단일이면 값 그대로, 복수면 JSON 배열로 저장해 Unit/Block 전체 확인 가능
        monitor.last_value = matches[0] if len(matches) == 1 else json.dumps(matches, ensure_ascii=False)
        session.commit()
        return monitor.last_value
    finally:
        session.close()


def register_global_poll(scheduler: BackgroundScheduler) -> None:
    interval = get_settings().poll_interval_seconds
    scheduler.add_job(
        poll_all_servers,
        trigger=IntervalTrigger(seconds=interval),
        id=GLOBAL_POLL_JOB_ID,
        replace_existing=True,
        next_run_time=datetime.now(timezone.utc),
    )


def refresh_monitors(scheduler: BackgroundScheduler | None = None) -> None:
    """enabled 모니터 항목의 개별 수집 잡을 (재)등록."""
    target = scheduler if scheduler is not None else _scheduler
    if target is None:
        raise RuntimeError("스케줄러가 아직 시작되지 않았습니다")

    from app.database import SessionLocal
    from app.models import MonitorItem

    existing = {
        job.id.removeprefix(MONITOR_JOB_PREFIX)
        for job in target.get_jobs()
        if str(job.id).startswith(MONITOR_JOB_PREFIX)
    }
    for monitor_id in existing:
        target.remove_job(f"{MONITOR_JOB_PREFIX}{monitor_id}")

    session = SessionLocal()
    try:
        monitors = session.query(MonitorItem).filter(MonitorItem.enabled.is_(True)).all()
        for monitor in monitors:
            target.add_job(
                _collect_for_monitor,
                trigger=IntervalTrigger(seconds=max(int(monitor.interval_seconds), 1)),
                args=[monitor.id],
                id=f"{MONITOR_JOB_PREFIX}{monitor.id}",
                replace_existing=True,
            )
    finally:
        session.close()


def _collect_for_monitor(monitor_id: int) -> None:
    from app.database import SessionLocal
    from app.models import MonitorItem

    session = SessionLocal()
    try:
        monitor = session.get(MonitorItem, monitor_id)
        if monitor is None:
            return
    finally:
        session.close()
    run_monitor_once(monitor)


def start_scheduler() -> BackgroundScheduler:
    global _scheduler
    if _scheduler is not None:
        return _scheduler
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.start()
    register_global_poll(scheduler)
    refresh_monitors(scheduler)
    _scheduler = scheduler
    logger.info("스케줄러 시작 (poll=%ss)", get_settings().poll_interval_seconds)
    return scheduler


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
