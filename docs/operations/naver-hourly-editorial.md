# 네이버 블로그 시간별 발행 설계

정치, 경제, 종합 블로그에 각각 정각 1건을 배정한다. 24시간 계획 용량은 72건이다. 매시 정각에 다음 정각 분량을 준비하고, 발행 5분 전까지 초안 저장을 마친다. 중복이거나 출처가 부족하면 해당 슬롯을 보류한다. 지난 슬롯을 다음 시간에 몰아서 처리하지 않는다.

| 블로그 | 순환 주제 |
|---|---|
| 정치 | 국회·입법 → 정부·정책 → 외교·안보 → 지방자치 |
| 경제 | 거시경제·금리 → 산업·기업 → 시장·환율 → 고용·생활경제 |
| 종합 | IT → 자동차·모빌리티 → 사회 이슈 → 과학·생활 |

## 구현된 단계

1. Python 작업자가 다음 한국시간 정각의 슬롯을 PostgreSQL에 만든다. 블로그·정각 유일 제약과 세션 잠금이 중복 작업을 막는다. 이슈 키와 대표 출처 URL은 세 블로그에 공통으로 대조한다. 매시간 먼저 처리하는 블로그도 순환한다.
2. 기존 ChatGPT 로그인 Codex CLI로 이슈 선정, 웹 조사, 한국어 원고 작성, 태그 생성을 실행한다. 모델 이름은 기존 어댑터의 `gpt-6-luna`를 따른다. 신청 구독과 서비스의 실제 처리량은 별도로 관찰해야 한다.
3. 작업자는 모델이 연 URL, 문단별 출처 번호, 초안 형식과 중복을 확인한다. 출처 열람 기록과 문단 링크는 사실 관계나 저작권 심사를 대신하지 않는다. 결과는 `review_required` 또는 `held`로 저장한다.
4. Pillow와 맑은 고딕으로 1200×630 PNG를 로컬에서 렌더링한다. 원고와 썸네일, 출처 근거는 수정 불가 초안으로 보존한다. 각 상태 변경은 PostgreSQL 감사 이벤트에 기록한다.

### 로컬 실행

아래 명령은 이 프로젝트 체크아웃과 프로젝트 가상환경을 사용한다. `tick`, `list`, `export`는 대상 DB에 마이그레이션 094가 적용되어 있어야 한다. `tick`은 승인된 ChatGPT 로그인과 Pillow 설치가 필요하다. Windows 밖에서는 `--font`로 한글 TrueType 글꼴을 지정한다.

```powershell
.venv/Scripts/python -m pip install -e '.[naver]'
.venv/Scripts/python -m woori.naver_hourly plan
.venv/Scripts/python -m woori.naver_hourly tick
.venv/Scripts/python -m woori.naver_hourly list
.venv/Scripts/python -m woori.naver_hourly export <slot-id> <new-directory>
```

`plan`은 DB 접속 없이 계산 결과만 출력한다. `tick` 1회는 다음 정각 슬롯만 다룬다. `export`는 새 폴더에 `draft.json`, `article.txt`, `thumbnail.png`를 쓴다. `--font`나 패키지 상태가 맞지 않으면 작업을 시작하기 전에 중단한다.

## 네이버 예약 등록 연결 설계

- 세 공개 블로그 ID를 고정 매핑하고 PC 스마트에디터 ONE의 로그인 세션은 전용 브라우저 프로필에 둔다. 네이버 로그인과 2단계 인증은 계정 소유자가 완료한다. UI 대상과 게시글의 블로그 ID가 매핑과 일치하는지 확인한다.
- Playwright Chromium으로 제목, 본문, 썸네일, 카테고리, 태그를 채운다. 에디터 내부 구조와 국내 시간대에 표시되는 예약 입력값을 실제 화면에서 확인한 후 접근성 역할·라벨 기반 셀렉터를 확정한다. 계정 및 외부 서비스 설정은 개발 저장소 밖에서 관리한다.
- 에디터의 예약 모드와 완성된 KST 날짜·시각을 확인한 뒤 제출한다. 네이버 측 예약 목록에서 일치하는 게시물과 시각을 확인해야 `scheduled`로 기록한다. 제출 뒤 목록으로 확인할 수 없으면 결과 미확정으로 기록하고 동일 슬롯의 자동 재제출을 중단한다.
- 운영 시 Windows 작업 스케줄러에서 정각마다 작업자를 호출한다. 작성과 브라우저 예약은 DB를 통해 전달하고, 최초 확인은 실제 블로그 매핑과 네이버 승인 범위의 예약 건수 및 시간대를 확인한 뒤 진행한다.

현재 코드에는 초안 준비까지 들어 있다. 예약 UI의 실제 블로그 매핑과 화면 확인, 예약 결과 확인, Windows 정각 트리거 연결이 남아 있다.

공식 문서 [네이버 예약 글 등록 방법](https://help.naver.com/service/5593/contents/15428?lang=ko&osType=PC) · [Playwright Python Locators](https://playwright.dev/python/docs/locators) · [Playwright 전용 프로필](https://playwright.dev/python/docs/api/class-browsertype#browser-type-launch-persistent-context)
