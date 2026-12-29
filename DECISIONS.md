# Technical decisions

## 29 December 2026 — Cross-project story checks

The user requested cross-project duplicate protection. This supersedes the previous decision to rely solely on article path assignment and avoid reading the other queue during production. Keep separate keys, budgets and queues. Compare non-cancelled story metadata and scripts locally, opening existing histories read-only. Serialize intake across both projects to resolve concurrent submissions. Serialize automatic news research to check the first worker's accepted draft before the other spends text calls. Continue using the shared production lock. The other worker need not be running. If an existing database cannot be read, defer work instead of assuming the history is empty.

Check title and topic terms, normalized URLs, previously stored article hashes and text overlap. Avoid model calls for similarity scoring. Earlier pending submissions take priority. Do not delete existing videos, change existing reviews, or treat a similarity check as editorial approval.

## 29 December 2026 — One Gemini key per project

Supersedes the optional production roles below. Keep a single copy of the original worker code. Launch Project 2 in its own working directory before importing production modules. Each process uses one fixed Gemini credential for all model calls. No key rotation, pooled quotas, cross-project retries or OpenRouter calls in daily production. Preserve each project's three claims per UTC day and free model allowlist.

Assign BBC paths deterministically to avoid duplicate article processing without a central queue. Use machine-wide production and renderer locks for the laptop. Each studio has its own review opt-in. Both publish to the same configured channel only after individual confirmation. The manual schedule preview reads only the other studio's reserved release times and rechecks under a channel lock. Generation never requires the other project's database or key.

## 29 December 2026 — Separate optional drafting and audit roles

Pin a free OpenRouter model for public news only and use a second Gemini credential for the independent evidence audit. Keep a single persistent Gemini ledger and separate OpenRouter limits. Verify credentials against synthetic examples before activation, bind activation to the saved credential, and retain the pre-existing path while unconfigured. Do not rotate credentials on quota failures. Keep narration and human review unchanged.

## 29 December 2026 — Local editorial quality improvements

Preflight editorial copy and drawings locally before speech. Keep the source check and two independent news extracts. Use phrase captions aligned to estimated scene and pause boundaries, with identical timing in the exported subtitle file. Preserve the original audio and normalize only the encoded video. Use 24 fps at the existing portrait size. Cached production audio requires matching Kore voice, model and exact spoken text hash. An isolated preview can also reuse a legacy verified package with its original script and checksummed Kore metadata. No preview is eligible for publication. Review and publication permissions are unchanged.

## 29 December 2026 — Immediate release

Keep the private default in the general upload API. The dashboard uses a separate immediate release action that binds confirmation to the current review fingerprint and clears proposed times. Persist immediate intent for interrupted uploads. Require YouTube to return public visibility before recording PUBLISHED. Both release paths enforce news freshness.

## 28 December 2026 — Require Gemini Kore

Enforce the channel voice in the shared renderer for every production script. Reject alternate settings before claiming a job and require matching provider and voice metadata for cached audio. Keep synthetic demo tests separate. Archive legacy Windows reviews using terminal CANCELLED status and the reason `Archived Windows narration` so the studio can hide them while retaining files and render history.

## 28 December 2026 — Per-video public scheduling

Keep daily production separate from publishing. A local studio opt-in exposes a combined confirmation bound to the review fingerprint and release preview. Upload immediately under the shared lock with private visibility and YouTube publishAt. Check the response for the requested time. An unconfirmed upload retains its ID to prevent duplicates.

Try 13:00, 19:00 and 22:30 IST in chronological order with at least one hour of lead time, three hours between local reservations and up to three proposed releases per IST day. These are initial experiments for a mixed audience. The planner cannot see releases created directly in YouTube Studio and does not yet optimize using audience analytics.

- Use a single ordered Windows draft task with logon and repeating triggers. Persist completed stages in the existing scheduled reports, keyed to the same UTC day as the quota ledger. Keep the studio trigger independent.

- Use limited interactive Windows tasks for draft production, including on battery. Never activate publishing as part of draft setup. Save shared Gemini capacity for queued narration before attempting a new AI news draft. Defer production when the existing ledger cannot accommodate narration.

- Default to Gemini Kore for the channel. Disable automatic voice substitution unless explicitly requested. Keep replacement cuts separate and include the provider sidecar in new review manifests. Retain the Windows speech option for explicit offline previews.
- Use the existing two-call news budget for a current question, historical context, change and answer. Prefer two recent publishers. A shared term is only a discovery signal. Keep the article excerpt limit and human review requirement.

- Build the UiPath Windows package from a copy of Main.xaml and project.json in ignored output storage. Keep the Studio CLI target local. Check the robot exit code and require a fresh workflow result. File detection, compatibility checks and native execution are separate signals.
- Use Automation Anywhere Community Edition for attended runs. A separate Windows task can invoke the same worker for daily production after acceptance. Do not rely on unattended Community Edition licensing.
- Use loopback OAuth with state and PKCE for YouTube. The Windows setup helper confirms the channel locally, then saves the client and refresh token together in Credential Manager. Recheck that channel before any upload or reconciliation. Older connections need reconfirmation before transferring videos. Setup leaves the global publishing switch unchanged.

- Serialize an entire bot batch under the existing production lock. Recheck settings between claims and count existing UTC claims. Share the same runner across desktop bots and scheduled tasks. Return aggregate JSON to bots.
- Windows desktop speech is an optional local path. It skips source notes requiring remote scripting. Preserve the normal Gemini and Speechify paths and completed narration.
- Read checked scripts from the ignored output/inbox folder. Make two-publisher article drafting opt-in and limit attempts to one pair per UTC day. Require exact evidence spans, a second model pass and subsequent human review. Do not archive article bodies or automatically certify facts.
- Keep scene captions alongside full narration subtitles and scene references. Validate package hashes at production and review. Bind review to the manifest when present. Require a manifest on jobs that recorded packaging.
- Keep YouTube disabled by default. A separate operator environment opt-in makes the existing adapter usable after acceptance. Never infer video approval or upload permission from that switch. Confirm the exact public schedule and recheck news freshness at upload and resume.

- Keep the existing Pillow and FFmpeg renderer because it already produces satisfactory videos on the laptop CPU.
- Use SQLite with transactional claims and filesystem locks to prevent duplicate production. Keep storage access behind Store for a future database migration.
- Use Gemini speech by default and Speechify as fallback. Both previously succeeded in short live checks. Credentials are stored in Windows Credential Manager.
- Reserve local request and character budgets before calls. Provider account billing and remaining balance still require separate verification.
- Use sourced briefs and source notes for factual content. News headlines are research leads and require verification.
- Require human review after technical validation. Publishing needs explicit per-video authorization. Store timestamps in UTC and interpret naive scheduling times as IST.
- Use Windows Task Scheduler for local scheduling. Automation Anywhere Community Edition has restrictions on unattended runs.
- Keep the dashboard for Phase 3. Document the current API in API.md.
- Bind human approval to a SHA-256 fingerprint of the script, video, thumbnail and publishing metadata. Require renewed review after changes.
- Revoke publication authorization when the schedule changes or approval is renewed. Claim an upload transactionally against the current schedule and authorization.
- Phase 3 uses dependency-free HTML, CSS and JavaScript served on loopback alongside the shared API. Keep domain decisions on the server and tokens in page memory only.
- Phase 4 focuses on production acceptance. Offline checks never invoke live providers. Operator attestations are labeled separately from automated passes.
- Run the Phase 4 smoke job in a temporary workspace under the production lock. Use the shared Phase 2 demo command with an audible signal so the same quality gate applies.
- Serialize upload and reconciliation against the same database lock. Recover interrupted uploads only while that lock is held.
- Start the review studio at logon so the dashboard and shared JSON API are available from the same worker.
- Phase 2B keeps discovered RSS headlines in a persistent research backlog until corroborated source notes are available. Publishing and YouTube analytics are disabled during this phase.
- Supplied source notes are queued atomically with the backlog item. Structural validation does not certify claims. New renders receive estimated scene captions and a local review manifest.
- Persist production settings in the existing SQLite database. Pause stops future claims while an active render finishes. Existing queue entries retain their previous ordering.
- Wikipedia search results are stored as candidate links. Independent corroboration remains necessary before factual claims can be treated as verified.
- Record production stages separately from the existing queue states so existing records and API status values remain compatible.
- New review packages record file hashes and are integrity-checked before entering review. Existing review artifacts are left as they are.
- Generate narration in temporary storage and publish its WAV only after successful generation. Store timed storyboard, production metadata and provider-usage files in new review packages.
- Persist active-job cancellation requests and honor them at stage boundaries and during interrupted-job recovery. A render or provider request already in progress is allowed to finish.
