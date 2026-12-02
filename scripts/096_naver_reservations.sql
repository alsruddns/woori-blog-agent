CREATE TABLE naver_reservations (
  slot_id uuid PRIMARY KEY REFERENCES naver_hourly_drafts(slot_id),
  draft_sha256 text NOT NULL CHECK (draft_sha256 ~ '^[0-9a-f]{64}$'),
  approved_by text NOT NULL,
  approval_reason text NOT NULL,
  approved_at timestamptz NOT NULL DEFAULT now(),
  state text NOT NULL DEFAULT 'approved'
    CHECK (state IN ('approved','submitting','scheduled','uncertain')),
  changed_at timestamptz NOT NULL DEFAULT now()
);
GRANT SELECT,INSERT ON naver_reservations TO woori_app;
GRANT UPDATE (state,changed_at) ON naver_reservations TO woori_app;
CREATE TRIGGER naver_reservation_approval_immutable
  BEFORE UPDATE OF slot_id,draft_sha256,approved_by,approval_reason,approved_at ON naver_reservations
  FOR EACH STATEMENT EXECUTE FUNCTION deny_mutation();

INSERT INTO audit_events(event_type,payload)
VALUES ('schema.naver_reservations.migrated','{"version":96}');
INSERT INTO schema_migrations(version) VALUES(96);
