# P5-CODEX-180 검토 필요 원고 일괄 수동 발행

- 작업 ID: P5-CODEX-180
- 작업 일시: 2026-12-11 (Asia/Seoul)
- 변경 사유: 발행 관리의 `검토 필요` 탭에서 수동 발행이 한 원고씩만 가능함.
- 기존 문제: 사용자가 여러 원고를 체크해도 선택 항목을 한 번에 수동 발행 Job으로 등록할 수 없었음.
- 변경 목적: 현재 페이지에서 선택한 여러 원고의 정확한 버전을 확인하고, 명시적 확인 뒤 원고별 안전 경로를 통해 LIVE 발행 요청을 등록함.
- 변경 전 상태: 단건 수동 발행만 노출. 개별 항목은 최신 발행 자격·버전 해시를 조회하고 `manual-live-requests`를 호출.
- 변경 후 상태: `검토 필요` 탭에서 2건 이상 선택하면 일괄 수동 발행 버튼 노출. 확인창에 전체 선택 원고와 사전검사 통과·제외 이유를 표시. 제출 전 각 원고를 다시 조회해 같은 버전·제목/본문/HTML 해시·발행 자격을 확인한 후 기존 단건 API를 순차 호출함. 원고마다 기존 개별 수동 승인 이벤트와 멱등성 키를 유지하고, 실패 원고는 차단 사유를 결과에 표시함. Blogger 실제 게시 여부는 Worker 결과로 별도 확인함.
- 수정 파일:
  - `apps/dashboard/app/publishing/publication-manager.tsx`
  - `apps/dashboard/e2e/P5-CODEX-110-grid-publish.spec.ts`
  - `docs/development/P5-CODEX-180.md`
- 테스트 결과: `P5-CODEX-110-grid-publish.spec.ts --project=desktop` 7건 통과(단건·일괄 포함). ESLint, TypeScript typecheck, isolated production build 통과. 반영 스크립트 API 관련 테스트 6건 통과.
- 커밋 해시: 기능 커밋 `045cfd374dc5add57148bb51131914b77d88ed68` (`Feature : [Publishing] Add bulk manual publish`); 이 기록의 운영 반영 후속 커밋은 Git 이력에서 확인.
- 관련 문서: `AGENTS.md`의 P5-CODEX-104, Rules 1-10; [P5-CODEX-110 grid publish E2E](../../apps/dashboard/e2e/P5-CODEX-110-grid-publish.spec.ts).
- 서비스 반영 결과: 기능 커밋은 `origin/develop`에 push됨. 검증된 프로덕션 빌드로 Dashboard가 시작되어 `GET /research` 및 `GET /publishing` HTTP 200을 확인함.
- 운영 제한: 저장소 반영 스크립트는 API를 180초간 정상 종료하려 했지만 Uvicorn이 장기 실행 중인 요청을 기다려 종료에 실패함. API listener는 내려갔으나 프로세스 PID 7104/22012가 남아 안전 시작 스크립트가 새 API 인스턴스 실행을 거부함. PostgreSQL에서 장기 active query가 관찰되어 프로세스나 DB 세션은 강제 종료하지 않음. 따라서 API 현재 `/health`는 응답하지 않고 Publication Worker는 이전 적용 커밋에 남아 있음. 일괄 발행 UI는 배포됐으나 API가 복구되기 전까지 운영 사용은 보장되지 않음.
- 운영 감사: 작업 시작 이벤트 `audit_events.id=1877360`; 반영 상태 후속 이벤트를 append-only로 추가함.
- 남은 문제: API 장기 요청/쿼리가 자연 종료된 뒤 API와 필요한 Worker를 재기동하고 API health 200을 확인해야 함. 실제 Blogger 게시 요청은 선택자의 명시 동의 이후 Worker가 처리하며, 화면 테스트는 외부 Blogger 공개 쓰기를 수행하지 않음.
