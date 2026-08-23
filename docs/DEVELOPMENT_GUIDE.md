# Development Guide — 수정 시 필독

> Air-gap에서 추가 개발하는 담당자를 위한 실무 가이드.

## 1. 로컬 실행

```bash
cd backend
uv sync                          # 최초 1회 — .venv 생성
uv run pytest -q                 # 42 passed 확인
uv run uvicorn app.main:app --workers 1 --port 8000 --reload
# http://127.0.0.1:8000/
```

`--workers 1`을 생략하면 스케줄러가 프로세스 수만큼 중복 실행된다 — `docs/ARCHITECTURE.md:5` 참고.

## 2. 자주 하는 수정

### 2.1 새 API 엔드포인트 추가

1. `backend/app/schemas.py:1`에 요청/응답 모델 추가 (`BaseModel`, `Field`).
2. `backend/app/api/<도메인>.py`에 `@router.<method>("<path>", response_model=...)` 작성 — `get_db()`를 `Depends`로 주입, `HTTPException`으로 오류 반환.
3. `backend/app/main.py:22`에 `app.include_router()`가 이미 포함되어 있는지 확인(현재 3개 라우터 모두 등록됨).
4. `backend/tests/test_api.py:1`에 `TestClient` 케이스 추가 — `client` fixture가 `get_db`를 `db_env` 격리 DB로 오버라이드하므로 실제 DB를 건드리지 않는다.

**예시 — 특정 서버의 파일 수 카운트**

```python
# backend/app/api/files.py
@router.get("/count")
def file_count(server_id: int = Query(...), db: Session = Depends(get_db)):
    return {"count": db.query(XmlFile).filter_by(server_id=server_id).count()}
```

### 2.2 DB 스키마 변경

1. `backend/app/models.py:1`에서 `Mapped` 컬럼 추가/수정.
2. SQLite는 `create_all` 방식이므로, 개발 중에는 `backend/data/app.db` 삭제 후 재기동하면 반영된다. 운영에서는 별도 마이그레이션 스크립트를 작성해야 한다(현재 Alembic 미사용 — 의도적).
3. `backend/tests/conftest.py:1`의 `db_env`가 `Base.metadata.create_all()`로 테이블을 생성하므로 테스트는 자동 반영.

**비밀번호 암호화**를 추가하려면 `FtpServer.password` 컬럼을 `LargeBinary` 또는 별도 `password_encrypted`로 교체하고, `ftp_service._connect()`에서 복호화 후 사용하도록 수정.

### 2.3 스케줄러 주기 변경

- 전역 폴링: 환경 변수 `POLL_INTERVAL_SECONDS` 또는 `backend/app/config.py:7` 기본값 수정.
- 개별 모니터: `MonitorItem.interval_seconds` — `POST/PATCH /api/monitors`에서 전달, `frontend/js/viewer.js:108` 모달의 `reg-interval` 입력, `frontend/js/dashboard.js` 수정 없이 반영된다. 변경 후 `scheduler.refresh_monitors()`가 자동 재등록한다.

### 2.4 새 프론트 페이지 추가

1. `frontend/index.html`을 복사해 새 파일 생성 — `<!-- PAGE_CONTENT_START -->` 블록만 교체, `<title>`과 `data-page` 수정.
2. `backend/app/main.py:33`의 `_PAGES` 딕셔너리에 `"/새페이지.html": "새페이지.html"` 추가.
3. `frontend/js/새페이지.js` 생성 — `setActiveNav('새ID')` 호출, `api()`로 데이터 로드, `showToast()`로 피드백.
4. 사이드바는 각 HTML에 인라인으로 중복되어 있으므로 4개 파일 모두에 메뉴 항목을 추가해야 한다(공유 레이아웃 미사용 — 의도적 단순화).

### 2.5 XPath/트리 동작

- 파서: `backend/app/services/xml_service.py:8` `_safe_parser()` — `resolve_entities=False`, `no_network=True`로 XXE 차단. 절대 수정하지 말 것.
- 절대 XPath: `absolute_xpath()` — `/server/metrics/cpu` 형식, **인덱스 없이** 해당 태그 전체를 선택. 특정 n번째가 아닌 해당 노드에 속한 모든 Unit/Block을 수집하기 위함. 뷰어 트리의 `data-xpath`와 동일.
- 트리 렌더: `frontend/js/viewer.js:46` `renderTree()` — `details/summary`는 클릭 시 펼치기/접기, 우측 **등록** 버튼(`btn-register`) 클릭 시에만 모니터링 등록 모달. `hasChildren`이면 `open`으로 기본 펼침. 10MB 초과 파일은 `frontend/js/viewer.js:72`에서 차단.
- 값 평가: `evaluate_xpath()` — `Element` 결과는 `itertext()`로, 스칼라(`count()`, `string()`)는 문자열로 변환. 인덱스 없는 XPath는 모든 매칭 노드의 값을 리스트로 반환.
- 다건 수집: `backend/app/services/scheduler.py:69` `run_monitor_once()`는 모든 매칭값을 각각 `CollectedValue`로 저장하고, `last_value`는 단일이면 값, 복수면 JSON 배열로 저장.

## 3. API 레퍼런스

### Servers

```
GET    /api/servers
POST   /api/servers          {name, host, port, username, password, use_tls, remote_dir, active}
PATCH  /api/servers/{id}     {name?, host?, port?, username?, password?(null이면 유지), use_tls?, remote_dir?, active?}
DELETE /api/servers/{id}     — 204, 연관 XmlFile/MonitorItem/CollectedValue cascade
POST   /api/servers/{id}/test → {ok: bool, message: string}
```

`GET`/`POST` 응답의 `ServerOut`은 `password`를 절대 포함하지 않는다 — `backend/app/schemas.py:19`.

### Files

```
GET /api/files?server_id=           → FileOut[] (fetched_at desc)
GET /api/files/{id}/tree            → TreeNode {tag, attrs, text, xpath, children[]}
GET /api/files/{id}/raw             → text/plain (pretty-printed XML)
GET /api/files/{id}/xpath?expr=     → {values: string[]}  (오류 시 400)
```

`tree`/`raw`/`xpath`는 `FileOut.local_path`가 가리키는 로컬 파일을 읽는다. 파일이 없거나 파싱 실패 시 `400`.

### Monitors

```
GET    /api/monitors
POST   /api/monitors                {name, server_id, xpath, interval_seconds=60, enabled=true}
PATCH  /api/monitors/{id}           {name?, xpath?, interval_seconds?, enabled?}
DELETE /api/monitors/{id}
POST   /api/monitors/{id}/collect-now → {value: string|null}
GET    /api/monitors/{id}/values?limit=100&hours=  → ValueOut[] (시간 오름차순, 최근 limit건)
GET    /api/servers/{id}/monitors/values?hours=24 → {monitors:[{id,name,xpath,points:[{t,value}]}]}
```

`collect-now`는 `scheduler.run_monitor_once()`를 동기 실행한다. `hours` 필터는 `collected_at >= now - hours`.

## 4. 프론트 공통 유틸 — frontend/js/app.js:1

```js
api(path, {method, body}) // JSON/204 처리, 오류 시 throw Error(detail)
escapeHtml(string)         // XSS 방지 — textContent 기반
showToast(message, type)   // Bootstrap toast — success/danger/warning/info
fmtTime(iso)               // ISO → toLocaleString
setActiveNav(pageId)       // 사이드바 active 토글 — data-page="dashboard|viewer|ftp|charts"
```

모든 페이지 스크립트는 `api()`를 통해서만 백엔드를 호출한다 — `fetch` 직접 사용은 `viewer.js:88`의 `raw` 텍스트 로드 한 곳뿐이다.

## 5. 테스트

```bash
uv run pytest -q                          # 전체 42
uv run pytest tests/test_ftp_service.py -q
uv run pytest tests/test_xml_service.py -q
uv run pytest tests/test_scheduler.py -q
uv run pytest tests/test_api.py -q
```

- `conftest.py:1` `db_env`가 각 테스트를 `tmp_path/test.db`에 격리한다 — `app.database`의 `engine`/`SessionLocal`을 monkeypatch.
- `test_ftp_service.py`는 `pyftpdlib`로 실제 `127.0.0.1` FTP를 띄워 검증한다 — 네트워크 격리 환경에서는 `fake` monkeypatch로 대체 가능.
- 프론트 수동 QA: `uvicorn` 기동 후 `backend/scripts/seed_demo.py` 실행 → 4페이지 스크린샷으로 렌더 확인. 자동화는 `playwright-core` + `executablePath: '/usr/bin/google-chrome'`로 수행했음(`.omo/evidence/*.png`).

## 6. 주의사항

- **비밀번호**: 현재 평문 저장(내부 도구 가정). 외부 노출 시 `backend/app/models.py:21` `password` 컬럼을 암호화 컬럼으로 교체할 것.
- **대용량 XML**: `frontend/js/viewer.js:4` `LARGE_FILE_LIMIT = 10MB` — 트리 렌더 차단, raw만 허용.
- **동일 내용 스킵**: `backend/app/services/ftp_service.py:40` `download_file()`이 `sha256` 비교로 동일 파일 재저장 방지.
- **CORS**: 동일 오리진 서빙이므로 미설정 — 외부 도메인에서 호출 시 `main.py`에 `CORSMiddleware` 추가 필요.
