from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import FtpServer
from app.schemas import ConnectionTestResult, ServerCreate, ServerOut, ServerUpdate
from app.services import ftp_service

router = APIRouter(prefix="/api/servers", tags=["servers"])


def get_server_or_404(server_id: int, db: Session) -> FtpServer:
    server = db.get(FtpServer, server_id)
    if server is None:
        raise HTTPException(status_code=404, detail="서버를 찾을 수 없습니다")
    return server


@router.get("", response_model=list[ServerOut])
def list_servers(db: Session = Depends(get_db)):
    return db.query(FtpServer).order_by(FtpServer.id).all()


@router.post("", response_model=ServerOut, status_code=201)
def create_server(payload: ServerCreate, db: Session = Depends(get_db)):
    duplicate = db.query(FtpServer).filter_by(name=payload.name).first()
    if duplicate is not None:
        raise HTTPException(status_code=400, detail="이미 존재하는 서버 이름입니다")
    server = FtpServer(**payload.model_dump())
    db.add(server)
    db.commit()
    db.refresh(server)
    return server


@router.patch("/{server_id}", response_model=ServerOut)
def update_server(
    server_id: int, payload: ServerUpdate, db: Session = Depends(get_db)
):
    server = get_server_or_404(server_id, db)
    data = payload.model_dump(exclude_unset=True)
    if data.get("password") is None:
        # password가 null/누락이면 기존 값을 유지한다
        data.pop("password", None)
    for field, value in data.items():
        setattr(server, field, value)
    db.commit()
    db.refresh(server)
    return server


@router.delete("/{server_id}", status_code=204)
def delete_server(server_id: int, db: Session = Depends(get_db)):
    server = get_server_or_404(server_id, db)
    db.delete(server)
    db.commit()


@router.post("/{server_id}/test", response_model=ConnectionTestResult)
def test_server_connection(server_id: int, db: Session = Depends(get_db)):
    server = get_server_or_404(server_id, db)
    ok, message = ftp_service.test_connection(server)
    return ConnectionTestResult(ok=ok, message=message)
