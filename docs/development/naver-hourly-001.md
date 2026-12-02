# NAVER-HOURLY-001 네이버 정각 발행용 초안 작업자

- 작업일: 2026-12-03 KST
- 목적: 정치, 경제, 종합 블로그별로 다음 한국시간 정각 슬롯을 잡고, 각각 한 이슈의 원고·태그·썸네일을 준비한다.
- 변경 전: 현재 애플리케이션의 발행 저장소 및 Worker는 Blogger를 중심으로 구성되어 있고, 세 네이버 블로그의 작성 주기와 검토용 산출물은 관리하지 않았다.
- 변경 후: 별도 Python CLI와 PostgreSQL 슬롯·불변 초안·감사 기록을 추가했다. 각 블로그의 세부 주제를 순환하고, 이슈 키와 대표 출처 URL을 공통으로 중복 검사한다. 기존 ChatGPT 로그인 Codex CLI와 로컬 Pillow 렌더러를 사용한다.
- 커밋: 이 파일을 최초 추가한 `git log -- docs/development/naver-hourly-001.md`의 커밋 참조.

## 변경 파일

- `services/api/woori/naver_hourly.py` 슬롯 계산, 잠금, 큐, 감사 기록, 내보내기 및 CLI.
- `services/api/woori/naver_authoring.py` Codex 조사·초안 검증 및 Pillow 썸네일.
- `scripts/094_naver_hourly_editorial.sql`, `scripts/migrate.py`, `scripts/provision-test-database.py` 신규 스키마와 운영/격리 마이그레이션 진입점.
- `pyproject.toml` 선택형 로컬 썸네일 의존성.
- `services/api/tests/test_naver_hourly.py` 배정, 출처 보류, 동시 작업 방지용 멱등 처리, 중복 보류, 내보내기, 테스트 롤백 확인.
- [기술 설계 및 실행 방법](../operations/naver-hourly-editorial.md).

## 검증

- 격리 DB 스키마 94 적용 및 테스트 계정의 운영 DB 연결 거부 확인. 운영 DB는 상태 조회 결과 스키마 93이었다.
- 포커스 테스트 3건 성공. 24시간 72개 고유 슬롯, 열린 출처 확인, 재호출·동일 이슈 처리, 내보내기 및 테스트 롤백을 포함한다.
- 모델 연동 확인 1건. 기존 ChatGPT 로그인 `gpt-6-luna`에서 검색 3회, 열린 출처 3개, 4문단 초안을 반환했고 코드 검증을 통과했다. 이 실행은 DB 저장이나 네이버 등록 없이 테스트했다.
- 맑은 고딕으로 렌더링한 샘플 PNG의 1200×630 해상도와 파일 유효성을 검증했다.

## 남은 작업

대상 블로그 매핑, 운영 DB 마이그레이션 적용, Playwright 예약 등록과 예약 목록 대조, 정각 스케줄러 연결, 연속 실행 처리량과 편집 검증이 남아 있다. 이 변경에는 실제 네이버 예약 등록이 포함되지 않았다.
