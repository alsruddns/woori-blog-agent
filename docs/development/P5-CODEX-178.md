# P5-CODEX-178: Auto publication with missing source review

- Date: 2026-12-10 (Asia/Seoul).
- Request: Do not block automatic publication solely because source materials or their verification are unavailable.
- Before: Trends assessment treated source absence as a blocker when determining usable body; scheduled and Trends sanitization required two substantive blocks even when source review was the only missing information.
- After: A sanitized, sufficiently long one-block body can qualify in the automatic Trends and scheduled paths without source evidence. Missing evidence remains a follow-up and is never marked verified. Existing source sanitization, explicit conflicts and known rights restrictions, valid content, source-specific settings, occurrence cutoffs, target, OAuth, duplicate checks, quota and wire admission remain separate gates. Existing Jobs are not replayed or bulk re-enqueued by this change.
- Files: `services/api/woori/trends_publication.py`, `services/api/woori/publication_worker.py`, `services/api/woori/content_imports.py`, related Trends and scheduled tests, this record.
- Validation: 103 relevant tests passed and Ruff passed. Five isolated Trends enqueue fixtures and one fake were updated to match current activation and query contracts; the original tests failed identically on the prior code. Auto publication of a source-free article against actual Blogger is not verified by these tests.
- Remaining: Source-free scheduled imports must first meet their existing import contract; the request changes automatic publication eligibility, not the authoring/import schema. See Git history for commit and operational audit for service reflection.
