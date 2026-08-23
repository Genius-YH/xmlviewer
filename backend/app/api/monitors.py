from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import CollectedValue, FtpServer, MonitorItem
from app.schemas import (
    CollectNowResult,
    MonitorCreate,
    MonitorOut,
    MonitorSeries,
    MonitorUpdate,
    SeriesPoint,
    ServerSeriesBatch,
    ValueOut,
)
from app.services import scheduler as scheduler_service

router = APIRouter(prefix="/api/monitors", tags=["monitors"])
server_series_router = APIRouter(prefix="/api/servers", tags=["monitors"])


def _maybe_refresh_jobs() -> None:
    """스케줄러가 살아있을 때만 잡 레지스트리를 갱신(테스트/부팅 전 무시)."""
    try:
        scheduler_service.refresh_monitors()
    except RuntimeError:
        pass


def get_monitor_or_404(monitor_id: int, db: Session) -> MonitorItem:
    monitor = db.get(MonitorItem, monitor_id)
    if monitor is None:
        raise HTTPException(status_code=404, detail="모니터 항목을 찾을 수 없습니다")
    return monitor


@router.get("", response_model=list[MonitorOut])
def list_monitors(db: Session = Depends(get_db)):
    return db.query(MonitorItem).order_by(MonitorItem.id).all()


@router.post("", response_model=MonitorOut, status_code=201)
def create_monitor(payload: MonitorCreate, db: Session = Depends(get_db)):
    if db.get(FtpServer, payload.server_id) is None:
        raise HTTPException(status_code=400, detail="존재하지 않는 서버입니다")
    monitor = MonitorItem(**payload.model_dump())
    db.add(monitor)
    db.commit()
    db.refresh(monitor)
    _maybe_refresh_jobs()
    return monitor


@router.patch("/{monitor_id}", response_model=MonitorOut)
def update_monitor(
    monitor_id: int, payload: MonitorUpdate, db: Session = Depends(get_db)
):
    monitor = get_monitor_or_404(monitor_id, db)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(monitor, field, value)
    db.commit()
    db.refresh(monitor)
    _maybe_refresh_jobs()
    return monitor


@router.delete("/{monitor_id}", status_code=204)
def delete_monitor(monitor_id: int, db: Session = Depends(get_db)):
    monitor = get_monitor_or_404(monitor_id, db)
    db.delete(monitor)
    db.commit()
    _maybe_refresh_jobs()


@router.post("/{monitor_id}/collect-now", response_model=CollectNowResult)
def collect_now(monitor_id: int, db: Session = Depends(get_db)):
    get_monitor_or_404(monitor_id, db)
    value = scheduler_service.run_monitor_once(db.get(MonitorItem, monitor_id))
    return CollectNowResult(value=value)


@router.get("/{monitor_id}/values", response_model=list[ValueOut])
def monitor_values(
    monitor_id: int,
    limit: int = Query(default=100, ge=1, le=10000),
    hours: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db),
):
    get_monitor_or_404(monitor_id, db)
    query = db.query(CollectedValue).filter_by(monitor_id=monitor_id)
    if hours is not None:
        since = datetime.now(timezone.utc) - timedelta(hours=hours)
        query = query.filter(CollectedValue.collected_at >= since)
    rows = query.order_by(CollectedValue.collected_at.desc()).limit(limit).all()
    return list(reversed(rows))


@server_series_router.get("/{server_id}/monitors/values", response_model=ServerSeriesBatch)
def server_monitor_series(
    server_id: int,
    hours: int = Query(default=24, ge=1),
    db: Session = Depends(get_db),
):
    if db.get(FtpServer, server_id) is None:
        raise HTTPException(status_code=404, detail="서버를 찾을 수 없습니다")
    since = datetime.now(timezone.utc) - timedelta(hours=hours)

    monitors = db.query(MonitorItem).filter_by(server_id=server_id).order_by(MonitorItem.id).all()
    series = []
    for monitor in monitors:
        values = (
            db.query(CollectedValue)
            .filter(
                CollectedValue.monitor_id == monitor.id,
                CollectedValue.collected_at >= since,
            )
            .order_by(CollectedValue.collected_at.asc())
            .all()
        )
        series.append(
            MonitorSeries(
                id=monitor.id,
                name=monitor.name,
                xpath=monitor.xpath,
                points=[
                    SeriesPoint(t=v.collected_at, value=v.value_text) for v in values
                ],
            )
        )
    return ServerSeriesBatch(monitors=series)
