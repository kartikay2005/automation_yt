# Local API

Start with `python -m video_worker.phase2 serve`. Base URL is http://127.0.0.1:8766. Request and response bodies use JSON.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | /health | Worker health and daily limit |
| GET | /jobs | List content and metadata |
| GET | /jobs/{id} | Retrieve status, paths and metadata |
| GET | /jobs/{id}/video | Download the MP4 |
| GET | /jobs/{id}/script | Download the storyboard |
| GET | /jobs/{id}/thumbnail | Download the thumbnail |
| GET | /jobs/{id}/quality | Read the technical report when using the Phase 3 server |
| POST | /jobs | Create content with topic, category, audience and optional brief |
| POST | /process | Claim and process one pending job |
| POST | /jobs/{id}/approve | Set reviewed to true after human review of the video, script, thumbnail and metadata |
| POST | /jobs/{id}/reject | Supply reason to cancel review |
| POST | /jobs/{id}/cancel | Cancel an eligible job |
| POST | /jobs/{id}/retry | Retry a failed or quota exhausted job |
| POST | /jobs/{id}/schedule | Set time as ISO timestamp, default IST |
| POST | /jobs/{id}/upload | Set authorize_upload to true, private_test defaults to true |
| POST | /jobs/{id}/authorize-schedule | Set authorize_publication to true after approval and scheduling. Supply time to confirm the displayed ISO timestamp |
| POST | /jobs/{id}/reconcile | Inspect upload session, optionally authorize_resume |
| GET | /jobs/{id}/logs | Content events |
| GET | /logs | Recent events |
| GET | /quotas | Local usage and provider health |
| GET | /research | Curated topic suggestions |
| GET | /analytics | Read YouTube video statistics for uploaded videos |

POST requests require a JSON object, including an empty object for /process. Production is synchronous for /process. A client should use a long timeout and poll the job list after connection loss. The server never automatically approves video quality. Upload session URLs are omitted from API responses.

Phase 2B defaults to disabling YouTube authorization, uploads, reconciliation, analytics and scheduled publication. GET /health reports publishing_enabled. Only an operator opt-in through WORLD_IN_CONTEXT_YOUTUBE=1 enables the integration. Individual actions still require permission. GET /backlog returns persisted research leads. POST /backlog/discover fetches the configured BBC feed and saves leads as RESEARCH_REQUIRED. Leads require corroborated notes before production.

POST /backlog/{id}/queue accepts a notes object following example-notes.json and an optional audience. The notes category must match the lead niche. The operation validates structure and queues the lead atomically. Reviewers remain responsible for checking claims against the supplied sources.

GET /production-settings returns persistent mode, niches, daily limit and pause state. POST /production-settings accepts any subset of those fields. Modes are manual, assisted and autonomous. Autonomous refill selects curated history and checked, complete scripts from output/inbox matching configured niches. Manual and assisted modes do not refill the queue automatically. Pause prevents new claims while allowing a current render to finish. The daily limit can be set from one to three and is also capped by automation.json.

GET /production-plan forecasts up to seven days of already queued work in creation order. It subtracts claims already used today, caps settings by automation.json and returns no slots when paused. It does not register tasks.

Job responses include the most recently recorded production stage. The job log records stage changes. If production is interrupted, the last stage remains visible until the job is claimed again.

Cancelling an active job records a request and stops it at the next stage boundary. A render or provider request already running may finish first. Job responses include cancel_requested. Recovery after interruption honors a pending cancellation.

GET /production-summary and `python -m video_worker.phase2 summary` report daily UTC event counts, queue totals, provider usage and output storage.

The Phase 3 server exposes GET /jobs/{id}/manifest and GET /jobs/{id}/captions for new review packages. Older jobs without these files return 404.

Version 2 adds /jobs/{id}/sources for the scene source record and /jobs/{id}/subtitles for estimated full narration SRT. New review packages also provide /jobs/{id}/storyboard, /jobs/{id}/production and /jobs/{id}/provider-usage on the Phase 3 server.

POST /backlog/{id}/sources searches English Wikipedia for source candidates, and GET on the same path lists saved results. Set WIKIMEDIA_USER_AGENT in the worker environment to identify the application and provide contact information. Search matches require relevance checks and independent corroboration. They do not mark a lead verified or queue it.

Approval records a fingerprint of the reviewed artifacts and metadata. Changed artifacts require another human review and approval. Previously approved jobs without a fingerprint also require review and approval again. Changing the schedule or renewing approval clears publication authorization. A scheduled upload requires a new explicit authorization for the current schedule.

Job responses expose an `upload_pending` flag when an unresolved upload session exists. Session URLs remain private. Start the local studio and shared API with `python -m video_worker.phase3`.

The review studio displays IST and requires confirmation for publishing actions. Retain loopback binding. Local paths are returned for the Windows worker.
