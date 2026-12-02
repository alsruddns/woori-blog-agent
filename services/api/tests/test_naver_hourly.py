import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from woori import naver_hourly, naver_reservation
from woori.db import connection
from woori.naver_authoring import DraftHeld, Manuscript, validate_manuscript
from woori.naver_editor import EditorBlocked


def test_plan_allocates_one_slot_per_blog_for_each_kst_hour() -> None:
    first = datetime(2026, 12, 2, 15, tzinfo=naver_hourly.KST)
    planned = [
        slot
        for hour in range(24)
        for slot in naver_hourly.plan(first.replace(hour=hour).astimezone(UTC))
    ]
    assert len(planned) == len({(slot["blog_kind"], slot["publish_at"]) for slot in planned}) == 72
    assert planned[-1]["publish_at"].isoformat() == "2026-12-03T00:00:00+09:00"
    assert planned[2]["subtopic"] != planned[5]["subtopic"]


def _example() -> dict[str, Any]:
    return {
        "status": "draft",
        "issue_key": "시간별 기사 생성 확인용 이슈",
        "title": "정각 발행용 테스트 기사 제목",
        "thumbnail_title": "정각 발행 테스트",
        "paragraphs": [
            {
                "text": "격리 테스트에서 원고 검증을 위해 만든 샘플입니다. 실제 기사가 아닙니다.",
                "source_numbers": numbers,
            }
            for numbers in [[1], [2], [1, 2]]
        ],
        "source_urls": ["https://example.org/release", "https://example.net/report"],
        "tags": ["검증"],
    }


def test_source_must_have_an_observed_open() -> None:
    with pytest.raises(DraftHeld, match="source_open_unconfirmed"):
        validate_manuscript(
            _example(), {"opened_urls": {"https://example.org/release": "observed"}}
        )


def test_general_pilot_does_not_enqueue_other_blogs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = _example()
    raw["issue_key"] = "종합 예약 발행 테스트용 원고"
    raw["source_urls"] = ["https://example.com/naver-test", "https://example.org/naver-test"]
    evidence = {"opened_urls": dict.fromkeys(raw["source_urls"], "observed")}

    class Clock(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> datetime:
            return datetime(2033, 1, 5, 7, 0, tzinfo=naver_hourly.KST).astimezone(tz)

    monkeypatch.setattr(naver_hourly, "datetime", Clock)
    monkeypatch.setattr(naver_reservation, "datetime", Clock)
    monkeypatch.setattr(
        naver_hourly, "author", lambda *args, **kw: (validate_manuscript(raw, evidence), evidence)
    )
    monkeypatch.setattr(naver_hourly, "thumbnail", lambda *args: b"test png bytes")

    with connection() as conn:
        assert naver_hourly.tick(conn, tmp_path, blog_kind="general") == "processed"
        target = naver_hourly.plan(Clock.now(naver_hourly.KST), blog_kind="general")[0][
            "publish_at"
        ]
        rows = conn.execute(
            "SELECT id,target_blog_id,target_category FROM naver_hourly_slots WHERE publish_at=%s",
            (target,),
        ).fetchall()
        assert len(rows) == 1 and rows[0]["target_blog_id"] == "min6834"
        assert rows[0]["target_category"] == "AI·IT·테크"
        slot_id = rows[0]["id"]
        naver_reservation.approve(conn, slot_id, "테스트 편집자", "출처와 원고 모형 검토")
        with pytest.raises(EditorBlocked, match="reservation_already_recorded"):
            naver_reservation.approve(conn, slot_id, "테스트 편집자", "승인 중복 시도 검토")
        naver_reservation._transition(conn, slot_id, "approved", "submitting")
        naver_reservation._transition(conn, slot_id, "submitting", "uncertain")
        with pytest.raises(EditorBlocked, match="reservation_state_changed"):
            naver_reservation._transition(conn, slot_id, "approved", "submitting")
    with connection() as conn:
        assert (
            conn.execute("SELECT id FROM naver_hourly_slots WHERE id=%s", (slot_id,)).fetchone()
            is None
        )


def test_queue_and_export_are_idempotent_and_rollback(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    class Clock(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> datetime:
            return datetime(2032, 1, 5, 11, 0, tzinfo=naver_hourly.KST).astimezone(tz)

    raw = _example()
    evidence = {"opened_urls": dict.fromkeys(raw["source_urls"], "observed"), "model": "fixture"}
    calls: list[str] = []

    def author(kind: str, *_args: Any, **_kwargs: Any) -> tuple[Manuscript, dict[str, Any]]:
        calls.append(kind)
        return validate_manuscript(raw, evidence), evidence

    monkeypatch.setattr(naver_hourly, "datetime", Clock)
    monkeypatch.setattr(naver_hourly, "author", author)
    monkeypatch.setattr(naver_hourly, "thumbnail", lambda *_args: b"fixture image")

    def counts(conn: Any) -> dict[str, Any]:
        return conn.execute(
            """SELECT (SELECT count(*) FROM naver_hourly_slots) AS slots,
                (SELECT count(*) FROM naver_hourly_drafts) AS drafts,
                (SELECT count(*) FROM audit_events WHERE event_type LIKE 'naver.hourly.%') AS events"""
        ).fetchone()

    with connection() as conn:
        before = counts(conn)
        assert naver_hourly.tick(conn, tmp_path) == "processed"
        assert naver_hourly.tick(conn, tmp_path) == "processed"
        assert calls == ["politics", "economy", "general"]
        assert counts(conn) == {
            "slots": before["slots"] + 3,
            "drafts": before["drafts"] + 1,
            "events": before["events"] + 9,
        }
        target = naver_hourly.plan(Clock.now(naver_hourly.KST))[0]["publish_at"]
        ready = conn.execute(
            "SELECT id FROM naver_hourly_slots WHERE publish_at=%s AND state='review_required'",
            (target,),
        ).fetchone()
        assert ready is not None
        destination = tmp_path / "review"
        naver_hourly.export(conn, ready["id"], destination)
        data = json.loads((destination / "draft.json").read_text(encoding="utf-8"))
        assert data["title"] == raw["title"] and data["review_required"] is True
        assert (destination / "thumbnail.png").read_bytes() == b"fixture image"

    with connection() as conn:
        assert counts(conn) == before
