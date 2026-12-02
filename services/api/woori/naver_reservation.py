"""Reserve a reviewed Trend Journal draft and retain evidence of the attempt."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import UUID

import psycopg

from .db import connection
from .external_policy import (
    ExternalCallBlocked,
    authorize_naver_blog_browser,
    naver_browser_request_allowed,
)
from .naver_editor import (
    EDITOR_URL,
    PILOT_BLOG_ID,
    EditorBlocked,
    assert_target,
    check_reservation,
    enter_draft,
    set_reservation,
    visible_reservation,
)
from .naver_hourly import KST, audit
from .naver_targets import select_target

if TYPE_CHECKING:
    from playwright.sync_api import Page, Route

RESERVATION_LOCK = 813296
ROOT = Path(__file__).resolve().parents[3]
PROFILE = ROOT / ".local" / "naver" / PILOT_BLOG_ID


def filter_request(route: Route) -> None:
    req = route.request
    is_top_navigation = req.is_navigation_request() and req.frame.parent_frame is None
    if naver_browser_request_allowed(req.url, req.method, is_top_navigation):
        route.continue_()
    else:
        route.abort()


@contextmanager
def open_editor() -> Iterator[Page]:
    from playwright.sync_api import sync_playwright

    authorize_naver_blog_browser(PILOT_BLOG_ID)
    with sync_playwright() as browser:
        context = browser.chromium.launch_persistent_context(
            PROFILE,
            channel="chrome",
            headless=False,
            timezone_id="Asia/Seoul",
            locale="ko-KR",
            service_workers="block",
        )
        try:
            context.set_default_timeout(10000)
            context.route("**/*", filter_request)
            page = context.pages[0]
            page.goto(EDITOR_URL, wait_until="domcontentloaded", timeout=20000)
            yield page
        finally:
            context.close()


def candidate(conn: Any, slot_id: UUID) -> dict[str, Any]:
    row = conn.execute(
        """SELECT s.blog_kind,s.subtopic,s.target_blog_id,s.target_category,s.publish_at,
                  d.manuscript,d.thumbnail_png,r.state AS reservation_state,r.draft_sha256
           FROM naver_hourly_slots s JOIN naver_hourly_drafts d ON d.slot_id=s.id
           LEFT JOIN naver_reservations r ON r.slot_id=s.id
           WHERE s.id=%s AND s.state='review_required'""",
        (slot_id,),
    ).fetchone()
    if row is None or row["blog_kind"] != "general" or row["target_blog_id"] != PILOT_BLOG_ID:
        raise EditorBlocked("pilot_candidate_unavailable")
    try:
        target = select_target(row["blog_kind"], row["subtopic"])
    except KeyError as exc:
        raise EditorBlocked("pilot_category_unavailable") from exc
    if target != (row["target_blog_id"], row["target_category"]):
        raise EditorBlocked("pilot_target_binding_mismatch")
    row["publish_at"] = row["publish_at"].astimezone(KST)
    if row["publish_at"] <= datetime.now(KST) + timedelta(minutes=2):
        raise EditorBlocked("pilot_slot_cutoff")
    return dict(row)


def fingerprint(row: dict[str, Any]) -> str:
    data = json.dumps(
        [
            row["target_blog_id"],
            row["target_category"],
            row["publish_at"].isoformat(),
            row["manuscript"],
        ],
        ensure_ascii=False,
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(data + b"\x00" + row["thumbnail_png"]).hexdigest()


def approve(conn: Any, slot_id: UUID, actor: str, reason: str) -> None:
    if not 1 <= len(actor.strip()) <= 80 or not 5 <= len(reason.strip()) <= 240:
        raise EditorBlocked("review_actor_or_reason_invalid")
    with conn.transaction():
        row = candidate(conn, slot_id)
        digest = fingerprint(row)
        inserted = conn.execute(
            """INSERT INTO naver_reservations(slot_id,draft_sha256,approved_by,approval_reason)
               VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING slot_id""",
            (slot_id, digest, actor.strip(), reason.strip()),
        ).fetchone()
        if inserted is None:
            raise EditorBlocked("reservation_already_recorded")
        audit(conn, "review_approved", slot_id, draft_sha256=digest, target_blog_id=PILOT_BLOG_ID)


def _transition(conn: Any, slot_id: UUID, previous: str, state: str) -> None:
    with conn.transaction():
        changed = conn.execute(
            """UPDATE naver_reservations SET state=%s,changed_at=now()
               WHERE slot_id=%s AND state=%s RETURNING slot_id""",
            (state, slot_id, previous),
        ).fetchone()
        if not changed:
            raise EditorBlocked("reservation_state_changed")
        audit(conn, f"reservation_{state}", slot_id, target_blog_id=PILOT_BLOG_ID)


def _lines(draft: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    for paragraph in draft["paragraphs"]:
        refs = "".join(f"[{n}]" for n in paragraph["source_numbers"])
        lines.extend([f"{paragraph['text']} {refs}", ""])
    lines.append("자료 출처")
    lines.extend(f"[{n}] {url}" for n, url in enumerate(draft["source_urls"], 1))
    return lines


def schedule(conn: Any, slot_id: UUID) -> str:
    from playwright.sync_api import Error

    authorize_naver_blog_browser(PILOT_BLOG_ID)
    with conn.transaction():
        locked = conn.execute(
            "SELECT pg_try_advisory_lock(%s) AS locked",
            (RESERVATION_LOCK,),
        ).fetchone()
    if not locked["locked"]:
        raise EditorBlocked("reservation_browser_in_use")
    try:
        with conn.transaction():
            row = candidate(conn, slot_id)
            if row["reservation_state"] != "approved" or row["draft_sha256"] != fingerprint(row):
                raise EditorBlocked("reservation_requires_matching_review")

        when = row["publish_at"]
        category = row["target_category"]
        draft = row["manuscript"]
        with open_editor() as page:
            enter_draft(page, draft["title"], _lines(draft), row["thumbnail_png"])
            set_reservation(page, category, draft["tags"], when, datetime.now(KST))
            button = check_reservation(page, category, when)
            with conn.transaction():
                candidate(conn, slot_id)
            _transition(conn, slot_id, "approved", "submitting")
            try:
                button.click()
                if page.url.split("?", 1)[0] != EDITOR_URL:
                    page.goto(EDITOR_URL, wait_until="domcontentloaded", timeout=20000)
                confirmed = visible_reservation(page, draft["title"], when)
            except (EditorBlocked, Error):
                confirmed = False
            state = "scheduled" if confirmed else "uncertain"
            _transition(conn, slot_id, "submitting", state)
            return state
    except (EditorBlocked, Error) as exc:
        reason = str(exc) if isinstance(exc, EditorBlocked) else "editor_interaction_failed"
        with conn.transaction():
            audit(conn, "reservation_blocked", slot_id, reason=reason)
        raise EditorBlocked(reason) from exc
    finally:
        with conn.transaction():
            conn.execute("SELECT pg_advisory_unlock(%s)", (RESERVATION_LOCK,))


def dispatch(conn: Any) -> str:
    with conn.transaction():
        row = conn.execute(
            """SELECT r.slot_id FROM naver_reservations r
               JOIN naver_hourly_slots s ON s.id=r.slot_id
               WHERE r.state='approved' AND s.blog_kind='general' AND s.target_blog_id=%s
                 AND s.publish_at>now()+interval '2 minutes'
                 AND s.publish_at<now()+interval '2 hours'
               ORDER BY s.publish_at LIMIT 1""",
            (PILOT_BLOG_ID,),
        ).fetchone()
    return schedule(conn, row["slot_id"]) if row else "no_approved_draft"


def sign_in_profile() -> None:
    from playwright.sync_api import sync_playwright

    authorize_naver_blog_browser(PILOT_BLOG_ID)
    with sync_playwright() as browser:
        context = browser.chromium.launch_persistent_context(
            PROFILE,
            channel="chrome",
            headless=False,
            timezone_id="Asia/Seoul",
            locale="ko-KR",
        )
        try:
            context.pages[0].goto(EDITOR_URL, wait_until="domcontentloaded", timeout=20000)
            input("Chrome에서 min6834로 로그인한 뒤 이 터미널에서 Enter를 눌러 주세요. ")
            page = context.pages[0]
            page.goto(EDITOR_URL, wait_until="domcontentloaded", timeout=20000)
            assert_target(page)
            page.get_by_role("button", name="저장", exact=True).wait_for(state="visible")
        finally:
            context.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("sign-in", help="Open the pilot browser profile for manual sign-in")
    confirm = commands.add_parser("approve", help="Record editorial review of one immutable draft")
    confirm.add_argument("slot", type=UUID)
    confirm.add_argument("--actor", required=True)
    confirm.add_argument("--reason", required=True)
    submit = commands.add_parser(
        "schedule", help="Reserve one reviewed pilot draft in SmartEditor ONE"
    )
    submit.add_argument("slot", type=UUID)
    commands.add_parser("dispatch", help="Reserve the next reviewed general-blog slot")
    args = parser.parse_args()
    try:
        if args.command == "sign-in":
            sign_in_profile()
            return 0
        with connection() as conn:
            if args.command == "approve":
                approve(conn, args.slot, args.actor, args.reason)
                print("approved")
                return 0
            state = dispatch(conn) if args.command == "dispatch" else schedule(conn, args.slot)
            print(state)
            return int(state == "uncertain")
    except (EditorBlocked, ExternalCallBlocked) as exc:
        parser.exit(2, f"{exc}\n")
    except (psycopg.errors.UndefinedTable, psycopg.errors.UndefinedColumn):
        parser.exit(2, "Naver reservation requires schema migration 096\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
