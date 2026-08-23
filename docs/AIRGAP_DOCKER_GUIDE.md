# Air-gap / Docker 가이드 — Python 3.12

> 인터넷이 차단된 사내망에서 `python:3.12` 이미지로 구동하기 위한 절차.

## 1. 외부(인터넷 가능) 환경에서 준비

### 1.1 소스 준비

```bash
git clone <repo-url> xmlviewer
cd xmlviewer
# frontend/assets는 이미 리포에 벤더링되어 있으므로 별도 다운로드 불필요
# 필요 시 Sneat 원본 확인: https://github.com/themeselection/sneat-html-admin-template-free
```

### 1.2 Python 의존성 오프라인 번들

`uv` 사용(권장):

```bash
cd backend
uv sync                              # .venv 생성 및 락
uv export --format requirements-txt -o requirements.txt
uv pip download -r requirements.txt -d /tmp/wheels
# 또는 pip 직접:
pip download -r requirements.txt -d /tmp/wheels
```

`/tmp/wheels`에 `fastapi`, `uvicorn[standard]`, `sqlalchemy`, `lxml`, `apscheduler`, `pydantic-settings`,
`pytest`, `httpx`, `pyftpdlib` 등의 `whl`이 모두 포함되어야 한다.

### 1.3 베이스 이미지 저장

```bash
docker pull python:3.12-slim
docker save python:3.12-slim -o python312-slim.tar
```

## 2. Air-gap 환경으로 반입

다음을 같은 경로 구조로 반입:

```
xmlviewer/                  # 전체 리포
/tmp/wheels/                # 1.2에서 생성한 whl 디렉터리
python312-slim.tar          # 1.3 베이스 이미지
```

## 3. Air-gap에서 이미지 빌드

`Dockerfile` (리포 루트에 생성):

```dockerfile
FROM python:3.12-slim

WORKDIR /app

# 시스템 의존 — lxml 빌드 시 필요할 수 있음(whl이면 불필요하지만 안전하게)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libxml2 libxslt1.1 && rm -rf /var/lib/apt/lists/*

# 오프라인 휠 먼저 복사
COPY wheels /tmp/wheels
RUN pip install --no-index --find-links=/tmp/wheels -r backend/requirements.txt \
    && rm -rf /tmp/wheels

# 앱 소스 복사
COPY . .

# SQLite DB 디렉터리
RUN mkdir -p backend/data/xml

EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--app-dir", "backend"]
```

`wheels`는 `xmlviewer/wheels/`로 배치하거나 `COPY` 경로를 조정:

```bash
# air-gap 호스트에서
docker load -i python312-slim.tar
mkdir -p xmlviewer/wheels && cp -r /tmp/wheels/* xmlviewer/wheels/
cp backend/requirements.txt xmlviewer/backend/requirements.txt  # 1.2에서 생성한 파일
docker build -t xmlviewer:airgap -f Dockerfile .
```

> `uv` 없이 `pip`만으로 구동하므로 `uv` 바이너리 자체는 이미지에 포함하지 않아도 된다. `uv sync`가 필요하면 `pip install uv`를 `wheels`에 포함시켜 빌드 스테이지에 추가.

## 4. 구동

```bash
# DB 영속화가 필요하면 호스트 볼륨 마운트
docker run -d --name xmlviewer \
  -p 8000:8000 \
  -v $(pwd)/data:/app/backend/data \
  -e POLL_INTERVAL_SECONDS=300 \
  xmlviewer:airgap

# 로그
docker logs -f xmlviewer
# 헬스체크
curl http://localhost:8000/api/health
```

브라우저에서 `http://<호스트>:8000/` 접속 — 4페이지 모두 Sneat 레이아웃으로 렌더.

### 4.1 데모 데이터(선택)

컨테이너 내부에서:

```bash
docker exec xmlviewer python -m scripts.seed_demo --app-dir backend
# 또는 호스트에서 직접 DB 시딩 후 볼륨으로 공유
```

`seed_demo.py`는 `127.0.0.1:2121`에 임시 FTP를 띄우므로, 실제 FTP 서버가 있다면 `FTP 설정` 페이지에서 직접 등록하는 것이 더 현실적이다.

## 5. 운영 시 유의

- ** workers=1 고정 **: `CMD`에 `--workers 1`을 유지. 다중 워커 시 APScheduler가 중복 폴링한다 — `backend/app/main.py:15` lifespan에서 `start_scheduler()`가 워커마다 실행되기 때문.
- ** DB 백업 **: `backend/data/app.db` 단일 파일 — 주기적으로 호스트 볼륨에서 백업.
- ** 환경 변수 **: `POLL_INTERVAL_SECONDS` 외에 `FTP` 서버별 `interval_seconds`는 DB(`monitor_items.interval_seconds`)에 저장 — API/뷰어 모달에서 수정.
- ** 로그 **: `uvicorn` + `scheduler` 로그는 `stdout` — `docker logs`로 수집, 중앙 로깅으로 포워딩 가능.
- ** 업그레이드 **: 새 버전 반입 시 `backend/data` 볼륨은 유지하고 이미지만 교체. 스키마 변경 시 `backend/data/app.db` 삭제 후 재기동하면 `create_all`로 재생성된다(운영 데이터 유실 — Alembic 도입 고려).

## 6. Air-gap에서 추가 개발

```bash
# 컨테이너 내부 쉘
docker exec -it xmlviewer bash
cd /app/backend
python -m pytest -q          # 42 passed 확인
# 코드 수정 후
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1 --reload
```

`docs/DEVELOPMENT_GUIDE.md`의 수정 절차를 따른다. 외부 라이브러리 추가 시 인터넷 가능 환경에서 `uv add <pkg>` → `uv export` → `pip download`로 `wheels`를 갱신해 재반입해야 한다.

## 7. 네트워크 정책

이 앱은 ** 아웃바운드가 FTP(기본 21)만 ** 필요하며, 그 외 외부 호출은 없다. `xml_service`는 `no_network=True`로 외부 DTD/엔티티 fetch를 차단한다 — `backend/app/services/xml_service.py:14`. 방화벽에서 FTP 서버 IP/포트만 허용하면 된다.
