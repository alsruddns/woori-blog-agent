# P5-CODEX-177: Restore login startup after schema migration

- Date: 2026-12-10 (Asia/Seoul).
- Cause: The enabled login task correctly refused to start commit `a37df90` because it was not validated; reflection refused validation because the operations database was at schema 93 while the checked-in version required 96.
- Owner authorized migrations 94–96. A new `woori_blog_agent` custom-format backup was created and its archive catalog verified before migration: `backups/20261210T002952Z.dump`, SHA-256 `11c0798fa8251055c22e6c91bce989adb3c287b2fbb6b79626de58afa4a7a0b6`. A full restore rehearsal was not performed.
- Migrations ran through the existing transactional migration tool; `--status` reported schema 96. Isolated Naver tests passed 6/6; lifecycle tests passed 38/38; Ruff, mypy and production Dashboard build passed. Pytest reported a cache permission warning without test failure.
- Reflection validation succeeded. The first restart phase refused a stale API manifest PID; no process was killed. The managed startup coordinator then started API, Dashboard and both Workers; both HTTP health checks returned 200 and worker heartbeats were fresh.
- The existing enabled login task was manually triggered after recovery and completed with result 0, confirming idempotent task execution with running services. A real future Windows logon was not observed. Existing publication controls and schedules were not changed.
- Files: this development record; operational changes are audited in PostgreSQL. Code version `a37df90` was validated; the record commit is available in Git history.
- Remaining: Monitor the next actual login and separately verify a new automatic publication. Future runtime changes must again be validated, and schema-dependent changes must have their required migrations applied before authorization.
