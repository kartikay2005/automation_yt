# UiPath on Windows

Open [project.json](project.json) in UiPath Studio on a Windows machine with the project checkout, its Python virtual environment and FFmpeg. Restore dependencies. The robot and studio must run under the Windows account that owns this workspace and its credentials.

## Main.xaml arguments

| Argument | Direction | Value |
| --- | --- | --- |
| in_Root | In String | D:\coding\automation or the absolute project root on the robot |
| in_Mode | In String | Preflight, Report, Offline, Research, Generate, Maintain or Publish |
| out_Report | Out String | JSON with counts or check outcomes |

Run Preflight first. It is the default. The workflow waits for the PowerShell process, fails on a nonzero exit and reads the run-specific result under the ignored output/rpa directory. A passing preflight tests the local tools. MANUAL items still need evidence. Run Report next and check for reported status. Record actual robot run IDs privately for acceptance.

Use Offline to narrate complete scripts locally without external AI. Generate can use provider budgets. Research can call public sources and, only with the separate news opt-in, Gemini. Maintain only inspects abandoned partial files. Publish processes individually authorized schedules only with the YouTube opt-in. No mode approves a video.

For a published package always set in_Root. The runner must be available on the robot's own filesystem. A hosted workflow cannot reach this laptop's loopback server. Configure just one recurring trigger for each mode across both platforms and Task Scheduler. See [operating instructions](../README.md) and [acceptance](../PHASE4_RUNBOOK.md).

## Local workflow check

For an installed Studio and Robot, run the native checks in PowerShell from the repository root. See [account setup](../SETUP_WINDOWS.md). These commands stage only Main.xaml and project.json in a unique ignored build folder and leave the working project unchanged.

~~~powershell
.\rpa\Test-UiPath.ps1 -Mode Analyze
.\rpa\Test-UiPath.ps1 -Mode Pack
.\rpa\Test-UiPath.ps1 -Mode Report
.\rpa\Test-UiPath.ps1 -Mode Preflight
~~~

Analyze checks the project with the Studio CLI. Pack uses the CLI's Custom target with a local output folder. Report and Preflight each build a fresh package, run UiRobot and verify a new result file from Main.xaml. No tenant deployment takes place. Keep build and run logs private. [Studio command line](https://docs.uipath.com/studio/standalone/2026.10/user-guide/about-publishing-automation-projects) and [Robot command line](https://docs.uipath.com/robot/standalone/2026.10/admin-guide/command-line-interface).

## Compatibility check without Studio

Windows PowerShell 5.1 can run the workflow through the installed .NET Framework Windows Workflow Foundation host. Run these commands from the repository root.

~~~powershell
powershell.exe -NoProfile -NonInteractive -File .\rpa\Test-Workflow.ps1 -Mode Report
powershell.exe -NoProfile -NonInteractive -File .\rpa\Test-Workflow.ps1 -Mode Preflight
~~~

The harness maps .NET assembly references in memory, validates the VB expressions, invokes Main.xaml, waits for the shared runner and checks the returned JSON. Report uses the local summary. Preflight runs the test suite and a disposable synthetic render. Both leave the production queue unchanged. UiPath Studio compilation and native robot execution remain separate acceptance steps.
