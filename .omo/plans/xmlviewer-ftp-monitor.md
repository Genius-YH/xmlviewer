# xmlviewer-ftp-monitor - Work Plan

## TL;DR (For humans)
<!-- Fill this LAST, after the detailed plan below is written, so it summarizes the REAL plan. -->
<!-- Plain English for a non-engineer: NO file paths, NO todo numbers, NO wave/agent/tool names. -->

**What you'll get:** FTP 서버에서 XML 파일을 자동 수집해 웹에서 트리 형태로 쉽게 볼 수 있는 내부용 모니터링 도구. 설정 페이지에서 FTP 서버를 등록할 수 있고, 뷰어에서 원하는 값을 클릭해 주기적 수집(모니터링)으로 등록하면 대시보드 표와 서버별 차트로 확인할 수 있습니다.

**Why this approach:** FastAPI+SQLite는 FTP 수집·스케줄링·XPath 파싱을 표준 라이브러리 수준에서 처리해 가장 유지보수가 간단하고, UI는 요청하신 Sneat(Bootstrap 5 무료 관리자 템플릿)을 빌드 없이 그대로 얹어 프론트엔드 복잡도를 제거했습니다.

**What it will NOT do:** 로그인/권한 기능 없음 · SFTP 미지원(FTP+FTPS만) · 실시간 푸시 없음(주기 폴링) · XML 편집/업로드 불가(읽기 전용)

**Effort:** Medium
**Risk:** Low-Medium - Sneat 리포 에셋 구조 변동 가능성(실행 시 실측으로 흡수), 외부 FTP 환경별 차이
**Decisions to sanity-check:** UI를 Sneat HTML판(vanilla JS)으로 확정(React판은 유료 PRO) · 비밀번호 DB 평문 저장(내부 도구 가정 — 원거리 시 암호화 논의) · 수집값은 변경 여부와 무관 항상 적재

Your next move: 계획 승인 후 "start work"로 실행 시작 (또는 고정밀 리뷰 먼저). Full execution detail follows below.

---

> TL;DR (machine): Medium effort, low-medium risk; FastAPI+SQLite backend (FTP/FTPS poller, XXE-safe lxml viewer API, APScheduler per-monitor XPath collector) + Sneat Bootstrap-5 static frontend (viewer/settings/dashboard/charts); 10 todos / 4 waves; pytest + Playwright QA.

## Scope
### Must have
- **Backend** (`backend/`, Python 3.12+, FastAPI + SQLAlchemy 2.x + SQLite `backend/data/app.db`, uv 관리):
  - Models (`backend/app/models.py`): `FtpServer`(name, host, port=21, username, password, use_tls: bool, remote_dir, active, timestamps), `XmlFile`(server_id FK, remote_name, local_path, size, content_hash, fetched_at), `MonitorItem`(name, server_id FK, xpath, interval_seconds, enabled, last_value, last_checked_at), `CollectedValue`(monitor_id FK, value_text, source_file, collected_at). 모든 datetime은 **UTC 저장**(표시는 브라우저 로컬). FtpServer 삭제 시 해당 서버의 XmlFile·MonitorItem·CollectedValue **전부 cascade 삭제**
  - FTP 서비스 (`backend/app/services/ftp_service.py`): ftplib 기반 connect/list(.xml 필터)/download/test_connection. `use_tls=True` → `FTP_TLS`. 로컬 저장 `backend/data/xml/<server_id>/<remote_name>`
  - XML 서비스 (`backend/app/services/xml_service.py`): lxml 파싱 — **XXE 방지 파서**(resolve_entities=False, no_network=True, load_dtd=False). 트리 JSON 생성(태그명·속성·텍스트·children·절대 XPath), pretty-print, XPath 문자열 평가 → 값 리스트
  - 스케줄러 (`backend/app/services/scheduler.py`): APScheduler BackgroundScheduler. (a) 전역 폴링 잡: 각 active 서버의 원격 디렉토리를 주기 조회, 신규/변경 파일(size+hash 비교) 다운로드 (b) 모니터링 잡: enabled MonitorItem마다 interval_seconds 간격으로 해당 서버의 **최신 수집 파일**에 XPath 평가 → CollectedValue 저장. 앱 시작 시 등록, 종료 시 shutdown
  - REST API (`backend/app/api/`): `/api/servers` CRUD + `POST /api/servers/{id}/test`(연결 테스트) · `/api/files?server_id=` 목록, `/api/files/{id}/tree`, `/api/files/{id}/raw`(pretty text), `GET /api/files/{id}/xpath?expr=`(뷰어 실시간 미리보기용) · `/api/monitors` CRUD + enable 토글, `POST /api/monitors/{id}/collect-now`(대시보드 수동 즉시수집 — 1회 평가→저장), `/api/monitors/{id}/values?limit=&hours=` · `/api/servers/{id}/monitors/values`(차트 배치 — 응답 shape: `{monitors: [{id, name, xpath, points: [{t: ISO8601, value: string}]}]}`). 서버 PATCH에서 password 필드가 null/누락이면 기존 값 유지. 모든 라우트 response_model 명시
- **Frontend** (`frontend/`, Sneat HTML 무료 에디션 기반 — Bootstrap 5 + vanilla JS, 빌드 단계 없음):
  - 출처: `github.com/themeselection/sneat-html-admin-template-free` 클론/다운로드 후 필요 에셋(css/js/vendor/images)만 `frontend/assets/`로 이전. **실행 시작 시 리포 가용성 확인 필수**, 불가하면 themeselection.com 무료 다운로드 zip 사용. 사이드바 내비게이션 4페이지 공유 레이아웃
  - `index.html` 모니터링 대시보드: **표 중심**(항목명/서버/XPath/최근값/마지막 수집시각/enabled 토글/수동 즉시수집 버튼)
  - `viewer.html` XML 뷰어: 서버 선택 → 파일 목록 → **접기 가능한 트리뷰**(노드 클릭 = 절대 XPath 계산) ↔ pretty-print 탭. "이 경로 모니터링 등록" 모달(이름·주기 초 입력 → POST /api/monitors)
  - `ftp-settings.html` FTP 설정: 서버 목록 + 등록/수정/삭제 폼(host/port/user/password/TLS 체크/원격경로) + 연결 테스트 버튼(SweetAlert 토스트 결과)
  - `charts.html` 서버별 차트: 서버 선택 → 해당 서버 등록 항목별 **ApexCharts line chart**(Sneat 번들), 시간 범위 선택
  - 정적 서빙: FastAPI가 `/`에 페이지, `/assets`에 StaticFiles 마운트

### Must NOT have (guardrails, anti-slop, scope boundaries)
- 사용자 인증/권한/로그인 (내부 도구 가정 — 확정된 결정)
- Alembic 마이그레이션 (create_all만 사용)
- React/Vue 번들러 빌드 파이프라인 (Sneat은 사전빌드 에셋 사용 — React판은 유료 PRO이므로 대상 아님)
- SFTP 지원 (범위 확정: FTP+FTPS만)
- WebSocket/실시간 푸시 (프론트 폴링 리프레시로 충분)
- XSD 스키마 검증, XML 편집/업로드 기능 (읽기 전용 뷰어)
- 프론트 상태관리 라이브러리, jQuery 신규 코드 (vanilla fetch만)

## Verification strategy
> Zero human intervention - all verification is agent-executed.
- Test decision: tests-after — pytest (+ FastAPI TestClient/httpx, pyftpdlib로 localhost FTP 통합 테스트). 커버: ftp_service(connect/list/download/hash중복제거), xml_service(파싱·XPath·XXE 차단), scheduler(등록→수집→저장 플로우), API CRUD
- Frontend QA: Playwright Chromium으로 4페이지 렌더링·모달·토글 실동작 스크린샷 검증
- Evidence: .omo/evidence/task-<N>-xmlviewer-ftp-monitor.<ext>

## Execution strategy
### Parallel execution waves
> Target 5-8 todos per wave. Fewer than 3 (except the final) means you under-split.

- **Wave 1 (백엔드 기반)**: Todo 1 → 완료 후 Todo 2, 3 병렬
- **Wave 2 (스케줄러+API)**: Todo 4, 5 (4는 2·3 완료 후, 5는 1~4 의존)
- **Wave 3 (Sneat 프론트)**: Todo 6 먼저(공유 레이아웃) → Todo 7, 8, 9 병렬
- **Wave 4 (마무리)**: Todo 10 → Final verification wave F1~F4 병렬

### Dependency matrix
| Todo | Depends on | Blocks | Can parallelize with |
| --- | --- | --- | --- |
| 1 | - | 2,3 | - |
| 2 | 1 | 4 | 3 |
| 3 | 1 | 4,5 | 2 |
| 4 | 2,3 | 5,9,10 | 5(부분) |
| 5 | 1,2,3,4 | 7,8,9 | - |
| 6 | - (API mock 가능하나 권장: 5 후) | 7,8,9 | 1~5와 병렬 가능 |
| 7 | 5,6 | 10 | 8,9 |
| 8 | 5,6 | 10 | 7,9 |
| 9 | 5,6 | 10 | 7,8 |
| 10 | 7,8,9 | F1~F4 | - |

## Todos
> Implementation + Test = ONE todo. Never separate.
<!-- APPEND TASK BATCHES BELOW THIS LINE WITH edit/apply_patch - never rewrite the headers above. -->

### Wave 1 — 백엔드 기반
- [ ] 1. 프로젝트 스캐폴딩 + DB 모델 + git init
  What to do / Must NOT do: `git init` 후 `backend/` 생성. uv로 pyproject 구성(fastapi, uvicorn[standard], sqlalchemy>=2, lxml, apscheduler, pydantic-settings; dev: pytest, httpx, pyftpdlib). `backend/app/{main.py,models.py,database.py,config.py}` 작성 — models.py에 FtpServer/XmlFile/MonitorItem/CollectedValue 4 테이블(Scope 스키마 그대로), startup 시 create_all. pytest 스모크(앱 import + db 파일 생성) 확보. Must NOT do: Alembic, 인증, 레포지토리 패턴 등 과잉 추상화
  Parallelization: Wave 1 | Blocked by: - | Blocks: 2,3
  References: Scope "Must have" Models 항목(본 계획서), FastAPI lifespan 문서(fastapi.tiangolo.com/advanced/events), SQLAlchemy 2.x declarative
  Acceptance criteria (agent-executable): `cd backend && uv sync && uv run pytest -q` exit 0, smoke test가 `backend/data/app.db` 생성 단언
  QA scenarios (name the exact tool + invocation): happy=`uv run pytest tests/test_smoke.py` 통과; failure=고의 실패 케이스로 pytest non-zero 확인 후 제거. Evidence .omo/evidence/task-1-xmlviewer-ftp-monitor.txt
  Commit: Y | feat(backend): scaffold fastapi app with sqlite models

- [ ] 2. FTP 서비스(FTP+FTPS 수집기) + 테스트
  What to do / Must NOT do: `backend/app/services/ftp_service.py` — connect(use_tls면 FTP_TLS), list_xml_files(.xml만 필터), download→`backend/data/xml/<server_id>/<remote_name>`(sha256 동일 시 skip), test_connection→(ok, message). 예외는 FtpError 래핑(한국어 메시지). 테스트: pyftpdlib로 localhost 실제 FTP 검증 + TLS는 mock으로 플래그 분기만 검증. Must NOT do: paramiko 등 SFTP 의존 추가, async 라우트에서 무방비 블로킹(def 라우트 또는 run_in_executor 사용)
  Parallelization: Wave 1 | Blocked by: 1 | Blocks: 4
  References: ftplib.FTP_TLS 파이썬 공식 문서, Scope FTP 서비스 항목, backend/app/models.py(1번 산출물)
  Acceptance criteria (agent-executable): `uv run pytest tests/test_ftp_service.py -q` exit 0 — list 필터/download 성공/동일파일 skip/연결실패/test_connection ok·fail ≥5 케이스
  QA scenarios: happy=pyftpdlib fixture xml 다운로드→바이트 일치 단언; failure=잘못된 포트→FtpError 단언. Evidence .omo/evidence/task-2-xmlviewer-ftp-monitor.txt
  Commit: Y | feat(backend): ftp ftps collector service

- [ ] 3. XML 서비스(안전 파싱·트리·XPath) + 테스트
  What to do / Must NOT do: `backend/app/services/xml_service.py` — parse_bytes(lxml, 파서 옵션 resolve_entities=False/no_network=True/load_dtd=False), build_tree_json→{tag,attrs,text,xpath(절대 1-based `/root/item[2]` 형식),children}, pretty_print, evaluate_xpath→list[str](Element 결과는 text_content). 테스트에 XXE 차단 케이스(DOCTYPE+ENTITY)와 잘못된 XPath 에러 포함. Must NOT do: regex 기반 파싱, resolve_entities=True
  Parallelization: Wave 1 | Blocked by: 1 | Blocks: 4,5
  References: lxml.etree.XMLParser 문서, OWASP XXE guidance, Scope XML 서비스 항목
  Acceptance criteria (agent-executable): `uv run pytest tests/test_xml_service.py -q` exit 0 — XXE 포함 ≥7 케이스
  QA scenarios: happy=tree json의 xpath로 재평가 시 동일 노드 반환 단언; failure=entity 치환 없음 단언. Evidence .omo/evidence/task-3-xmlviewer-ftp-monitor.txt
  Commit: Y | feat(backend): xxe-safe xml parse tree xpath service

### Wave 2 — 스케줄러 + API
- [ ] 4. APScheduler 수집·모니터링 잡 + 테스트
  What to do / Must NOT do: `backend/app/services/scheduler.py` — (a)전역 폴링 잡(poll_interval_seconds, 기본 300/env): active 서버 list→신규/변경(sha256) XmlFile 저장 (b)enabled MonitorItem별 IntervalJob(interval_seconds): 해당 서버 최신 XmlFile에서 evaluate_xpath→CollectedValue insert + last_value/last_checked_at 갱신. refresh_monitors()로 CRUD 반영 재등록. lifespan에서 시작/종료. 테스트: ftp_service monkeypatch + tmp sqlite, job 즉시 실행으로 시간가속. Must NOT do: 자체 스레드/무한루프 구현, 요청 핸들러 내 스케줄러 시작
  Parallelization: Wave 2 | Blocked by: 2,3 | Blocks: 5,9,10
  References: APScheduler 3.x BackgroundScheduler 문서, Scope 스케줄러 항목, services/* 시그니처
  Acceptance criteria (agent-executable): `uv run pytest tests/test_scheduler.py -q` exit 0 — 폴링 시 XmlFile row 생성, monitor job 실행 시 CollectedValue row 생성 단언
  QA scenarios: happy=monitor 등록→run once→last_value 갱신; failure=xpath 불일치→에러 없이 skip 로그 단언. Evidence .omo/evidence/task-4-xmlviewer-ftp-monitor.txt
  Commit: Y | feat(backend): apscheduler polling and monitoring jobs

- [ ] 5. REST API 전면 + 스키마 + 테스트
  What to do / Must NOT do: `backend/app/api/{servers,files,monitors}.py` + pydantic v2 schemas. servers: CRUD + POST {id}/test. files: ?server_id= 목록(fetched_at desc)/{id}/tree/{id}/raw(text/plain)/{id}/xpath?expr=. monitors: CRUD+PATCH enable 토글/{id}/values?limit|hours/servers/{id}/monitors/values(monitor별 시계열 배치). 서버 삭제 시 연관 CollectedValue cascade. 에러는 HTTPException 상세 메시지. response_model 명시 필수. Must NOT do: CORS 미들웨어 추가(동일 오리진), 인증
  Parallelization: Wave 2 | Blocked by: 1,2,3,4 | Blocks: 7,8,9
  References: FastAPI response_model 문서, Scope REST API 항목
  Acceptance criteria (agent-executable): `uv run pytest tests/test_api.py -q` exit 0 — 서버 생성→test(mock)→monitor 생성→values 조회 플로우 ≥10 케이스
  QA scenarios: happy=TestClient monitor 생성→GET values 200; failure=없는 id→404, 잘못된 xpath→400 단언. Evidence .omo/evidence/task-5-xmlviewer-ftp-monitor.txt
  Commit: Y | feat(backend): full rest api for servers files monitors

### Wave 3 — Sneat 프론트엔드
- [ ] 6. Sneat 템플릿 통합 + 공유 레이아웃 + 페이지 골격
  What to do / Must NOT do: `git clone --depth 1 https://github.com/themeselection/sneat-html-admin-template-free /tmp/opencode/sneat`(실행 시작 시 확인, 실패 시 themeselection.com 무료 zip). src/assets(css/js/vendor/images/fonts)를 `frontend/assets/`로 복사, head/script 참조를 `/assets/...` 경로로 변환해 4페이지 공유 레이아웃 구성(각 페이지 인라인 중복 허용). 사이드바 내비: 대시보드(/), XML 뷰어(/viewer.html), FTP 설정(/ftp-settings.html), 차트(/charts.html) + 활성 표시. `frontend/{index,viewer,ftp-settings,charts}.html` 골격 생성, main.py에 StaticFiles(/assets)+FileResponse 라우트. Must NOT do: Vite/번들러 도입, jQuery 신규 코드, PRO 템플릿 요소, React판 시도
  Parallelization: Wave 3 선행 | Blocked by: -(5와 병렬 가능) | Blocks: 7,8,9
  References: sneat 리포 README·index.html(에셋 경로 실측), Scope Frontend 항목
  Acceptance criteria (agent-executable): uvicorn 기동 후 `/`, `/viewer.html`, `/ftp-settings.html`, `/charts.html` 모두 HTTP 200 + 페이지 HTML이 참조하는 css/js 경로 중 하나 이상이 200 응답(에셋 디렉토리명은 클론한 리포 실측값 사용 — Vite src 구조든 dist든 **실제 존재하는 assets 디렉토리를 그대로 이전**하고 판단 근거는 커밋 메시지에 기록), Playwright 스크린샷에서 스타일 적용된 사이드바 4메뉴 렌더 확인
  QA scenarios: happy=4페이지 각 200 + 내비 active 클래스 단언; failure=존재하지 않는 assets 경로 요청→404 확인(마운트 오타 조기 발견). Evidence .omo/evidence/task-6-xmlviewer-ftp-monitor.png
  Commit: Y | feat(frontend): integrate sneat template layout

- [ ] 7. XML 뷰어 페이지
  What to do / Must NOT do: `frontend/viewer.html` + `frontend/js/viewer.js`(vanilla) — 서버 select(/api/servers)→파일 목록→선택 시 {id}/tree로 트리 렌더(ul/li 중첩, 접기 토글, 태그명+속성+텍스트 표시). 노드 클릭: (a)data-xpath 저장 (b)"모니터링 등록" 모달(Sneat modal)에 xpath 프리필, 이름·interval_seconds 입력→POST /api/monitors→SweetAlert 성공 토스트. "raw 보기" 탭={id}/raw pre 코드 블록. Must NOT do: innerHTML에 사용자 XML 문자열 직접 삽입(textContent/이스케이프 필수), React 도입
  Parallelization: Wave 3 | Blocked by: 5,6 | Blocks: 10 | Can parallelize with: 8,9
  References: api/files 엔드포인트 응답 스키마(backend/app/api/files.py), Sneat modal 컴포넌트 예제 페이지
  Acceptance criteria (agent-executable): Playwright — 서버/파일 선택→트리 노드 수>0 단언, 노드 클릭→모달 xpath input 값 일치 단언, 모달 제출→POST 201 네트워크 단언
  QA scenarios: happy=등록 후 대시보드 목록에 신규 행 표시; failure=xpath 없는 빈 파일 선택 시 에러 토스트. **10MB 초과 파일은 트리 렌더 대신 "파일이 큽니다 — raw 탭 이용" 안내 표시**. Evidence .omo/evidence/task-7-xmlviewer-ftp-monitor.png
  Commit: Y | feat(frontend): xml viewer with tree and monitor registration

- [ ] 8. FTP 설정 페이지
  What to do / Must NOT do: `frontend/ftp-settings.html` + js — 서버 카드/테이블 목록, 생성·수정 모달 폼(name/host/port/user/password/use_tls checkbox/remote_dir/active switch), 삭제 확인 모달, 각 서버 "연결 테스트" 버튼→POST test→ok/fail SweetAlert. 비밀번호는 마스킹(수정 시 빈 입력=유지 정책 API와 합의: PATCH에서 password null이면 미변경). Must NOT do: 평문 비번 화면 재표시, 인증 기능 추가
  Parallelization: Wave 3 | Blocked by: 5,6 | Blocks: 10 | Can parallelize with: 7,9
  References: api/servers 스키마(schemas.py), SneAT form layout 예제
  Acceptance criteria (agent-executable): Playwright — 폼 입력→생성→목록 행 증가 단언, 연결테스트 버튼 클릭→토스트 렌더 단언(mock 또는 실제 pyftpdlib)
  QA scenarios: happy=서버 생성→viewer/charts select에 반영; failure=test 실패 시 fail 토스트 단언. Evidence .omo/evidence/task-8-xmlviewer-ftp-monitor.png
  Commit: Y | feat(frontend): ftp server settings page

- [ ] 9. 대시보드(표 중심) + 서버별 차트 페이지
  What to do / Must NOT do: `index.html` 대시보드: /api/monitors 표(항목명/서버/XPath/최근값/마지막 수집/enabled 스위치→PATCH 토글/"즉시 수집" 버튼). 새 값 폴링 리프레시(30s setInterval). `charts.html`: 서버 select→servers/{id}/monitors/values→ApexCharts line chart(monitor별 series, collected_at x축), 시간 범위 select(1h/6h/24h/7d). Must NOT do: websocket, 차트 라이브러리 추가 설치(Sneat 번들 apexcharts 사용)
  Parallelization: Wave 3 | Blocked by: 5,6 | Blocks: 10 | Can parallelize with: 7,8
  References: api/monitors values 응답 스키마, Sneat 번들 apexcharts 경로(frontend/assets/vendor/libs/apexcharts)
  Acceptance criteria (agent-executable): Playwright — 대시보드 표 행=monitors 수 단언, enabled 토글 클릭→PATCH 호출 단언; charts 페이지 canvas/svg 렌더 단언
  QA scenarios: happy=값 존재 모니터 차트 포인트>0; failure=데이터 0건일 때 empty state 표시. Evidence .omo/evidence/task-9-xmlviewer-ftp-monitor.png
  Commit: Y | feat(frontend): monitoring dashboard table and per-server charts

### Wave 4 — 마무리
- [ ] 10. E2E 통합 검증 + README + 부팅 점검
  What to do / Must NOT do: 로컬 pyftpdlib 데모 FTP(127.0.0.1, 샘플 xml 2개)를 띄우는 scripts/demo_ftp.py(dev 전용) 작성 → 실제 서버 등록→폴링→뷰어→모니터 등록→대시보드/차트까지 전체 플로우 수동 시나리오 자동화(Playwright 스크립트). README.md(실행법 `uv sync` 후 **`uv run uvicorn app.main:app --workers 1`** — 다중 워커 시 스케줄러 중복 실행되므로 1로 고정 명시, demo 흐름, 환경변수 poll_interval_seconds). `uv run pytest -q` 전체 green + 부팅 확인. Must NOT do: 운영 배포 설정(docker/systemd) 추가, README 이외 문서 남발
  Parallelization: Wave 4 | Blocked by: 7,8,9 | Blocks: F1~F4
  References: 전체 리포 구조, scripts/ 위치 관례(신규 생성)
  Acceptance criteria (agent-executable): `uv run pytest -q` exit 0 + Playwright E2E 스크립트 exit 0(등록된 monitor의 CollectedValue row 최종 생성 단언)
  QA scenarios: happy=E2E 전체 플로우 green; failure=demo ftp 중단 상태에서 폴링 에러가 UI/API를 죽이지 않음 단언. Evidence .omo/evidence/task-10-xmlviewer-ftp-monitor.png
  Commit: Y | chore: e2e integration check and readme

## Final verification wave
> Runs in parallel after ALL todos. ALL must APPROVE. Surface results and wait for the user's explicit okay before declaring complete.
- [ ] F1. Plan compliance audit
- [ ] F2. Code quality review
- [ ] F3. Real manual QA
- [ ] F4. Scope fidelity

## Commit strategy
- Todo마다 1 커밋(위 각 todo의 Commit 라인 메시지 사용), conventional commits. git init은 Todo 1에서 수행.
- 프론트 정적 에셋(Sneat vendor)은 Todo 6 첫 커밋에 한 번에 포함. 이후 커밋에 섞지 않음.
- 최종 검증(F1~F4) 통과 전에는 push/태그 없음(로컬 리포지터리만).

## Success criteria
1. `uv run pytest -q` 전체 green (ftp/xml/scheduler/api ≥25 케이스)
2. uvicorn 부팅 후 Sneat UI 4페이지 모두 렌더(Playwright 스크린샷 evidence)
3. 데모 FTP 등록 → XML 파일 수집 → 뷰어 트리 표시 → XPath 모니터링 등록 → 주기 수집으로 CollectedValue 적재 → 대시보드 표·차트 페이지 그래프 표시, 전체 E2E green
4. FTP 설정 페이지에서 연결 테스트 성공/실패 피드백 동작
5. Scope의 Must NOT have 항목 위반 없음 (F4 scope fidelity 승인)
