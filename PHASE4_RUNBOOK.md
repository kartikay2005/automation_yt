# Phase 4 production acceptance

Phase 4 adds offline readiness diagnostics and an operator acceptance checklist. It does not enable billing, register tasks, approve videos or call external providers.

## Local preflight

From the repository root in PowerShell run

```powershell
.\.venv\Scripts\python.exe -m video_worker.phase4 --run-tests
.\.venv\Scripts\python.exe -m video_worker.phase4 --run-tests --smoke --json --strict
```

The checks validate configuration, installed Python packages, FFmpeg execution and SQLite integrity. The database is opened read-only for the integrity check. A missing database is skipped. Tests use local fixtures and mocks. The report contains no database rows or credentials.

`--smoke` runs one demo job through the shared production queue in a temporary workspace. It uses a synthetic audio signal, validates the rendered MP4 and thumbnail, and confirms the job stops at human review. Run it while production is idle. The temporary queue and media are removed after the check.

For bot acceptance, launch `rpa/Invoke-Workflow.ps1 -Mode Preflight` through the bot's process activity and capture its exit code and JSON report. This mode runs production-only readiness with the same tests and smoke job. Record native RPA evidence only after both bots have run in their actual runtimes. Run full strict readiness separately to include YouTube checks.

Exit code 1 indicates a failed local check. With `--strict`, exit code 2 indicates incomplete acceptance. Without strict mode, a successful local preflight can still contain MANUAL checks. Checks for executables on PATH and in standard installation folders are informational. Native execution needs its own evidence.

The [Windows Workflow Foundation check](rpa/uipath.md#local-workflow-check) also exercises Main.xaml with assembly references adapted in memory for .NET Framework. It can catch invalid activity arguments that XML parsing alone misses. Do not record native UiPath acceptance based on that harness.

## Operator acceptance

1. Verify the provider account's free-tier eligibility, quota and billing state. Never enable billing or purchase credits.
2. Check factual sources and dates, watch the finished video, and review the script, thumbnail and metadata in the studio. Approve only after human review.
3. Configure the desktop OAuth client privately outside the repository and complete consent in the user's Windows session. Obtain explicit authorization for the specific private upload. Verify the resulting video and privacy status in YouTube.
4. Obtain separate authorization before testing public scheduling. Confirm the intended time in IST and the resulting YouTube status. Skip this live test if public scheduling is not needed and leave its acceptance unrecorded.
5. Run the UiPath and Automation Anywhere workflows on the target Windows machine. Confirm the shared queue state and record actual execution results. Check unattended licensing before registering any scheduled task.
6. Obtain independent code and failure-case review. Resolve findings and record the review date.

If an upload is interrupted, inspect the existing session through the shared API. Resume only with authorization. Avoid creating a second upload while the first is unresolved.

## Recording evidence

Keep evidence outside Git in a private local file. Supply one entry per completed check using the exact report names. An example structure follows

```json
{
  "YouTube": {
    "checked_at": "2026-12-27",
    "reference": "local acceptance record"
  }
}
```

Use `--evidence path-to-private-file.json` with the preflight command. Supported names are `provider account`, `editorial review`, `YouTube`, `public scheduling`, `native RPA` and `independent review`. References are never printed. Do not put credentials, OAuth files, private video content or database exports in the evidence file.

RECORDED means an operator supplied an attestation. A human must inspect the referenced evidence before accepting production readiness. Strict mode requires all manual entries, local tests and a passing database check. If an integration is intentionally out of scope, document that decision separately and keep the strict result incomplete.
