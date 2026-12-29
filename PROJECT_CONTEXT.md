# Project context

## Goal
Build a Windows automation system for 30–60 second global history, politics and news Shorts using Python, UiPath and Automation Anywhere. Minimize recurring expenditure and preserve the existing video style.

## Architecture
- Two independent workers run the same pipeline. Project 1 uses the repository root and port 8766. Project 2 uses `project2/` and port 8767 via `video_worker.project2`. Each has its own Gemini key, controls, daily markers, queue and budget. See README.md for startup and limits.
- `originality.py` checks local story history across both projects using read-only comparisons. No provider requests or shared Gemini credentials are involved.
- `video_worker/app.py` renders CPU generated 720×1280 MP4s at 24 fps for editorial Shorts and 15 fps for legacy formats. `editorial.py` draws visual cards. `briefs.py` holds curated sourced stories.
- `storyboard.py` generates a storyboard from supplied source notes. `budget.py` and `queue.py` reserve provider usage in SQLite.
- `production.py` claims one job, reuses cached artifacts, invokes the renderer, validates media in `quality.py` and stops at human review.
- `phase2.py` serves the local JSON API on 127.0.0.1:8766. `youtube.py` handles OAuth, resumable uploads, scheduling and statistics. `publishing.py` requires per-video authorization.
- `research.py` ranks six curated history stories and supports a checked-script inbox. `news.py` reads public leads. Optional `crosscheck.py` pairs articles and prepares drafts for review.
- `workflow.py` coordinates RPA actions. `rpa/` contains the UiPath project, Automation Anywhere adapter, PowerShell runner and Windows Task Scheduler installer. UiPath Robot passed native Report and Preflight. Automation Anywhere device registration and native Report passed. Native Preflight remains unverified.
- `automation.json` controls budgets, daily limit and schedule hours. `API.md` documents endpoints. `README.md` explains operation.
- `phase3.py` serves the local review studio from `video_worker/dashboard/` and delegates workflow actions to the shared API.
- `phase4.py` checks local production readiness and reports operator attestations. `PHASE4_RUNBOOK.md` documents acceptance.
- Each draft task checks at sign-in and every 15 minutes while online. Research, generation and reporting run in sequence once per UTC day. A separate logon task serves each studio. This laptop enables per-video upload and scheduling with explicit confirmation in each studio. Apollo 11 was published manually and verified public.
- Gemini Kore is the only permitted narration voice for new channel videos. New news drafts require a historical connection, source checks and human review. Daily request and render limits remain in force.

## Environment
Workspace D:\coding\automation, PowerShell, Python in .venv, Intel i5-13500H, 16 GB RAM, no dedicated GPU. FFmpeg is supplied by imageio-ffmpeg. SQLite and artifacts live under ignored output/.
