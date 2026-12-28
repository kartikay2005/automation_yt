# Phase 2B implementation plan

Checkpoint e915371 preserves the prior implementation. The existing renderer, queue, narration, quality checks, review dashboard and budget ledger form the baseline. See HANDOVER.md for current verification and remaining operator acceptance. The implementation sequence below describes the original plan.

1. Disable YouTube activity and persist research leads. Keep uncorroborated leads out of production.
2. Add configured niches, source collection, source-note verification and topic planning with explicit research-required outcomes.
3. Extend production checkpoints, recovery and package manifests while reusing the renderer and narration cache.
4. Add production controls, stage visibility and operational reports to the existing dashboard and shared API.
5. Extend Windows and native RPA workflows. Verify them in their actual runtimes.
6. Run local regression and integration tests, then verify live providers and three complete jobs within confirmed free quotas. Human review remains necessary.

Acceptance requires evidence for sources, content quality, provider terms, video packages and native execution. A technical pass alone does not establish factual accuracy.

Run `python -m video_worker.phase4 --production-only --run-tests --smoke --strict` for a production-only readiness report.
