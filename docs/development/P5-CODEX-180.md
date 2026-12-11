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
- 테스트 결과: 단건/일괄 화면 E2E, lint, typecheck 결과를 검증 후 기록함.
- 커밋 해시: 이 작업 기록을 포함한 커밋은 `git log`의 P5-CODEX-180 항목에서 확인.
- 관련 문서: `AGENTS.md`의 P5-CODEX-104, Rules 1-10; [P5-CODEX-110 grid publish E2E](../../apps/dashboard/e2e/P5-CODEX-110-grid-publish.spec.ts).
- 남은 문제: 서비스 반영 후 Dashboard HTTP 및 운영 화면을 확인해야 함. 실제 Blogger 게시 요청은 선택자의 명시 동의 이후 Worker가 처리하며, 화면 테스트는 외부 Blogger 공개 쓰기를 수행하지 않음.
