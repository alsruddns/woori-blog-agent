# NAVER-HOURLY-002 종합 블로그 예약 연동

- 작업일: 2026-12-03 KST
- 목적: 받은 세 네이버 블로그를 슬롯에 연결하고, 첫 운영 범위를 종합 `min6834`로 제한한다.
- 변경 전: 정각별 초안을 준비했으나 네이버 대상과 예약 단계가 없었다.
- 변경 후: 블로그 ID와 실제 카테고리를 슬롯에 고정한다. 종합 예약은 원고·이미지·시간·대상을 검토 해시에 묶고 SmartEditor ONE에서 등록한다. 기존 글 복원 시 멈춘다. 최종 클릭 뒤 같은 제목과 KST 시각이 예약 목록에 확인되면 완료로 기록한다. 확인하지 못하면 같은 초안을 다시 제출하지 않는다.
- 개발 위치: `develop`. 커밋은 `git log -- docs/development/naver-hourly-002.md`를 참조한다.

## 변경 파일

- `services/api/woori/naver_targets.py`, `naver_hourly.py`, `naver_authoring.py` 대상·카테고리·종합 전용 실행 및 상충 출처 작성 규칙.
- `services/api/woori/naver_editor.py`, `naver_reservation.py`, `external_policy.py` 에디터 연결, 상태 전이, 브라우저 출처 범위, 종합 승인·예약 CLI.
- `scripts/095_naver_slot_targets.sql`, `scripts/096_naver_reservations.sql`, 마이그레이션 진입점, Windows 작업 등록 스크립트, 선택 의존성.
- `services/api/tests/test_naver_hourly.py`, `test_naver_editor.py` 및 [운영 실행 방법](../operations/naver-hourly-editorial.md).

## 검증 및 제한

- 공개 브라우저에서 세 공개 주소와 카테고리를 확인했다. `min6834`로 로그인된 Chrome에서 SmartEditor ONE, 작성 중인 글 복원 안내, 발행 선택지와 예약 달력을 확인했다.
- 격리 DB에 스키마 096을 적용했다. 예약 타깃, 종합 단독 실행, 승인 중복, 결과 불명 이후 재제출 방지, 로컬 Chrome 폼 대상 시간 대조와 기존 원고 보호 테스트를 통과했다.
- 운영 DB는 읽기 조회 기준 스키마 093이다. Windows 작업 등록은 `-WhatIf`로 계획을 확인했다. 실제 예약 버튼과 네이버 예약 목록의 실제 게시물은 확인이 남아 있다.
- 실제 Codex 호출로 종합 자동차·모빌리티 원고와 PNG 샘플을 생성했다. 정책브리핑과 후속 보도에서 배터리 리스 개시 월이 상충해 정부 원문에 근거한 문장만 남긴 별도 검토본을 만들었다.
