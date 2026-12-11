# P5-CODEX-179: Trends volume and missing quality report

- Date: 2026-12-11 (Asia/Seoul).
- Request: Prevent missing quality evaluation from blocking automatic publication of Trends items with provider volume of at least 5,000.
- Before: The automatic readiness check held all Trends versions without a static editorial report.
- After: The readiness check does not add that missing-report hold when one unambiguous observation in the imported Trends request matches its topic, region, collection slot and Blogger target and has a provider-supplied volume lower bound of at least 5,000. No quality result is invented. A missing, ambiguous, mismatched or lower bucket retains the existing behavior.
- Scope and limitation: Other publication gates, including target policy, account, duplicate, HTML, known rights or conflict checks remain. Consequently this does not implement an unconditional override of all possible reasons. Old imports/jobs are not re-enqueued.
- Files: `services/api/woori/automation_auto.py`, `services/api/tests/test_trends_volume_publication.py`, this record.
- Verification: 32 relevant tests passed, including 4,999/5,000 boundaries, unknown/mismatched observation and readiness behavior. A read-only sample of current request lineage was checked. Ruff passed. Actual Blogger publication and next service start require separate verification. Commit and service reflection are in Git history and PostgreSQL audit.
