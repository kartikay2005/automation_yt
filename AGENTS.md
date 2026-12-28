# Agent instructions

Work in this repository on the existing Python video and publishing automation project.

## Resume
1. Read PROJECT_CONTEXT.md, PROGRESS.md, DECISIONS.md and HANDOVER.md in that order.
2. Check git status and recent commits before editing. Compare current files with the handover.
3. Preserve the existing renderer, narration and successful artifacts. Run local tests before using external APIs.
4. Update PROGRESS.md and HANDOVER.md at the end of each work session. Record decisions in DECISIONS.md when architecture changes.

## Operating rules
- Keep credentials in Windows Credential Manager or environment variables. Never print or commit keys, tokens, OAuth files, database contents or generated private artifacts.
- Use approved free models, enforce persistent budgets and avoid unnecessary live requests. Never enable billing or purchase credits.
- Keep one render at a time and the default maximum of three videos per day.
- Require human review before approving a video. Require explicit authorization for real uploads and public scheduling. Default uploads to private.
- Preserve factual sources and dates. Verify claims before publication. Never treat an RSS headline as a verified script.
- Do not build a dashboard during Phase 2. Use the shared backend for RPA integrations.
- Distinguish local, mocked and live verification. Never claim native RPA or YouTube tests succeeded without execution evidence.
