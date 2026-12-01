# P5-CODEX-176: Restore login startup executable resolution

- Date: 2026-12-01 (Asia/Seoul).
- Problem: The 2026-12-01 logon startup task ran but failed all API launch attempts; consequently Dashboard and Workers were not started. P175 passed `powershell.exe` as Windows CreateProcess's explicit application name, which cannot resolve that bare filename through PATH.
- Change: The console-free launcher continues using its carefully quoted command line and `CREATE_NO_WINDOW`, but lets Windows resolve the application from the command line. This preserves worker identity and the existing no-console behavior.
- Recovery: Started API, Dashboard, Research Worker and Publication Worker through the managed scripts; HTTP health and worker heartbeats were verified. Existing scheduled tasks and publication policies were not altered.
- Files: `scripts/launch-no-console.py`, `scripts/tests/service-lifecycle.Tests.ps1`, this record.
- Verification: 38 lifecycle and stop tests passed, including a real `powershell.exe` process launched by name and its exit status. Ruff passed. The actual next Windows logon remains to be observed. Full verification and commit identity are recorded in Git and lifecycle logs.
- Remaining: Automatic article publication and provider/duplicate gates require their own live observation; this change does not assert that an article has been published.
