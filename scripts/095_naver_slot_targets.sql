ALTER TABLE naver_hourly_slots
  ADD COLUMN target_blog_id text,
  ADD COLUMN target_category text,
  ADD CONSTRAINT naver_hourly_slot_target_pair CHECK (
    (target_blog_id IS NULL AND target_category IS NULL) OR (
      target_blog_id IS NOT NULL AND target_blog_id ~ '^[a-z0-9_]{2,32}$' AND
      target_category IS NOT NULL AND length(btrim(target_category)) BETWEEN 1 AND 100
    )
  );

-- Existing slots have no recorded destination. Keep them unbound and preserve all drafts.
CREATE TRIGGER naver_hourly_target_immutable
  BEFORE UPDATE OF target_blog_id,target_category ON naver_hourly_slots
  FOR EACH STATEMENT EXECUTE FUNCTION deny_mutation();

INSERT INTO audit_events(event_type,payload)
VALUES ('schema.naver_slot_targets.migrated','{"version":95}');
INSERT INTO schema_migrations(version) VALUES(95);
