# Automation Anywhere on Windows

Use the same checkout and Windows account as the Python worker. The checked-in [Python adapter](automation_anywhere.py) is executable code for a Task Bot. A native bot still needs to be created in the target Control Room and run on a registered device.

1. Create a Task Bot with an input string mode defaulting to Preflight and an output string report.
2. In Python Script, open the local file D:\coding\automation\rpa\automation_anywhere.py as a script session. For hosts that copy the file or omit __file__, set the runner environment variable WORLD_IN_CONTEXT_ROOT to D:\coding\automation.
3. Execute function run with the single mode string. Capture the JSON string in report. Close the session in a finally block. Propagate adapter exceptions as bot failures.
4. Parse report as JSON. For Preflight inspect checks and record manual items separately. For Report expect reported. For Generate or Offline route review_required to a person. Treat paused, manual, daily_limit, empty and pending as stop conditions. Do not loop on failed, quota_exhausted or cancelled. Inspect invalid_submissions for rejected inbox files.
5. Record actual bot run evidence privately. Keep log output limited to aggregate results.

The supported mode names match [UiPath](uipath.md). Offline uses local Windows speech. Publish requires the separate YouTube switch and per-video permission. If a bot times out, inspect the shared worker before retrying.

## Alternative process action

Run powershell.exe with the following arguments and wait for completion.

~~~text
-NoProfile -NonInteractive -File "D:\coding\automation\rpa\Invoke-Workflow.ps1" -Mode Preflight -ResultFile aa-check.json
~~~

Check exit code zero before reading output\rpa\aa-check.json. Use a unique filename for simultaneous invocations. For offline production select -Mode Generate -Offline. Use a timeout of at least two hours for production. The bot never needs API keys or OAuth data.

The Python-to-PowerShell handoff was tested locally. A native Control Room execution has not been verified.

When automatic research returns research_required, inspect the optional reason. A missing recent pair or insufficient source overlap needs better reporting. Evidence mismatches and rejected audits must remain out of production. The worker permits one automatic story attempt per UTC day. Leave rejected leads available for editorial research.
