from datetime import datetime, timedelta

import pytest
from woori.naver_editor import (
    EDITOR_URL,
    EditorBlocked,
    check_reservation,
    enter_draft,
    set_reservation,
    visible_reservation,
)
from woori.naver_hourly import KST


def test_reservation_form_checks_exact_slot_and_requires_explicit_confirmation() -> None:
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import Error, sync_playwright

    when = datetime(2033, 1, 5, 8, 0, tzinfo=KST)
    prior = when - timedelta(minutes=37)
    with sync_playwright() as api:
        try:
            browser = api.chromium.launch(channel="chrome", headless=True)
        except Error as exc:
            pytest.skip(f"Local Chrome could not start: {type(exc).__name__}")
        page = browser.new_page()
        page.route(
            "**/*", lambda route: route.fulfill(content_type="text/html", body="<html></html>")
        )
        page.goto(EDITOR_URL)
        page.set_content("""
<button onclick="document.getElementById('options').hidden=false">발행</button>
<div id="options" hidden>
<button aria-label="카테고리 목록 버튼">AI·IT·테크</button>
<label><input type="radio" name="visibility" checked>전체공개</label>
<label><input type="radio" name="schedule" checked>현재</label>
<label><input type="radio" name="schedule" onclick="document.getElementById('timing').hidden=false">예약</label>
<div id="timing" hidden>
<input readonly class="input_date__test" value="2033. 01. 05">
<select aria-label="예약 발행 시간 선택"><option>07</option><option>08</option></select>
<select aria-label="예약 발행 분 선택"><option>30</option><option>00</option></select>
</div>
<button class="confirm_btn__test" onclick="document.getElementById('queue').hidden=false">발행</button>
</div>
<button id="queue" hidden onclick="document.getElementById('queue_contents').hidden=false">예약 발행 1건</button>
<ul id="queue_contents" hidden><li><span>정각 예약 테스트</span><time>2033. 01. 05 08:00</time></li></ul>
""")
        try:
            set_reservation(page, "AI·IT·테크", [], when, prior)
            assert not page.get_by_role("button", name="예약 발행 1건").is_visible()
            with pytest.raises(EditorBlocked, match="reservation_options_unconfirmed"):
                check_reservation(page, "AI·IT·테크", when + timedelta(hours=1))
            check_reservation(page, "AI·IT·테크", when).click()
            assert visible_reservation(page, "정각 예약 테스트", when)
            assert not visible_reservation(page, "정각 예약 테스트", when + timedelta(hours=1))
        finally:
            browser.close()


def test_existing_editor_recovery_prompt_does_not_modify_draft() -> None:
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import Error, sync_playwright

    with sync_playwright() as api:
        try:
            browser = api.chromium.launch(channel="chrome", headless=True)
        except Error as exc:
            pytest.skip(f"Local Chrome could not start: {type(exc).__name__}")
        page = browser.new_page()
        page.route(
            "**/*", lambda route: route.fulfill(content_type="text/html", body="<html></html>")
        )
        page.goto(EDITOR_URL)
        page.set_content("""
<article><div class="se-title-text"><p class="se-text-paragraph">기존 원고</p></div></article>
<strong>작성 중인 글이 있습니다.</strong><button>확인</button><button>취소</button>
""")
        try:
            with pytest.raises(EditorBlocked, match="existing_draft_recovery_visible"):
                enter_draft(page, "새 원고", ["샘플 본문"], b"fixture")
            assert page.get_by_text("기존 원고").is_visible()
        finally:
            browser.close()
