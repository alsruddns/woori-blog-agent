"""SmartEditor ONE browser adapter for the Trend Journal pilot."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from playwright.sync_api import Locator, Page


PILOT_BLOG_ID = "min6834"
EDITOR_URL = f"https://blog.naver.com/{PILOT_BLOG_ID}/postwrite"
TITLE = "article .se-title-text .se-text-paragraph"
BODY = "article .se-component.se-text .se-text-paragraph"
DATE = 'input[readonly][class*="input_date__"]'
SUBMIT = 'button[class*="confirm_btn__"]'


class EditorBlocked(RuntimeError):
    """The visible editor does not satisfy a precondition."""


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise EditorBlocked(reason)


def assert_target(page: Page) -> None:
    parts = urlsplit(page.url)
    _require(
        f"{parts.scheme}://{parts.netloc}{parts.path}" == EDITOR_URL,
        "editor_target_or_login_unconfirmed",
    )


def _one(locator: Locator, reason: str) -> Locator:
    locator.wait_for(state="visible", timeout=7000)
    _require(locator.count() == 1, reason)
    return locator


def enter_draft(page: Page, title: str, lines: list[str], png: bytes) -> None:
    assert_target(page)
    title_field = _one(page.locator(TITLE), "title_field_ambiguous")
    _require(
        not page.get_by_text("작성 중인 글이 있습니다.", exact=True).is_visible(),
        "existing_draft_recovery_visible",
    )
    _require(title_field.inner_text().strip() in {"", "제목"}, "editor_title_not_empty")
    body = _one(page.locator(BODY), "body_field_ambiguous")
    _require(
        body.inner_text().strip() in {"", "글감과 함께 나의 일상을 기록해보세요!"},
        "editor_body_not_empty",
    )
    title_field.click()
    page.keyboard.insert_text(title)
    _require(title_field.inner_text().strip() == title, "title_entry_unconfirmed")
    body.click()
    for index, line in enumerate(lines):
        if index:
            page.keyboard.press("Enter")
        if line:
            page.keyboard.insert_text(line)
    observed = page.locator("article .se-component.se-text").all_inner_texts()
    _require(all(line in "\n".join(observed) for line in lines), "body_entry_unconfirmed")

    with page.expect_file_chooser(timeout=7000) as upload:
        page.get_by_role("button", name="사진 추가", exact=True).click()
    upload.value.set_files({"name": "thumbnail.png", "mimeType": "image/png", "buffer": png})
    image = _one(page.locator("article .se-component.se-image img"), "thumbnail_ambiguous")
    page.wait_for_function(
        "image => image.complete && image.naturalWidth > 0", arg=image.element_handle()
    )


def _date_text(value: datetime) -> str:
    return value.strftime("%Y. %m. %d")


def check_reservation(page: Page, category: str, when: datetime) -> Locator:
    assert_target(page)
    date = _one(page.locator(DATE), "reservation_date_ambiguous")
    hours = page.get_by_role("combobox", name="예약 발행 시간 선택", exact=True)
    minutes = page.get_by_role("combobox", name="예약 발행 분 선택", exact=True)
    _require(
        page.get_by_role("radio", name="예약", exact=True).is_checked()
        and page.get_by_role("radio", name="전체공개", exact=True).is_checked()
        and date.input_value().strip() == _date_text(when)
        and hours.locator("option:checked").inner_text().strip() == when.strftime("%H")
        and minutes.locator("option:checked").inner_text().strip() == when.strftime("%M")
        and page.get_by_role("button", name="카테고리 목록 버튼", exact=True).inner_text().strip()
        == category,
        "reservation_options_unconfirmed",
    )
    button = _one(page.locator(SUBMIT), "reservation_submit_ambiguous")
    _require(
        button.inner_text().strip() == "발행" and button.is_enabled(),
        "reservation_submit_unavailable",
    )
    return button


def set_reservation(
    page: Page, category: str, tags: list[str], when: datetime, now: datetime
) -> None:
    assert_target(page)
    _require(
        timedelta(minutes=2) < when - now < timedelta(hours=2)
        and when.minute == when.second == when.microsecond == 0,
        "reservation_slot_outside_window",
    )
    header = _one(page.get_by_role("button", name="발행", exact=True), "publish_settings_ambiguous")
    header.click()
    category_button = page.get_by_role("button", name="카테고리 목록 버튼", exact=True)
    if category_button.inner_text().strip() != category:
        category_button.click()
        page.get_by_text(category, exact=True).click()
    public = page.get_by_role("radio", name="전체공개", exact=True)
    if not public.is_checked():
        page.get_by_text("전체공개", exact=True).click()
    tag_field = page.get_by_role("combobox", name="태그 입력 (최대 30개)", exact=True)
    for tag in tags:
        tag_field.fill(tag)
        tag_field.press("Enter")
        page.get_by_text(f"#{tag}", exact=True).wait_for(state="visible", timeout=3000)

    page.get_by_text("예약", exact=True).click()
    date = _one(page.locator(DATE), "reservation_date_ambiguous")
    if date.input_value().strip() != _date_text(when):
        date.click()
        month = page.get_by_text(re.compile(r"^\d{4}년 \d{1,2}월$"))
        year_month = f"{when.year}년 {when.month}월"
        if month.inner_text().strip() != year_month:
            page.get_by_role("button", name="다음 달", exact=True).click()
        _require(month.inner_text().strip() == year_month, "calendar_month_unconfirmed")
        page.get_by_role("button", name=str(when.day), exact=True).click()
    page.get_by_role("combobox", name="예약 발행 시간 선택", exact=True).select_option(
        label=when.strftime("%H")
    )
    page.get_by_role("combobox", name="예약 발행 분 선택", exact=True).select_option(
        label=when.strftime("%M")
    )
    check_reservation(page, category, when)


def visible_reservation(page: Page, title: str, when: datetime) -> bool:
    """Accept only the same title and exact visible KST time in a reservation row."""
    assert_target(page)
    queue = page.get_by_role("button", name=re.compile(r"^예약 발행\s*\d+\s*건$"))
    queue.wait_for(state="visible", timeout=8000)
    queue.click()
    title_node = page.get_by_text(title, exact=True)
    matches = 0
    for node in title_node.all():
        row = node.locator("xpath=ancestor::*[self::li or self::tr][1]")
        if row.count() != 1 or not row.is_visible():
            continue
        text = row.inner_text()
        date = rf"{when.year}\s*\.\s*0?{when.month}\s*\.\s*0?{when.day}(?!\d)"
        time = rf"(?<!\d){when:%H:%M}(?!\d)"
        if re.search(date, text) and re.search(time, text):
            matches += 1
    return matches == 1
