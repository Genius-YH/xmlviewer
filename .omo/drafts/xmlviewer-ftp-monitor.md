# Draft: xmlviewer-ftp-monitor (script-managed artifact; original manual notes in xmlviewer-ftp-monitor.manual.bak)

## Status: plan-generation (approved 2026-08-23, scope-change folded in)

## Request
Web에서 XML 파일을 파싱해서 쉽게 보는 Web 구현.
- 파일은 FTP로 수집, FTP 위치는 별도 페이지에서 설정
- 파싱 항목 중 특정 값(path)을 주기적으로 수집/모니터링하도록 등록

## Classification
- Size: Architecture-scale (greenfield, 5 modules)
- Intent: CLEAR; repo EMPTY at /home/genius/xmlviewer

## Approved decisions (user, 2026-08-23)
1. Backend: **Python FastAPI + SQLAlchemy + SQLite** ✓
2. Monitoring UI: **대시보드=표 중심 / 별도 페이지=FTP서버별 차트** ✓
3. Protocol: **FTP + FTPS** (ftplib.FTP_TLS) ✓

## SCOPE CHANGE (same reply as approval): "Web은 Sneat Template를 찾아서 그걸로 해줘"
→ Frontend must be built on ThemeSelection Sneat admin template.
→ Fork being resolved by librarian (bg_a187ff52 / ses_fd1ea3b16ffew5AMLRBLCo8oBb):
   free React edition 존재 여부. Expected outcome: 무료판은 Bootstrap5+vanilla JS HTML 에디션뿐
   → 프론트엔드를 "React SPA"에서 "Sneat HTML(Bootstrap 5) + vanilla JS fetch"로 확정할 예정.
   차트는 Sneat 번들 ApexCharts 사용(Recharts 계획 폐기).

## Adopted defaults (no veto received)
- DB: SQLite, ORM create_all (Alembic 미사용)
- Auth: 없음
- 수집 주기: 전역 폴링 간격(env/설정값) + 모니터링 항목별 개별 간격
- Test strategy: tests-after, pytest (FTP 클라이언트·XPath 추출·스케줄러)
- 대용량 XML: 트리 접기 지원

## Gate log
1. awaiting-approval -> user approved ("응 이 계획대로 진행 해주고") + Sneat scope change
2. Scope change folded; plan skeleton scaffolded (.omo/plans/xmlviewer-ftp-monitor.md)
3. Librarian(Sneat) 9.5분 무응답 → 취소, 확립 사실 기반 진행(무료판=Bootstrap5 HTML, React=유료 PRO). 실행 시 클론 실측으로 검증하는 규칙을 Todo 6에 명시
4. Metis gap analysis: 모델 라우팅 오류 4회 fallback 후 29분+ 무응답 → 폐기(error 상태). **자체 gap analysis로 대체 수행** — 발견 5건(collect-now 엔드포인트 누락[BLOCKER], 차트 응답 shape 미정의, cascade/비번 null 정책, Sneat 에셋 구조 검증식 취약, UTC/workers=1) 모두 계획서에 반영 완료
5. TL;DR 작성 완료. status: **plan-ready / delivering** — 사용자에게 요약 제시 + start-or-review 질문 대기
