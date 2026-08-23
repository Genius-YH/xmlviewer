# XML Monitor — FTP XML 뷰어 & XPath 모니터링

FTP 서버에서 XML 파일을 주기적으로 수집해 웹에서 트리 형태로 확인하고, 원하는 XPath 값을 주기 수집(모니터링)으로 등록해 대시보드와 차트로 추적하는 내부 도구입니다.

UI는 **Sneat Bootstrap 5** 무료 관리자 템플릿을 사용했습니다.

> **추가 문서**: Air-gap 수정용 상세 문서는 `docs/` 참조 — `ARCHITECTURE.md`(구조/데이터 흐름), `DEVELOPMENT_GUIDE.md`(수정 레시피/API 레퍼런스), `AIRGAP_DOCKER_GUIDE.md`(Python 3.12 Docker 오프라인 빌드)

## 스택

- Backend: Python 3.12+ / FastAPI / SQLAlchemy 2 + SQLite / lxml(XXE 방지) / APScheduler / `uv` 패키지 관리
- Frontend: Sneat HTML(Bootstrap 5) + Vanilla JS + ApexCharts(번들) — 빌드 단계 없음
- Tests: pytest + httpx TestClient + pyftpdlib(로컬 FTP 통합 테스트) + Playwright-core(선택)

## 빠른 시작

```bash
cd backend
uv sync
uv run uvicorn app.main:app --workers 1 --port 8000 --reload
# 브라우저: http://127.0.0.1:8000/
```

> **주의**: 스케줄러 중복 방지를 위해 **반드시 `--workers 1`** 로 실행하세요. 다중 워커 시 APScheduler가 중복 동작합니다.

### 환경 변수

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `POLL_INTERVAL_SECONDS` | `300` | 전역 FTP 폴링 주기(초) |

`.env` 파일 또는 셸 환경 변수로 지정할 수 있습니다 (`pydantic-settings`).

## 데모 시딩 (개발/QA 전용)

로컬에 임시 FTP 서버를 띄우고 샘플 데이터를 적재합니다:

```bash
cd backend
uv run python scripts/seed_demo.py
```

- `127.0.0.1:2121` 에 `demo/demo` 계정으로 FTP 서버 기동
- `report.xml` 수집 → `service-status`(`/server/status[1]`), `cpu`(`/server/metrics/cpu[1]`) 모니터 2건 자동 등록
- 과거 2시간치 시계열 5포인트 백데이트

서버 기동 후:
- **대시보드**(`/`) — 등록 항목 표 + 활성 토글 + 즉시 수집
- **XML 뷰어**(`/viewer.html`) — 서버/파일 선택 → 트리(노드 클릭 시 모니터링 등록 모달) ↔ Pretty Print
- **FTP 설정**(`/ftp-settings.html`) — 서버 CRUD + 연결 테스트
- **차트**(`/charts.html`) — 서버별 ApexCharts(최근 1h/6h/24h/7일)

## API 요약

| 메서드 | 경로 | 설명 |
|--------|------|------|
| `GET` | `/api/health` | 헬스체크 |
| `GET/POST` | `/api/servers` | 목록 / 생성 |
| `PATCH/DELETE` | `/api/servers/{id}` | 수정(비밀번호 `null`이면 유지) / 삭제(cascade) |
| `POST` | `/api/servers/{id}/test` | 연결 테스트 |
| `GET` | `/api/files?server_id=` | 파일 목록(수집 시각 내림차순) |
| `GET` | `/api/files/{id}/tree` | 트리 JSON |
| `GET` | `/api/files/{id}/raw` | Pretty-print 텍스트 |
| `GET` | `/api/files/{id}/xpath?expr=` | XPath 미리보기 |
| `GET/POST` | `/api/monitors` | 목록 / 생성 |
| `PATCH/DELETE` | `/api/monitors/{id}` | 수정 / 삭제 |
| `POST` | `/api/monitors/{id}/collect-now` | 수동 즉시 수집 |
| `GET` | `/api/monitors/{id}/values?limit=&hours=` | 시계열(시간 오름차순, 최근 N건) |
| `GET` | `/api/servers/{id}/monitors/values?hours=` | 서버 배치 시계열 `{monitors:[{id,name,xpath,points:[{t,value}]}]}` |

모든 시각은 **UTC 저장**, 표시는 브라우저 로컬 시간.

## 테스트

```bash
cd backend
uv run pytest -q
# 42 tests (ftp 6 + xml 9 + scheduler 7 + api 17 + smoke 3) — 1 warning(httpx deprecation)
```

프론트 수동 QA: `uvicorn` 기동 후 4페이지가 Sneat 레이아웃으로 렌더되는지 확인. `seed_demo.py` 실행 후 대시보드 표 2행, 뷰어 트리·모달, 차트 2개 렌더 확인.

## 프로젝트 구조

```
backend/
  app/
    api/            # servers, files, monitors 라우터
    services/       # ftp_service, xml_service, scheduler
    models.py       # FtpServer, XmlFile, MonitorItem, CollectedValue
    schemas.py      # Pydantic v2
    main.py         # FastAPI + lifespan + 정적 서빙
  tests/            # conftest + test_*
  scripts/seed_demo.py
  data/             # SQLite + 수집 XML (gitignore)
frontend/
  assets/           # Sneat 빌드 결과물
  js/               # app.js + 페이지별 로직
  index.html, viewer.html, ftp-settings.html, charts.html
```

## 스케줄러 동작

- 전역 폴링 잡: `POLL_INTERVAL_SECONDS`마다 active 서버 순회, `.xml`만 필터, 해시 비교로 변경 시에만 저장
- 모니터 잡: `enabled` 항목마다 `interval_seconds` 간격으로 해당 서버의 **최신 수집 파일**에 XPath 평가 → `CollectedValue` 적재

## 라이선스

- 앱 코드: 내부 도구 (별도 협의 없음)
- `frontend/assets` — [Sneat Free](https://github.com/themeselection/sneat-html-admin-template-free) 라이선스 준수 (ThemeSelection)
