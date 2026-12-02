"""Standalone worker for the three Korean Naver editorial queues."""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timedelta
from importlib.util import find_spec
from pathlib import Path
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

import psycopg
from psycopg.types.json import Jsonb

from .db import connection
from .naver_authoring import DESKS, DraftHeld, author, default_font, thumbnail
from .naver_targets import public_blog_url, select_target

KST = ZoneInfo("Asia/Seoul")
AUTHORING_CUTOFF = timedelta(minutes=5)
WORKER_LOCK = 813294
PAUSE_CODES = {
    "codex_usage_limit",
    "codex_billable_credentials_present",
    "codex_chatgpt_login_required",
    "codex_auth_failed",
    "codex_not_installed",
    "codex_config_unsupported",
}


def plan(now: datetime, *, blog_kind: str | None = None) -> list[dict[str, Any]]:
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("timezone_required")
    target = now.astimezone(KST).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    schedule = []
    for kind, (_, rotation, _) in DESKS.items():
        if blog_kind is not None and kind != blog_kind:
            continue
        subtopic = rotation[target.hour % len(rotation)]
        blog_id, category = select_target(kind, subtopic)
        schedule.append(
            {
                "blog_kind": kind,
                "publish_at": target,
                "subtopic": subtopic,
                "target_blog_id": blog_id,
                "target_category": category,
            }
        )
    return schedule


def audit(conn: Any, event: str, slot_id: UUID, **details: Any) -> None:
    conn.execute(
        "INSERT INTO audit_events(event_type,payload) VALUES (%s,%s)",
        (f"naver.hourly.{event}", Jsonb({"slot_id": str(slot_id), **details})),
    )


def mark(conn: Any, slot_id: UUID, state: str, **details: Any) -> None:
    conn.execute(
        "UPDATE naver_hourly_slots SET state=%s,changed_at=now() WHERE id=%s",
        (state, slot_id),
    )
    audit(conn, state, slot_id, **details)


def enqueue(conn: Any, schedule: list[dict[str, Any]]) -> None:
    for item in schedule:
        row = conn.execute(
            """INSERT INTO naver_hourly_slots
                 (blog_kind,publish_at,subtopic,target_blog_id,target_category)
               VALUES (%(blog_kind)s,%(publish_at)s,%(subtopic)s,%(target_blog_id)s,%(target_category)s)
               ON CONFLICT (blog_kind,publish_at) DO NOTHING RETURNING id""",
            item,
        ).fetchone()
        if row:
            audit(
                conn,
                "queued",
                row["id"],
                blog_kind=item["blog_kind"],
                subtopic=item["subtopic"],
                target_blog_id=item["target_blog_id"],
                target_category=item["target_category"],
                publish_at=item["publish_at"].isoformat(),
            )


def _prepare_slot(conn: Any, row: dict[str, Any], target: datetime, font: Path) -> str | None:
    slot_id = row["id"]
    cutoff = target - AUTHORING_CUTOFF
    with conn.transaction():
        remaining = (cutoff - datetime.now(KST)).total_seconds()
        if remaining < 60:
            mark(conn, slot_id, "expired", reason="editorial_cutoff")
            return None
        prior = conn.execute(
            """SELECT issue_key,manuscript->>'title' AS title,lead_source_url
               FROM naver_hourly_drafts ORDER BY created_at DESC LIMIT 72"""
        ).fetchall()
        mark(conn, slot_id, "authoring")

    try:
        manuscript, evidence = author(
            row["blog_kind"],
            row["subtopic"],
            target,
            prior,
            cancelled=lambda: datetime.now(KST) >= cutoff,
            timeout=min(600, remaining - 15),
        )
        png = thumbnail(row["blog_kind"], manuscript.thumbnail_title, target, font)
    except DraftHeld as exc:
        code = str(exc) if re.fullmatch(r"[a-z0-9_]{1,80}", str(exc)) else "authoring_error"
        with conn.transaction():
            mark(conn, slot_id, "held", reason=code)
        return code
    except (ValueError, OSError, TypeError, RuntimeError) as exc:
        with conn.transaction():
            mark(conn, slot_id, "held", reason=type(exc).__name__)
        return None

    with conn.transaction():
        if datetime.now(KST) >= cutoff:
            mark(conn, slot_id, "expired", reason="editorial_cutoff")
            return None
        inserted = conn.execute(
            """INSERT INTO naver_hourly_drafts
                 (slot_id,issue_key,lead_source_url,manuscript,evidence,thumbnail_png)
               VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING slot_id""",
            (
                slot_id,
                manuscript.issue_key,
                manuscript.source_urls[0],
                Jsonb(manuscript.model_dump()),
                Jsonb(evidence),
                png,
            ),
        ).fetchone()
        if not inserted:
            mark(conn, slot_id, "held", reason="duplicate_issue_or_lead_source")
            return None
        mark(
            conn,
            slot_id,
            "review_required",
            issue_key=manuscript.issue_key,
            model=evidence.get("model"),
            execution_id=evidence.get("execution_id"),
            source_count=len(manuscript.source_urls),
        )
    return None


def tick(conn: Any, font: Path, *, blog_kind: str | None = None) -> str:
    with conn.transaction():
        locked = conn.execute(
            "SELECT pg_try_advisory_lock(%s) AS locked", (WORKER_LOCK,)
        ).fetchone()
        if not locked["locked"]:
            return "already_running"
    try:
        schedule = plan(datetime.now(KST), blog_kind=blog_kind)
        target = schedule[0]["publish_at"]
        expected = {row["blog_kind"]: row for row in schedule}
        with conn.transaction():
            for row in conn.execute(
                "SELECT id FROM naver_hourly_slots WHERE state='authoring' AND blog_kind=ANY(%s)",
                (list(expected),),
            ).fetchall():
                mark(conn, row["id"], "held", reason="interrupted_worker")
            for row in conn.execute(
                """SELECT id FROM naver_hourly_slots WHERE state='queued' AND publish_at<%s
                   AND blog_kind=ANY(%s)""",
                (target, list(expected)),
            ).fetchall():
                mark(conn, row["id"], "expired", reason="missed_slot")
            enqueue(conn, schedule)
            slots = conn.execute(
                """SELECT id,blog_kind,subtopic,target_blog_id,target_category FROM naver_hourly_slots
                   WHERE state='queued' AND publish_at=%s AND blog_kind=ANY(%s)""",
                (target, list(expected)),
            ).fetchall()
        by_blog = {row["blog_kind"]: row for row in slots}
        # Give each desk a turn at the start when the model is slow or a quota is exhausted.
        order = list(DESKS)
        offset = target.hour % len(order)
        for kind in order[offset:] + order[:offset]:
            if kind not in by_blog:
                continue
            slot = by_blog[kind]
            if any(
                slot[key] != expected[kind][key]
                for key in ("subtopic", "target_blog_id", "target_category")
            ):
                with conn.transaction():
                    mark(conn, slot["id"], "held", reason="target_binding_missing_or_changed")
                continue
            code = _prepare_slot(conn, slot, target, font)
            if code in PAUSE_CODES:
                return code
        return "processed"
    finally:
        with conn.transaction():
            conn.execute("SELECT pg_advisory_unlock(%s)", (WORKER_LOCK,))


def export(conn: Any, slot_id: UUID, destination: Path) -> None:
    row = conn.execute(
        """SELECT draft.manuscript,draft.thumbnail_png,slot.blog_kind,slot.publish_at,slot.subtopic,
                  slot.target_blog_id,slot.target_category
           FROM naver_hourly_drafts draft JOIN naver_hourly_slots slot ON slot.id=draft.slot_id
           WHERE slot.id=%s AND slot.state='review_required'""",
        (slot_id,),
    ).fetchone()
    if row is None:
        raise SystemExit("검토할 초안이 없습니다.")
    draft = row["manuscript"]
    header = {
        "slot_id": str(slot_id),
        "blog_kind": row["blog_kind"],
        "subtopic": row["subtopic"],
        "target_blog_id": row["target_blog_id"],
        "target_blog_url": public_blog_url(row["target_blog_id"]),
        "target_category": row["target_category"],
        "publish_at": row["publish_at"].astimezone(KST).isoformat(),
        "review_required": True,
    }
    destination.mkdir(parents=True, exist_ok=False)
    (destination / "draft.json").write_text(
        json.dumps({**header, **draft}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    paragraphs = [
        paragraph["text"] + " " + "".join(f"[{n}]" for n in paragraph["source_numbers"])
        for paragraph in draft["paragraphs"]
    ]
    sources = "\n".join(f"[{n}] {url}" for n, url in enumerate(draft["source_urls"], 1))
    tags = " ".join(f"#{tag}" for tag in draft["tags"])
    (destination / "article.txt").write_text(
        "\n\n".join([draft["title"], *paragraphs, sources, tags]) + "\n",
        encoding="utf-8",
    )
    (destination / "thumbnail.png").write_bytes(row["thumbnail_png"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    planner = commands.add_parser("plan", help="Print next-hour KST slots without starting work")
    planner.add_argument("--blog", choices=DESKS)
    run = commands.add_parser("tick", help="Prepare review drafts for next-hour slots")
    run.add_argument("--blog", choices=DESKS)
    run.add_argument("--font", type=Path, default=default_font(), help="Korean TrueType font")
    commands.add_parser("list", help="Show the latest editorial slots")
    deliver = commands.add_parser("export", help="Export an immutable draft for review")
    deliver.add_argument("slot", type=UUID)
    deliver.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.command == "plan":
        schedule = plan(datetime.now(KST), blog_kind=args.blog)
        for slot in schedule:
            slot["publish_at"] = slot["publish_at"].isoformat()
            slot["target_blog_url"] = public_blog_url(slot["target_blog_id"])
        print(json.dumps(schedule, ensure_ascii=False))
        return 0
    if args.command == "tick" and (not args.font.is_file() or find_spec("PIL") is None):
        parser.error("tick requires woori-blog-agent[naver] and a Korean TrueType font")
    try:
        with connection() as conn:
            if args.command == "tick":
                result = tick(conn, args.font, blog_kind=args.blog)
                print(result)
                return int(result in PAUSE_CODES)
            if args.command == "export":
                export(conn, args.slot, args.directory)
                return 0
            rows = conn.execute(
                """SELECT s.id,s.blog_kind,s.publish_at,s.subtopic,s.state,s.target_blog_id,
                          s.target_category,r.state AS reservation_state
                   FROM naver_hourly_slots s LEFT JOIN naver_reservations r ON r.slot_id=s.id
                   ORDER BY s.publish_at DESC,s.blog_kind LIMIT 72"""
            ).fetchall()
    except (psycopg.errors.UndefinedTable, psycopg.errors.UndefinedColumn):
        parser.error("Naver editorial queue requires schema migrations through 096")
    for item in rows:
        item["publish_at"] = item["publish_at"].astimezone(KST).isoformat()
        item["target_blog_url"] = public_blog_url(item["target_blog_id"])
    print(json.dumps(rows, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
