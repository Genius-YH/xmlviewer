# Architecture — XML Monitor

> 사내 Air-gap 환경에서 추가 개발을 위한 구조 문서. 모든 경로는 리포지터리 루트(`/`) 기준.

## 1. 전체 구조

```
┌─────────────┐      FTPS/FTP       ┌──────────────┐
│  외부 FTP    │ ────────────────▶ │  FTP 수집기   │
│  서버들      │   polling(300s)    │  ftp_service  │
└─────────────┘                    └──────┬───────┘
                                          │ download → backend/data/xml/<server_id>/
                                          ▼
                                   ┌──────────────┐
                                   │   SQLite     │  tables: ftp_servers, xml_files,
                                   │  app.db      │          monitor_items, collected_values
                                   └──────┬───────┘
                                          │
                    ┌─────────────────────┼─────────────────────┐
                    │                     │                     │
              ┌─────┴─────┐        ┌──────┴──────┐       ┌──────┴──────┐
              │ XML 뷰어  │        │  스케줄러   │       │  REST API   │
              │ xml_service│       │ scheduler   │       │  FastAPI    │
              │ lxml 파싱 │        │ APScheduler │       │  /api/*     │
              └─────┬─────┘        └──────┬──────┘       └──────┬──────┘
                    │                     │                     │
                    └─────────────────────┼─────────────────────┘
                                          ▼
                                   ┌──────────────┐
                                   │  Frontend    │  Sneat Bootstrap 5
                                   │  4 pages     │  Vanilla JS + ApexCharts
                                   └──────────────┘
```

**데이터 흐름**
1. `poll_all_servers()`가 `active`한 `FtpServer`마다 `list_xml_files()` → `.xml`만 필터 → `download_file()`로 `backend/data/xml/<id>/`에 저장. 내용 `sha256`이 동일하면 스킵.
2. 사용자가 `FTP 설정` 페이지에서 서버를 등록/수정 → `FtpServer` row 생성.
3. `XML 뷰어`에서 서버→파일 선택 → `GET /api/files/{id}/tree`가 `xml_service.build_tree_json()`으로 트리를, `GET /raw`가 pretty-print를 반환.
4. 트리 노드는 `details/summary`로 접기/펼치기, 우측 **등록** 버튼 클릭 → 인덱스 없는 절대 XPath(`xml_service.absolute_xpath()` — `/server/metrics/cpu` 형식, 모든 해당 노드 선택) → 모달에서 `POST /api/monitors`로 `MonitorItem` 등록. (특정 n번째가 아닌 해당 노드에 속한 모든 Unit/Block을 수집)
5. `scheduler`가 `MonitorItem`마다 `interval_seconds` 간격으로 최신 `XmlFile`에 `evaluate_xpath()` → 모든 매칭값을 각각 `CollectedValue`로 적재 + `last_value` 갱신(단일이면 값, 복수면 JSON 배열).
6. `대시보드`는 `GET /api/monitors` 표, `차트`는 `GET /api/servers/{id}/monitors/values` 배치 시계열을 ApexCharts로 렌더.

## 2. 기술 스택

| 레이어 | 기술 | 버전/비고 |
|--------|------|-----------|
| Backend | Python 3.12+, FastAPI, SQLAlchemy 2, SQLite | `backend/pyproject.toml:4` `requires-python = ">=3.12"` |
| XML | lxml | `resolve_entities=False`, `no_network=True`로 XXE 차단 — `backend/app/services/xml_service.py:14` |
| FTP | ftplib `FTP` / `FTP_TLS` | 표준 라이브러리, `use_tls` 플래그로 분기 — `backend/app/services/ftp_service.py:11` |
| 스케줄러 | APScheduler `BackgroundScheduler` | `interval` 트리거, `UTC` 타임존 — `backend/app/services/scheduler.py:60` |
| Frontend | Sneat `sneat-html-admin-template-free` (Bootstrap 5) | `frontend/assets/`에 벤더링됨, 빌드 단계 없음 |
| 차트 | ApexCharts | Sneat 번들 `frontend/assets/vendor/libs/apex-charts/` |
| 빌드 | `uv` | `uv sync`, `uv run` |

## 3. DB 스키마

모든 시각은 **UTC**(`datetime.now(timezone.utc)`) 저장, 표시는 브라우저 로컬 `toLocaleString()`.

```sql
ftp_servers                  -- backend/app/models.py:14
  id PK, name UNIQUE(100), host(255), port, username, password, use_tls, remote_dir(500), active, created_at

xml_files                    -- backend/app/models.py:35
  id PK, server_id FK→ftp_servers ON DELETE CASCADE,
  remote_name(500), local_path(1000), size, content_hash(64), fetched_at
  UNIQUE(server_id, remote_name)

monitor_items                -- backend/app/models.py:53
  id PK, name(200), server_id FK CASCADE, xpath TEXT, interval_seconds, enabled,
  last_value TEXT, last_checked_at, created_at
  -- enabled=true인 항목만 scheduler에 IntervalJob으로 등록

collected_values             -- backend/app/models.py:75
  id PK, monitor_id FK CASCADE, value_text TEXT, source_file(500), collected_at
  -- monitor_id + 시간으로 시계열 조회
```

**Cascade**: `FtpServer` 삭제 시 `XmlFile`·`MonitorItem`·`CollectedValue` 전부 삭제 — `relationship(cascade="all, delete-orphan")` + `ForeignKey(ondelete="CASCADE")`.

## 4. 모듈 맵

```
backend/
  app/
    main.py:15          lifespan(init_db + start_scheduler), 4 페이지 라우트 + /assets /js StaticFiles 마운트
    database.py:1       DATA_DIR=backend/data, engine=sqlite:///backend/data/app.db, SessionLocal, init_db(), get_db()
    config.py:6         Settings(poll_interval_seconds=300, env=.env), get_settings()
    models.py:1         Base + 4 테이블
    schemas.py:1        Pydantic v2 — ServerCreate/Update/Out, FileOut, TreeNode(재귀), MonitorCreate/Out, ValueOut, SeriesPoint/MonitorSeries
    services/
      ftp_service.py:1  FtpError, _connect(), local_xml_dir(), list_xml_files(), download_file()->(Path,bool), test_connection()->(bool,str)
      xml_service.py:1  XmlServiceError, _safe_parser(), parse_bytes(), absolute_xpath() — 인덱스 없이 전체 선택, build_tree_json(), pretty_print(), evaluate_xpath()
      scheduler.py:1    poll_all_servers(), run_monitor_once()->str|None — 모든 매칭값을 각각 CollectedValue로 저장, refresh_monitors(), start_scheduler(), shutdown_scheduler()
    api/
      servers.py:1      GET /api/servers, POST, PATCH(비밀번호 null이면 유지), DELETE(cascade), POST /test
      files.py:1        GET /?server_id=, GET /{id}/tree, GET /{id}/raw, GET /{id}/xpath?expr=
      monitors.py:1     GET/POST /api/monitors, PATCH/DELETE, POST /{id}/collect-now, GET /{id}/values, GET /api/servers/{id}/monitors/values
  tests/
    conftest.py:1       db_env fixture — tmp_path에 격리 SQLite로 database 모듈 monkeypatch
    test_smoke.py       앱 import + DB 4테이블 생성 + /api/health
    test_ftp_service.py pyftpdlib 로컬 FTP로 실제 connect/list/download/skip/TLS 분기 검증
    test_xml_service.py 파싱·트리·XPath·pretty·XXE(내부/외부)·오류·스칼라 count() 검증
    test_scheduler.py   poll/skip/inactive/모니터 1회/미매칭 skip/잡 레지스트리/라이프사이클
    test_api.py         TestClient 17케이스 — CRUD cascade, 비밀번호 null 유지, 파일 정렬, tree/raw/xpath, collect-now, 배치 시계열
  scripts/seed_demo.py  로컬 FTP 2121 시딩 — FtpServer + XmlFile + MonitorItem 2건 + 과거 5포인트
frontend/
  assets/               Sneat 빌드 결과물 — vendor/css/core.css, vendor/js/*, vendor/libs/apex-charts, css/demo.css, js/config.js·main.js
    js/
     app.js:1            api(path,options) fetch 헬퍼(JSON/204), escapeHtml, showToast(Bootstrap toast), fmtTime, setActiveNav
     dashboard.js:1      loadDashboard() — GET monitors/servers 병렬 → 표 렌더 → 토글 PATCH/수집 POST/삭제
     viewer.js:1         loadServers→loadFiles→loadFileDetail(tree/raw), renderTree(큰 트리 8:4 레이아웃, details/summary 펼치기/접기 + 노드 옆 작은 등록 버튼, hover 하이라이트), openRegisterModal→POST monitors
     ftp-settings.js:1   loadServers→테이블, 모달 CRUD, test_connection POST → 토스트
     charts.js:1         loadServers→GET batch series→ApexCharts line(시간 x축, 값 y축, 비수치는 1로 대체)
  index.html            대시보드 — monitors-tbody 표
  viewer.html           뷰어 — server-select/file-select/tree-container/raw-view/registerModal
  ftp-settings.html     설정 — servers-table/serverModal
  charts.html           차트 — chart-server/range-select/charts-container
```

## 5. 스케줄러 상세

- **전역 폴링**: `IntervalTrigger(seconds = Settings.poll_interval_seconds)` — `register_global_poll()` — `next_run_time = now()`로 즉시 1회 실행 — `backend/app/services/scheduler.py:90`
- **모니터 잡**: `refresh_monitors()`가 `enabled` 항목마다 `IntervalTrigger(seconds = max(interval_seconds,1))`로 `monitor-{id}` 등록. CRUD 후 `_maybe_refresh_jobs()`(monitors API)가 재등록. `lifespan`에서 `start_scheduler()` → 두 종류 모두 등록, `shutdown_scheduler()`에서 정리.
- **중복 방지**: `uvicorn --workers 1` 필수. 다중 워커 시 각 워커가 별도 스케줄러를 띄워 중복 폴링/수집 발생.
