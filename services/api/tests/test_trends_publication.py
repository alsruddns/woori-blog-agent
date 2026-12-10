from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
from typing import Any
from uuid import uuid4

import pytest
from woori import automation_controls, external_policy, publication_operation, trends_publication
from woori.publications import TrendsAutoPolicyInput
from woori.trends_publication import (
    assess_trends_article,
    claims_are_publish_verified,
    enqueue_trends_auto_jobs,
    search_description_is_publishable,
)


def test_trends_information_density_is_followup_when_core_evidence_is_present() -> None:
    item = {
        "title": "Rail timetable update", "category": "general-news",
        "sources": [{"source_id": "S1", "rights_status": "quotation_review_required"}],
        "claims": [{"claim_id": "C1", "source_ids": ["S1"],
                    "verification_status": "source_span_verified", "factual_state": "approved"}],
    }
    body = ("The ministry published a timetable update for regional rail passengers. "
            "[source:S1]\n\n") * 2
    result = assess_trends_article(item, body)
    assert result["reasons"] == []
    assert len(result["followups"]) == 2
    assert any("machine_quality_not_passed" in item["description"] for item in result["followups"])
    assert result["safe_html"]
    item["claims"][0]["verification_status"] = "unverified"
    unverified = assess_trends_article(item, body)
    assert "claims_or_sources_not_verified" not in unverified["reasons"]
    assert "claims_or_sources_not_verified" in unverified["remediation_codes"]


def test_source_free_trends_body_is_not_held_for_missing_evidence() -> None:
    item = {"title": "Regional rail timetable update", "category": "general-news", "sources": [], "claims": []}
    body = "Regional rail services have a revised timetable for the coming week. " * 3
    result = assess_trends_article(item, body)
    assert "claims_or_sources_not_verified" not in result["reasons"]
    assert "claims_or_sources_not_verified" in result["remediation_codes"]
    assert result["claims_promoted"] is False


def test_all_unverified_japan_claims_block_trends_publication() -> None:
    claims = [
        {"claim_id": f"c{index}", "source_ids": ["s1"],
         "verification_status": "unverified", "factual_state": "unverified"}
        for index in range(7)
    ]
    assert not claims_are_publish_verified(claims)


@pytest.mark.parametrize("claims", [None, [], [{}], [{"claim_id": "c1", "source_ids": ["s1"],
    "verification_status": "source_span_verified", "factual_state": "unverified"}]])
def test_empty_or_unverified_claim_sets_fail_closed(claims) -> None:
    assert not claims_are_publish_verified(claims)


def test_only_explicit_verified_claims_are_eligible() -> None:
    assert claims_are_publish_verified([
        {"claim_id": "c1", "source_ids": ["s1"],
         "verification_status": "source_span_verified", "factual_state": "approved"},
        {"claim_id": "c2", "source_ids": ["s1", "s2"],
         "verification_status": "corroborated", "factual_state": "enacted"},
    ])


def test_blogger_search_description_limit_is_150_characters() -> None:
    assert search_description_is_publishable("설명" * 30)
    assert search_description_is_publishable("a" * 150)
    assert not search_description_is_publishable("a" * 151)
    assert not search_description_is_publishable("")


def test_cn_cannot_be_added_as_unregistered_trends_region() -> None:
    with pytest.raises(ValueError):
        TrendsAutoPolicyInput(
            blog_id=uuid4(), enabled=True, allowed_geos=["CN"], daily_limit=3,
            actor_label="operator", reason="explicit policy scope validation",
            idempotency_key="trends-policy-cn-0001",
            confirmation="ENABLE TRENDS AUTO PUBLICATION",
        )


def test_trends_auto_policy_defaults_to_unlimited_and_accepts_none() -> None:
    request = TrendsAutoPolicyInput(
        blog_id=uuid4(), enabled=True, allowed_geos=["KR"], daily_limit=None,
        actor_label="operator", reason="P092 explicitly removes Trends volume caps",
        idempotency_key="trends-policy-unlimited-001",
        confirmation="ENABLE TRENDS AUTO PUBLICATION",
    )
    assert request.daily_limit is None
    assert request.publication_mode == 'draft'


def test_trends_policy_accepts_all_existing_collection_geographies_but_not_cn():
    for geo in ("DE", "VN"):
        request=TrendsAutoPolicyInput(blog_id=uuid4(),enabled=True,publication_mode="publish",
            allowed_geos=[geo],daily_limit=None,actor_label="operator",reason="Scoped approved Trend LIVE scope",
            idempotency_key="trends-policy-geo-"+geo.lower(),confirmation="ENABLE TRENDS AUTO PUBLICATION")
        assert request.allowed_geos==[geo]
    assert {"DE","VN"}.issubset(trends_publication.ALLOWED_GEOGRAPHIES)
    assert "CN" not in trends_publication.ALLOWED_GEOGRAPHIES


def test_trends_live_policy_uses_exact_six_blog_approval_without_test_post(monkeypatch):
    from woori.google_http import WRITE_SCOPE
    blog_id=uuid4()
    approval={"scope":["public_post_publish"],"approved_blog_ids":[str(blog_id)]}
    monkeypatch.setattr(external_policy,"_blogger_policy_approval",lambda:{"scope":["blogger_read"]})
    monkeypatch.setattr(external_policy,"_blogger_public_publish_approval",lambda:approval)
    monkeypatch.setattr(trends_publication,"_recent_identity_verification",lambda *_args:True)
    class Result:
        def __init__(self,row=None,rows=None): self.row=row;self.rows=rows or []
        def fetchone(self): return self.row
        def fetchall(self): return self.rows
    class Conn:
        def __init__(self): self.statements=[]
        def execute(self,query,params=None):
            self.statements.append((query,params))
            if "SELECT b.id,b.blog_id,b.language_code,b.active" in query:
                return Result({"id":blog_id,"blog_id":"verified-blogger-id","language_code":"de","active":True,
                    "oauth_connection_id":uuid4(),"connection_verified_at":"verified","test_publish_verified_at":None,
                    "oauth_status":"connected","scopes":[WRITE_SCOPE]})
            if "SELECT geo FROM trend_blog_geo_authoring" in query:return Result(rows=[{"geo":"DE"}])
            if "WHERE idempotency_key=%s" in query:return Result()
            if "ORDER BY id DESC LIMIT 1" in query:return Result()
            if "RETURNING id,created_at" in query:return Result({"id":92,"created_at":datetime.now()})
            return Result()
    conn=Conn()
    request=TrendsAutoPolicyInput(blog_id=blog_id,enabled=True,publication_mode="publish",allowed_geos=["DE"],
        daily_limit=None,actor_label="Project owner",reason="P5-CODEX-137 scoped authorized LIVE operation",
        idempotency_key="p5codex137-trends-de-001",confirmation="ENABLE TRENDS AUTO PUBLICATION")
    saved=trends_publication.record_policy(conn,request)
    assert saved["enabled"] is True and saved["publication_mode"]=="publish"
    assert any("publication.trends_public_write.approved" in str(params) for _,params in conn.statements)
    assert any("publication.trends_auto.policy_changed" in str(params) for _,params in conn.statements)
    assert not any("test_publish_verified_at=" in query for query,_ in conn.statements)


def test_trends_live_policy_rejects_blog_outside_owner_approval(monkeypatch):
    blog_id=uuid4()
    monkeypatch.setattr(external_policy,"_blogger_policy_approval",lambda:{"scope":["blogger_read"]})
    monkeypatch.setattr(external_policy,"_blogger_public_publish_approval",lambda:{
        "scope":["public_post_publish"],"approved_blog_ids":[str(uuid4())]})
    assert not trends_publication._scoped_public_approval(str(blog_id))


def test_trends_policy_needs_separate_public_write_approval(monkeypatch) -> None:
    monkeypatch.setattr(external_policy, "_blogger_policy_approval", lambda: {"scope": ["blogger_read"]})
    monkeypatch.setattr(external_policy, "_blogger_public_publish_approval", lambda: None)
    monkeypatch.setattr(external_policy, "_trends_publication_approval", lambda _blog: {"scope": ["trends_auto"]})
    with external_policy.trends_publication_context(str(uuid4())):
        assert not external_policy._blogger_operation_is_approved("blogger_public_publish")


def test_trends_policy_requires_both_explicit_public_and_trends_scope(monkeypatch) -> None:
    monkeypatch.setattr(external_policy, "_blogger_policy_approval", lambda: {"scope": ["blogger_read"]})
    blog = str(uuid4())
    monkeypatch.setattr(external_policy, "_blogger_public_publish_approval", lambda: {
        "scope": ["public_post_publish"], "approved_blog_ids": [blog]
    })
    monkeypatch.setattr(external_policy, "_trends_publication_approval", lambda _blog: {"scope": ["trends_auto"]})
    with external_policy.trends_publication_context(blog):
        assert external_policy._blogger_operation_is_approved("blogger_public_publish")


def test_authenticated_scoped_trends_consent_never_authorizes_another_lane(monkeypatch) -> None:
    blog = str(uuid4())
    monkeypatch.setattr(external_policy, "_blogger_policy_approval", lambda: {"scope": ["blogger_read"]})
    monkeypatch.setattr(external_policy, "_blogger_public_publish_approval", lambda: None)
    monkeypatch.setattr(external_policy, "_trends_public_write_approval", lambda value: {"scope": ["trends_auto"]} if value == blog else None)
    monkeypatch.setattr(external_policy, "_trends_publication_approval", lambda value: {"scope": ["trends_auto"]})
    with external_policy.trends_publication_context(blog):
        assert external_policy._blogger_operation_is_approved("blogger_public_publish")
    with external_policy.trends_publication_context(str(uuid4())):
        assert not external_policy._blogger_operation_is_approved("blogger_public_publish")
    assert not external_policy._blogger_operation_is_approved("blogger_public_publish")


class _Result:
    def __init__(self, row: Any = None, rows: list[Any] | None = None):
        self.row = row
        self.rows = rows or []

    def fetchone(self):
        return self.row

    def fetchall(self):
        return self.rows


class _TrendsEnqueueConnection:
    def __init__(self, claims: list[dict[str, Any]]):
        self.claims = claims
        self.statements: list[str] = []
        self.blog_id = uuid4()
        self.version_id = uuid4()
        self.import_id = uuid4()
        self.request_id = uuid4()
        self.topic_id = uuid4()
        self.candidate_params: Any = None

    def execute(self, query: str, params: Any = None):
        self.statements.append(query)
        if "pg_advisory_xact_lock" in query:
            return _Result()
        if "SELECT emergency_stopped FROM publication_mode_settings" in query:
            return _Result({"emergency_stopped": False})
        if "SELECT trends_auto_enabled_at FROM automation_controls" in query:
            return _Result({"trends_auto_enabled_at": datetime.fromisoformat("2026-10-31T08:30:00+09:00")})
        if "FROM trends_publication_policy_events p JOIN blogger_blogs" in query:
            return _Result(rows=[{"blog_id": self.blog_id, "language_code": "ja",
                                 "blogger_id": "123456", "enabled": True,
                                 "allowed_geos": ["JP"], "daily_limit": 3, "publication_mode": "publish",
                                 "created_at": datetime.fromisoformat("2026-10-31T08:00:00+09:00")}])
        if "SELECT DISTINCT i.id AS import_id" in query:
            return _Result(rows=[])
        if "SELECT i.*,iv.title,iv.body_markdown" in query:
            if "q.contract->>'target_blog_id'=%s" in query:
                self.candidate_params = params
            return _Result(rows=[{
                "id": self.import_id, "external_content_id": "trend-test-1",
                "generation_method": "codex_trends_export", "claims": self.claims,
                "sources": [{"source_id": "s1", "url": "https://source.example/"}],
                "seo_metadata": {"search_description": "A valid Japanese search description for this article."},
                "import_version_id": uuid4(), "version_number": 1,
                "import_hash": "a" * 64, "content_version_id": self.version_id,
                "received_at": datetime.fromisoformat("2026-10-31T09:30:00+09:00"),
                "group_id": uuid4(), "localization_id": uuid4(), "content_version": 1,
                "authoring_job_id": uuid4(), "job_type": "google_trends",
                "authoring_state": "imported_review", "authoring_evidence": {},
                "authoring_error": None, "trend_request_id": self.request_id,
                "contract": {"source_country": "JP", "target_country": "JP",
                             "target_language": "ja", "target_blog_id": str(self.blog_id),
                             "collection_slot": "2026-10-31T09:00:00+09:00"},
                "trend_topic_id": self.topic_id, "blog_record_id": self.blog_id,
                "blog_id": "123456", "blog_language": "ja", "active": True,
                "connection_verified_at": "verified", "test_publish_verified_at": "verified",
                "oauth_connection_id": uuid4(), "oauth_status": "connected",
                "scopes": ["https://www.googleapis.com/auth/blogger"],
                "machine_passed": True, "safe_html": "<p>Reviewed article</p>",
                "html_sha256": "b" * 64, "seo_checks": [],
                "content_language": "ja", "target_country": "JP",
            }])
        if "FROM trend_blog_geo_authoring" in query:
            return _Result({"1": 1})
        if "SELECT id,status FROM publishing_jobs" in query:
            return _Result()
        if "FROM content_versions WHERE group_id" in query:
            return _Result({"id": self.version_id})
        if "FROM external_content_import_review_events" in query:
            return _Result()
        if "research.source.live_document_verified" in query:
            return _Result(rows=[])
        if "SELECT event_type,payload FROM audit_events" in query:
            return _Result()
        return _Result()


def test_unverified_trends_import_is_held_without_creating_job(monkeypatch) -> None:
    claim_list = [{"claim_id": f"jp-{index}", "source_ids": ["s1"],
                   "verification_status": "unverified", "factual_state": "unverified"}
                  for index in range(7)]
    fake = _TrendsEnqueueConnection(claim_list)
    activation_time = datetime.fromisoformat("2026-10-31T08:30:00+09:00")

    @contextmanager
    def transaction():
        yield fake

    monkeypatch.setattr("woori.trends_publication.connection", transaction)
    monkeypatch.setattr(automation_controls, "read", lambda *_args, **_kwargs: {
        "auto_publishing_enabled": True, "trends_auto_publishing_enabled": True,
        "emergency_stop": False, "blogger_api_restricted": False,
        "auto_enabled_at": datetime.fromisoformat("2026-10-30T08:30:00+09:00"),
        "trends_auto_enabled_at": activation_time,
        "auto_mode": "publish", "auto_epoch": uuid4(), "trends_auto_epoch": uuid4(),
    })
    monkeypatch.setattr(publication_operation, "blogger_writes_allowed", lambda: False)
    result = enqueue_trends_auto_jobs()
    assert result == {"created": 0, "held": 1}
    assert fake.candidate_params == (fake.blog_id, activation_time, str(fake.blog_id), "ja")
    assert any("publication.auto_failure.recorded" in query for query in fake.statements)
    assert not any("INSERT INTO publishing_jobs" in query for query in fake.statements)
