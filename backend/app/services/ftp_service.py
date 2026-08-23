import hashlib
import io
from ftplib import FTP, FTP_TLS, all_errors
from pathlib import Path
from typing import Any

from app.database import DATA_DIR

READ_TIMEOUT_SECONDS = 15


class FtpError(Exception):
    """FTP 작업 실패. 메시지는 사용자에게 그대로 노출된다(한국어 포함)."""


def _connect(server: Any) -> FTP:
    try:
        client: FTP = FTP_TLS() if server.use_tls else FTP()
        client.connect(server.host, server.port, timeout=READ_TIMEOUT_SECONDS)
        client.login(server.username or "anonymous", server.password or "")
        if isinstance(client, FTP_TLS):
            client.protect_p()
        return client
    except Exception as exc:  # ftplib 오류와 소켓 오류를 모두 사용자 메시지로 래핑
        raise FtpError(f"FTP 연결 실패: {server.host}:{server.port} - {exc}") from exc


def _quit(client: FTP) -> None:
    try:
        client.quit()
    except all_errors:
        pass


def local_xml_dir(server_id: int) -> Path:
    path = DATA_DIR / "xml" / str(server_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _remote_path(remote_dir: str, remote_name: str) -> str:
    if remote_dir and remote_name.startswith(remote_dir):
        return remote_name
    return f"{remote_dir.rstrip('/')}/{remote_name}"


def list_xml_files(server: Any) -> list[str]:
    """원격 디렉토리에서 .xml 파일명만 반환."""
    conn = _connect(server)
    try:
        names = conn.nlst(server.remote_dir or ".")
    except all_errors as exc:
        raise FtpError(f"디렉토리 조회 실패: {exc}") from exc
    finally:
        _quit(conn)

    files = []
    for name in names:
        basename = name.rsplit("/", 1)[-1]
        if not basename or basename in (".", ".."):
            continue
        if basename.lower().endswith(".xml"):
            files.append(name)
    return sorted(files)


def download_file(server: Any, remote_name: str) -> tuple[Path, bool]:
    """원격 XML을 로컬로 저장. 내용 해시가 동일하면 스킵.

    Returns:
        (로컬 경로, 실제 다운로드 여부)
    """
    conn = _connect(server)
    try:
        buffer = io.BytesIO()
        conn.retrbinary(f"RETR {_remote_path(server.remote_dir, remote_name)}", buffer.write)
    except all_errors as exc:
        raise FtpError(f"다운로드 실패({remote_name}): {exc}") from exc
    finally:
        _quit(conn)

    data = buffer.getvalue()
    digest = hashlib.sha256(data).hexdigest()

    dest = local_xml_dir(server.id) / Path(remote_name).name
    if dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest() == digest:
        return dest, False

    dest.write_bytes(data)
    return dest, True


def test_connection(server: Any) -> tuple[bool, str]:
    try:
        conn = _connect(server)
    except FtpError as exc:
        return False, str(exc)
    _quit(conn)
    tls = " (FTPS)" if server.use_tls else ""
    return True, f"연결 성공{tls}: {server.host}:{server.port}"
