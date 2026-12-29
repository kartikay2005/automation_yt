# World in Context automation

## Two independent Gemini projects

| | Project 1 | Project 2 |
|---|---|---|
| Review | [Studio 1](http://127.0.0.1:8766/dashboard/) | [Studio 2](http://127.0.0.1:8767/dashboard/) |
| Windows credential | `GEMINI_API_KEY` | `GEMINI_SECONDARY_API_KEY` |
| Settings and private files | `automation.json` and `output/` | `project2/automation.json` and `project2/output/` |
| Scheduled tasks | `WorldInContext-Generate` and `WorldInContext-Worker` | `WorldInContext-Project2-Generate` and `WorldInContext-Project2-Worker` |

Each process runs the original workflow using one fixed Gemini key for writing, checking and Kore speech. Each has its own queue, pause button, quotas, provider health, daily reports and checked-script inbox under its output folder. Use separate billing-disabled Google projects. Replace any keys exposed in chat. Use Windows Credential Manager and the masked **Free provider setup.pyw** for the second credential. OpenRouter stays out of production. A failed key never causes a retry with the other one.

Each project can claim up to three videos per UTC day. Each currently limits Gemini to three requests per UTC day and 30 per UTC month across text and speech, with character limits in its own config. A complete sourced script usually needs one speech request. A news draft can use two text requests before speech. Six drafts are possible when both have sufficient ready scripts and quota. The monthly limit cannot support six new narrations every day. Failed calls also count. Google limits apply independently of local settings.

Project 2 starts with three original briefs in `project2/stories.py`. Refill either inbox with distinct checked briefs as described below. Daily discovery assigns a BBC article path to one worker consistently.

### What three fresh videos cost in Gemini requests

| Input for each video | Requests per successful video | Three successful videos |
|---|---:|---:|
| Complete, sourced script | 1 for Kore | 3 |
| Supplied fact notes | 1 for the script and 1 for Kore | 6 |
| Automated news | 1 draft, 1 evidence check and 1 for Kore | 9 |

These counts assume no failures or cached audio. The last two rows span multiple days under the current limits. Automated news attempts at most one story per project per UTC day. Thirty requests per month is a local spending limit, not an account balance. A rerender with a matching verified script and cached voice needs no new speech request.

### Preventing repeated stories

Both production queues check non-cancelled stories in both local histories, including pending, failed, reviewed, scheduled and published items. They compare topics, titles, source links, article fingerprints, recurring phrases and vocabulary. The checks run locally at intake, before claiming queued work and again before narration. News also checks leads and article extracts before drafting, then the script before the audit request. A previously queued duplicate is marked cancelled with a reason before a generation slot is spent. The original item remains intact.

The other studio can be closed. The comparison reads local files without using its Gemini key. An unreadable existing history can delay work until it is available. Check both studios before release because paraphrases with very different wording can evade matching and closely related subjects can be flagged. This covers the production queues, not videos added directly in YouTube Studio.

From the repository root, use `rpa\Install-Schedule.ps1 -Project2` to register the second studio and hidden draft worker. Use `-Project2 -Remove` to unregister just those tasks. For troubleshooting run `.venv\Scripts\python.exe -m video_worker.project2 daily` or `.venv\Scripts\python.exe -m video_worker.project2 studio`. Do not run the original worker from the repository root with a substituted key. The shared hardware lock permits one batch at a time. A worker finding it busy leaves generation unfinished for the next 15-minute check.

Both studios default to review only on a fresh install. An empty `enable-review-publishing` file in the respective private output directory enables the existing per-video confirmation buttons after a studio restart. The two studios use the same configured YouTube channel. Manual scheduling reads reserved times from both studios to avoid collisions and preserves the three proposed releases per IST day. Neither daily task publishes.

The existing video renderer remains in `video_worker/app.py`, with editorial graphics in `editorial.py`. Phase 2 adds a SQLite queue, validation, provider budgets, a YouTube adapter, and local automation commands. Phase 3 adds a local review studio.

## Local video quality tools

Use **Scene preview** on a pending full brief to inspect the layout without claiming a render or calling a provider. Future editorial packages also include the stills and a quality report with opening length and editorial notes. Preview frames use estimated positions. Check actual timing and all facts before publication.

From the repository root, use the virtual environment Python with either command.

- `python -m video_worker.preview --brief path-to-checked-inbox.json` creates a contact sheet for a complete script before submission.
- `python -m video_worker.preview --job JOB_ID` renders an isolated visual revision using the original script and audio from a verified Gemini Kore package. This requires the voice metadata in the manifest. No entry is added to the publication queue. Review the local MP4 under `output/quality-preview`. Neither command makes external requests.

The renderer uses 24 fps, short spoken captions and local loudness normalization for editorial Shorts. A suspected mismatch between cached narration and spoken copy stops production. A failed layout check consumes no narration request but a claimed job still counts toward the daily render cap. For lowest cost, run the standalone preview before submitting a script. The automated news worker checks shared request capacity before pursuing a two-call draft and audit. Long prompts can still delay narration to another UTC day.

## Start here

Open the [Shorts quality guide](SHORTS_GUIDE.html) locally in a browser for a four-week production plan, a worked script, an offline Gemini budget calculator and a printable review checklist.

Follow [Windows account and runtime setup](SETUP_WINDOWS.md) for UiPath, Automation Anywhere Community Edition and the YouTube desktop client.

Double-click [Start Review.cmd](Start%20Review.cmd) to open the existing review studio. It starts a loopback worker when needed. Keep the console open while reviewing. Start Video.cmd still opens the original standalone renderer.

Both bots and Windows Task Scheduler call the same synchronous runner. From the repository root in Windows PowerShell run one of these commands.

~~~powershell
.\rpa\Invoke-Workflow.ps1 -Mode Preflight
.\rpa\Invoke-Workflow.ps1 -Mode Report
.\rpa\Invoke-Workflow.ps1 -Mode Generate
~~~

Preflight runs the local tests and a disposable synthetic render. Report is local. Generate requires online Gemini Kore narration for every channel video. Check free-tier access and usage rights before running Generate. Other voices and offline generation are disabled. A failed request stops production for that item. Cached audio requires Gemini Kore metadata. Preserve older cuts and use a fresh revision if metadata is missing.

The editorial renderer draws locally with a navy and cream base, gold history accents and teal news accents. New Gemini packages include the model and voice in the checked narration sidecar. A replacement edition has its own review and never inherits upload permission.

The worker serializes batches, counts claims against the UTC daily limit and stops on a failure or cancellation. Manual mode skips bot generation. Assisted mode processes selected jobs. Autonomous mode can also refill. Pausing prevents the next claim. The bot gets JSON counts, never the complete job record. A zero exit can mean no eligible work. Inspect status and invalid_submissions. Exit 1 requires investigation.

## Local studio

From the repository root run

```powershell
.\.venv\Scripts\python.exe -m video_worker.phase3
```

Open [the studio](http://127.0.0.1:8766/dashboard/). Stop any existing server on port 8766 first. Use `--port` to choose another port. The studio shares the Phase 2 API and database. Review the video, script, sources, thumbnail and metadata before confirming a release.

- **Approve & schedule** uploads privately and requests public release at the displayed IST time.
- **Publish now** requests public visibility immediately. YouTube processing can take time.
- **Reject** records the reason, cancels the review and preserves the local files.

Both publishing options require confirmation for each video. If visibility is unverified, inspect the existing upload in YouTube Studio before taking further action.

If `WORKER_TOKEN` is configured, enter it using API access. It stays in page memory and is cleared on reload. The server binds to loopback and checks browser origins. Keep it local. Remote deployment requires authentication, authorization and TLS. Processing and publishing actions can invoke external providers and require the same authorization as the CLI. No action runs automatically when the page opens.

## Phase 4 readiness

Run `python -m video_worker.phase4 --run-tests` from the repository root using the project virtual environment. See [the acceptance runbook](PHASE4_RUNBOOK.md) for strict checks and operator evidence.

## Phase 2B production controls

The studio's Production settings control the automation mode, preferred niches, daily limit and pause state. The daily limit currently ranges from one to three and is also capped by automation.json. Pause prevents the next claim and lets the current render finish. Autonomous refill supports six curated history topics plus sourced submissions in the preferred niches. Assisted and manual modes leave queue selection to the operator. Research leads need source notes and claim verification before use.

The Stop job control requests cancellation of an active job. It takes effect at the next production stage boundary, so an in-flight provider request or render can finish first. A cancellation request survives a worker restart.

The Research tab can search Wikipedia for candidate sources. Set WIKIMEDIA_USER_AGENT in the worker environment to an identifying application name and contact, as required by Wikimedia's API policy. Search results do not verify a claim. Review source relevance and corroborate facts independently before supplying notes.

New provider reservations are associated with their job and included in new package manifests. Earlier reservations remain in the aggregate ledger. Caption timing is estimated and needs review.

New package manifests contain SHA-256 hashes for their local artifacts. Production checks those hashes before a job enters review. Older packages created before this change do not contain hashes and remain available in their existing form.

New packages include a timed storyboard, production metadata and per-job provider usage report. Timing is estimated from available speech marks or pauses and should be reviewed.

Run `python -m video_worker.phase2 summary` for an aggregate daily production report. The PowerShell runner supports the same report through `-Mode Report`.

## Run locally

From PowerShell in `D:\coding\automation`:

```powershell
.\.venv\Scripts\python.exe -m video_worker.phase2 list
.\.venv\Scripts\python.exe -m video_worker.phase2 research --news
.\.venv\Scripts\python.exe -m video_worker.phase2 refill
.\.venv\Scripts\python.exe -m video_worker.phase2 process
.\.venv\Scripts\python.exe -m video_worker.phase2 serve
```

The server listens on 127.0.0.1:8766. The database is `output/content.sqlite3`. Each production run claims one job. The process lock protects recovery and limits concurrent renders. Three claims per UTC day are allowed by default. Interrupted production resumes cached artifacts after the next process starts. Inspect `output/<id>/quality.json`, video, script and thumbnail before approval.

Edit `automation.json` for limits and free model allowlists. The default Gemini voice and Speechify fallback were tested previously. The ledger reserves requests and characters before each call, including failures. Authentication failures open the circuit for 24 hours. Other failures open it for 15 minutes. The configured ceilings are local limits, not a guarantee of provider balance. Verify account pricing and commercial permissions before production. Speechify's API Free plan lists commercial use at https://speechify.ai/pricing. Check Gemini terms at https://ai.google.dev/gemini-api/terms and the applicable account tier. No code enables billing or purchases credits.

## Add content

Use `phase2 add path-to-brief.json` with an object containing `topic`, `category`, `audience` and optional `brief`. For a new factual topic, supply a full editorial brief following `output/<id>/script.json`, or provide `title`, `category`, `date`, `sources` and `facts` inside the brief. Each fact has `text` and a zero-based `source` index. Gemini can generate the storyboard from these notes using one additional budgeted request. News briefs require an ISO `as_of` date within seven days and two source sites. Review factual claims against sources. RSS results are leads and require editorial verification. To extend the queue without editing code, save one UTF-8 JSON object per file in output/inbox. Use a unique topic, sources_checked set to true after checking the sources, and a complete brief with 4–6 scenes citing at least two sources. See video_worker/milestones.py for examples of scene fields. Write to a temporary filename, then rename to .json. Incomplete, stale, oversized or unchecked files are skipped. The queue deduplicates topics across runs. The inbox check is an editorial attestation and does not approve the finished video. Research scores are heuristics. Channel statistics are available after OAuth and uploads.

## Optional research automation

Research mode saves BBC World leads for review. With WIKIMEDIA_USER_AGENT set it also looks for candidate links for one new lead. To enable two-publisher drafting after checking provider eligibility, set WORLD_IN_CONTEXT_AUTO_NEWS=1 for the Research process in autonomous mode with news selected. This sends public article excerpts to the allowlisted Gemini model. Leave it unset to avoid AI calls in Research.

Automated explainers favor pairs from the past 24 hours. One source can be up to 48 hours old. Shared headline terms identify candidates, without measuring social popularity. The draft opens with a current question, rewinds to a documented event, compares past and present and gives a concrete answer. The second pass must confirm evidence, historical relevance and the answer. Check for new developments before release.

The worker compares recent BBC World and Al Jazeera leads, reads only allowed publisher pages and checks for overlapping subject matter. It attempts at most one pair per UTC day, uses up to two budgeted Gemini calls and requires exact supporting excerpts per scene and a second model pass. The two passes use the same model. They cannot establish accuracy, publisher independence or editorial approval. Unmatched or unsupported stories stay in research. A draft can enter the production queue and still requires a human to verify every claim, source and date. News source checks expire after seven days.

New packages include sources.json with references, subtitles.srt with the complete narration and captions.srt with on-screen summaries. Both timings are approximate. The manifest covers all package files. Retain older packages unchanged.

## Review and publishing

YouTube is disabled by default during Phase 2B. Only after acceptance, set WORLD_IN_CONTEXT_YOUTUBE=1 in the environment of each intended worker and restart it. The switch enables controls and does not grant upload permission. Keep WORKER_TOKEN configured for a publishing worker. The following commands describe the opt-in workflow.

```powershell
.\.venv\Scripts\python.exe -m video_worker.phase2 action CONTENT_ID approve --data '{"reviewed":true}'
.\.venv\Scripts\python.exe -m video_worker.phase2 action CONTENT_ID schedule --data '{"time":"2027-01-01T18:00:00"}'
```

Use a future date. Naive times are interpreted as IST and stored in UTC. On Windows PowerShell, JSON quoting can vary by version. Use the HTTP API or PowerShell 7 if arguments are altered.

Create a Google Cloud desktop OAuth client with YouTube Data API v3 enabled. Download its client JSON to a private location outside the repository. Run `phase2 authorize-youtube path-to-client.json` with the same Python executable. The browser opens for account consent. Tokens are stored in Windows Credential Manager. The client file remains your responsibility.

An approved video can be uploaded privately with `action CONTENT_ID upload --data '{"authorize_upload":true}'`. This requires explicit authorization for the actual upload. Scheduled publication requires a future time and explicit `authorize-schedule` with `{"authorize_publication":true,"time":"2027-01-01T18:00:00+05:30"}` using the exact displayed time for that video. Run Publish mode before the authorized time. It uploads only these authorized items with YouTube's native publishAt. YouTube may restrict public visibility for unaudited API projects. After an interrupted upload use `action CONTENT_ID reconcile` to inspect the saved session. Add `{"authorize_resume":true}` to resume the same session. Never create another upload while a session is unresolved. Private uploads remain private.

## Windows and RPA

The active setup uses `./rpa/Install-Schedule.ps1 -Research -AutoNews -WhenAvailable`. Windows checks at sign-in and every 15 minutes while awake, signed in and online. The combined Generate task runs research, generation and the report in order. Completed steps are skipped until 00:00 UTC (05:30 IST). Leave the old Research and Report timers disabled. Preserve `output/rpa/scheduled-*.json` as the cycle records. A missed day does not create extra render slots. The fixed-time option below is an alternative.

Use the [UiPath project](rpa/uipath.md) and [Automation Anywhere adapter](rpa/automation-anywhere.md). Both use the project virtual environment and the shared SQLite queue. One possible division is UiPath for Research and Automation Anywhere for Generate and Report. Use one scheduler per mode.

Preview the signed-in Windows draft schedule with `./rpa/Install-Schedule.ps1 -Research -AutoNews -WhatIf`. The AutoNews option enables the two-source check for scheduled research. Pending jobs take priority over new AI drafts. The schedule can run on battery. Omit -WhatIf only to register. The worker starts at logon. Generate runs daily at the configured IST hour, Report two hours later. Online installations can opt into -Research one hour before generation and -Publish at the configured publishing hour. Publish requires the YouTube opt-in in both installer and task environments. Offline excludes those two switches. Registration updates selected tasks only. Use -Remove to remove this project's tasks before changing modes. The computer must be awake and the Windows account available for local production.

## Verification

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
```

The existing video regression tests and queue tests run locally. A real Berlin Wall production job was rendered with Gemini and passed FFmpeg validation. The first historical job reused an existing video and audio. Local installation and live verification status are tracked separately in HANDOVER.md.

## Phase 3 interface

See [API.md](API.md) for the shared JSON interface. The studio also serves `GET /jobs/{id}/quality` for the local technical report. Remote access requires a secured deployment with TLS, identity, authorization and audit controls.
