# 네이버 블로그 시간별 발행 설계

정치, 경제, 종합 블로그에 각각 정각 1건을 배정한다. 24시간 계획 용량은 72건이다. 매시 정각에 다음 정각 분량을 준비하고, 발행 5분 전까지 초안 저장을 마친다. 중복이거나 출처가 부족하면 해당 슬롯을 보류한다. 지난 슬롯을 다음 시간에 몰아서 처리하지 않는다.

| 블로그 | 네이버 대상 | 순환 주제 |
|---|---|---|
| 정치 | [Politics Journal](https://blog.naver.com/krdd123) · 정치 | 국회·입법 → 정부·정책 → 외교·안보 → 지방자치 |
| 경제 | [Economy Journal](https://blog.naver.com/humor_log) · 경제 | 거시경제·금리 → 산업·기업 → 시장·환율 → 고용·생활경제 |
| 종합 | [Trend Journal](https://blog.naver.com/min6834) | AI·IT·테크 → 자동차·모빌리티 → 이슈 → 가전·생활제품 |

## 구현된 단계

1. Python 작업자가 다음 한국시간 정각의 슬롯을 PostgreSQL에 만든다. 블로그·정각 유일 제약과 세션 잠금이 중복 작업을 막는다. 이슈 키와 대표 출처 URL은 세 블로그에 공통으로 대조한다. 매시간 먼저 처리하는 블로그도 순환한다.
2. 기존 ChatGPT 로그인 Codex CLI로 이슈 선정, 웹 조사, 한국어 원고 작성, 태그 생성을 실행한다. 모델 이름은 기존 어댑터의 `gpt-6-luna`를 따른다. 신청 구독과 서비스의 실제 처리량은 별도로 관찰해야 한다.
3. 작업자는 모델이 연 URL, 문단별 출처 번호, 초안 형식과 중복을 확인한다. 출처 열람 기록과 문단 링크는 사실 관계나 저작권 심사를 대신하지 않는다. 결과는 `review_required` 또는 `held`로 저장한다.
4. Pillow와 맑은 고딕으로 1200×630 PNG를 로컬에서 렌더링한다. 원고와 썸네일, 출처 근거는 수정 불가 초안으로 보존한다. 각 상태 변경은 PostgreSQL 감사 이벤트에 기록한다.

### 로컬 실행

아래 명령은 이 프로젝트 체크아웃과 프로젝트 가상환경을 사용한다. `tick`, `list`, `export`는 대상 DB에 마이그레이션 096까지 적용되어 있어야 한다. `tick`은 승인된 ChatGPT 로그인과 Pillow 설치가 필요하다. Windows 밖에서는 `--font`로 한글 TrueType 글꼴을 지정한다. 첫 운영 범위는 종합으로 제한한다.

```powershell
.venv/Scripts/python -m pip install -e '.[naver]'
.venv/Scripts/python -m woori.naver_hourly plan --blog general
.venv/Scripts/python -m woori.naver_hourly tick --blog general
.venv/Scripts/python -m woori.naver_hourly list
.venv/Scripts/python -m woori.naver_hourly export <slot-id> <new-directory>
```

`plan`은 DB 접속 없이 계산 결과만 출력한다. `tick` 1회는 다음 정각 슬롯만 다룬다. `export`는 새 폴더에 `draft.json`, `article.txt`, `thumbnail.png`를 쓴다. `--font`나 패키지 상태가 맞지 않으면 작업을 시작하기 전에 중단한다.

## 종합 블로그 예약 등록

1. `sign-in`으로 `.local/naver/min6834`의 전용 Chrome 프로필을 연다. 사용자 본인이 `min6834`로 로그인한다. 일반 Chrome에서 진행한 로그인은 이 프로필과 공유되지 않는다.
2. `tick --blog general`로 생성한 초안을 내보내고 내용·출처·이미지를 검토한다. `approve`는 슬롯·카테고리·시각·원고·이미지를 하나의 해시로 묶어 승인 이벤트로 남긴다.
3. `schedule`은 해당 슬롯만 처리한다. `dispatch`는 먼저 도래하는 승인 슬롯을 한 건 처리한다. 기존 글 복원 안내가 활성화되어 있거나 별도 원고가 편집기에 보이면 쓰기 전에 중단한다.
4. Playwright가 제목·본문·사진·태그를 입력하고 전체공개, 지정 카테고리, 정각 예약을 화면에서 대조한다. 최종 제출 직전에 `submitting`을 저장한다. 예약 목록의 한 행에서 제목과 시각을 모두 확인하면 `scheduled`로 기록한다. 클릭의 결과가 모호하면 `uncertain`으로 보존하고 재시도하지 않는다. 수동으로 네이버 예약 목록을 대조한다.

```powershell
.venv/Scripts/python -m woori.naver_reservation sign-in
.venv/Scripts/python -m woori.naver_reservation approve <slot-id> --actor '<검토자>' --reason '<검토 내용>'
.venv/Scripts/python -m woori.naver_reservation schedule <slot-id>
```

실제 예약 한 건을 확인한 뒤 Windows 작업을 등록한다. 작성 작업은 매 정각, 승인된 원고의 예약 디스패치는 5분마다 현재 로그인된 Windows 사용자 세션으로 실행된다. `-WhatIf`는 두 작업의 등록 계획을 표시한다.

```powershell
.\scripts\register-naver-general-tasks.ps1 -WhatIf
.\scripts\register-naver-general-tasks.ps1
```

실제 로그인된 Chrome의 편집기와 예약 설정을 확인했다. 예약 목록의 확인 규칙과 기존 복원 안내에서 중지하는 동작은 로컬 브라우저로 테스트했다. 전용 프로필 연결과 실제 썸네일 업로드·예약 제출 및 목록 확인은 운영 검증 단계다.

공식 문서 [네이버 예약 글 등록 방법](https://help.naver.com/service/5593/contents/15428?lang=ko&osType=PC) · [Playwright Python Locators](https://playwright.dev/python/docs/locators) · [Playwright 전용 프로필](https://playwright.dev/python/docs/api/class-browsertype#browser-type-launch-persistent-context)
