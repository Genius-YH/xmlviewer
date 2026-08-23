from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import XmlFile
from app.schemas import FileOut, TreeNode
from app.services import xml_service
from app.services.xml_service import XmlServiceError

router = APIRouter(prefix="/api/files", tags=["files"])


def get_file_or_404(file_id: int, db: Session) -> XmlFile:
    row = db.get(XmlFile, file_id)
    if row is None:
        raise HTTPException(status_code=404, detail="파일을 찾을 수 없습니다")
    return row


@router.get("", response_model=list[FileOut])
def list_files(server_id: int = Query(...), db: Session = Depends(get_db)):
    return (
        db.query(XmlFile)
        .filter_by(server_id=server_id)
        .order_by(XmlFile.fetched_at.desc())
        .all()
    )


@router.get("/{file_id}/tree", response_model=TreeNode)
def file_tree(file_id: int, db: Session = Depends(get_db)):
    row = get_file_or_404(file_id, db)
    try:
        root = xml_service.parse_bytes(Path(row.local_path).read_bytes())
        return xml_service.build_tree_json(root)
    except (XmlServiceError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{file_id}/raw", response_class=Response)
def file_raw(file_id: int, db: Session = Depends(get_db)):
    row = get_file_or_404(file_id, db)
    try:
        text = xml_service.pretty_print(Path(row.local_path).read_bytes())
    except (XmlServiceError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(content=text, media_type="text/plain; charset=utf-8")


@router.get("/{file_id}/xpath")
def file_xpath_preview(
    file_id: int, expr: str = Query(min_length=1), db: Session = Depends(get_db)
):
    row = get_file_or_404(file_id, db)
    try:
        values = xml_service.evaluate_xpath(Path(row.local_path), expr)
    except XmlServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"values": values}
