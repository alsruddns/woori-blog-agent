from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from woori.automation_auto import verified_high_volume_trends


class Connection:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, query, params):
        assert "trend_topic_memberships" in query
        assert "source_observation_ids" in query
        assert "source_country" in query
        assert len(params) == 2
        return self

    def fetchall(self):
        return self.rows


@pytest.mark.parametrize(("volume", "expected"), [(4999, False), (5000, True), (None, False)])
def test_volume_threshold_uses_observed_lower_bound(volume, expected):
    now = datetime.now(UTC)
    row = {"id": uuid4(), "source_volume_lower_bound": volume,
           "slot_at": now, "collection_slot": now.isoformat()}
    assert verified_high_volume_trends(Connection([row]), uuid4(), uuid4()) is expected


def test_missing_mismatched_or_ambiguous_observations_do_not_qualify():
    now = datetime.now(UTC)
    row = {"id": uuid4(), "source_volume_lower_bound": 5000,
           "slot_at": now, "collection_slot": (now + timedelta(hours=1)).isoformat()}
    assert not verified_high_volume_trends(Connection([]), uuid4(), uuid4())
    assert not verified_high_volume_trends(Connection([row]), uuid4(), uuid4())
    row["collection_slot"] = now.isoformat()
    assert not verified_high_volume_trends(Connection([row, dict(row)]), uuid4(), uuid4())


@pytest.mark.parametrize(("high_volume", "expected_hold"), [(True, False), (False, True)])
def test_missing_quality_report_only_bypassed_for_proven_volume(monkeypatch, high_volume, expected_hold):
    from woori import (
        automation_auto,
        publication_discards,
        publication_origin,
        publications,
        trends_publication,
    )
    version, blog = uuid4(), uuid4()
    row = {"group_id": uuid4(), "localization_id": uuid4()}
    monkeypatch.setattr(publications, "_candidate", lambda *_: row)
    monkeypatch.setattr(publication_discards, "discarded", lambda *_: False)
    monkeypatch.setattr(publication_origin, "classify", lambda *_: {"kind": "google_trends"})
    monkeypatch.setattr(trends_publication, "validate_trends_job", lambda *_: {"reasons": []})
    monkeypatch.setattr(publications, "_manual_publication_snapshot", lambda *_a, **_k: {"blockers": []})
    monkeypatch.setattr(automation_auto, "verified_high_volume_trends", lambda *_: high_volume)

    class Result:
        def __init__(self, value): self.value = value
        def fetchone(self): return self.value

    class ReadinessConnection:
        def execute(self, query, _params):
            return Result(None if "editorial_quality_reports" in query else {"id": version})

    _, _, reasons = automation_auto.readiness(ReadinessConnection(), version, blog)
    assert ("quality_review_required" in reasons) is expected_hold
