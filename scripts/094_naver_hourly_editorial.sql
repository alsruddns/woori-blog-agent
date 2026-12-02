CREATE TABLE naver_hourly_slots (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  blog_kind text NOT NULL CHECK (blog_kind IN ('politics','economy','general')),
  publish_at timestamptz NOT NULL CHECK (publish_at = date_trunc('hour',publish_at,'Asia/Seoul')),
  subtopic text NOT NULL CHECK (length(subtopic) BETWEEN 1 AND 100),
  state text NOT NULL DEFAULT 'queued'
    CHECK (state IN ('queued','authoring','review_required','held','expired')),
  changed_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (blog_kind,publish_at)
);

CREATE TABLE naver_hourly_drafts (
  slot_id uuid PRIMARY KEY REFERENCES naver_hourly_slots(id),
  issue_key text NOT NULL UNIQUE,
  lead_source_url text NOT NULL UNIQUE,
  manuscript jsonb NOT NULL CHECK (jsonb_typeof(manuscript) = 'object'),
  evidence jsonb NOT NULL CHECK (jsonb_typeof(evidence) = 'object'),
  thumbnail_png bytea NOT NULL CHECK (octet_length(thumbnail_png) BETWEEN 1 AND 2097152),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TRIGGER naver_hourly_drafts_immutable
  BEFORE UPDATE OR DELETE OR TRUNCATE ON naver_hourly_drafts
  FOR EACH STATEMENT EXECUTE FUNCTION deny_mutation();
GRANT SELECT,INSERT ON naver_hourly_slots,naver_hourly_drafts TO woori_app;
GRANT UPDATE (state,changed_at) ON naver_hourly_slots TO woori_app;

INSERT INTO audit_events(event_type,payload)
VALUES ('schema.naver_hourly_editorial.migrated','{"version":94}');
INSERT INTO schema_migrations(version) VALUES(94);
