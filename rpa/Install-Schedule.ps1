[CmdletBinding(SupportsShouldProcess=$true)]
param([switch]$Remove, [switch]$Offline, [switch]$Research, [switch]$Publish)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Script = Join-Path $PSScriptRoot "Invoke-Workflow.ps1"
$Name = "WorldInContext"
if ($Remove) {
    foreach ($Suffix in @("Generate","Research","Publish","Report","Worker")) {
        if ($PSCmdlet.ShouldProcess("$Name-$Suffix","Unregister task")) {
            Unregister-ScheduledTask -TaskName "$Name-$Suffix" -Confirm:$false -ErrorAction SilentlyContinue
        }
    }
    return
}
if ($Offline -and ($Research -or $Publish)) { throw "Offline excludes Research and Publish." }
if ($Publish -and $env:WORLD_IN_CONTEXT_YOUTUBE -ne "1") { throw "Publishing is disabled." }
$Config = Get-Content (Join-Path $Root "automation.json") -Raw | ConvertFrom-Json
$Offset = [TimeSpan]::FromMinutes(330)
$Settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero)
$Worker = New-ScheduledTaskAction -Execute (Join-Path $Root ".venv\Scripts\python.exe") -Argument "-m video_worker.phase3" -WorkingDirectory $Root
if ($PSCmdlet.ShouldProcess("$Name-Worker","Register studio at logon")) {
    Register-ScheduledTask -TaskName "$Name-Worker" -Action $Worker -Trigger (New-ScheduledTaskTrigger -AtLogOn) -Settings $Settings -Description "Local production API and review studio" -Force
}
$Schedule = [ordered]@{Generate = [int]$Config.generation_hour_ist; Report = [int]$Config.generation_hour_ist + 2}
if ($Research) { $Schedule["Research"] = [int]$Config.generation_hour_ist - 1 }
if ($Publish) { $Schedule["Publish"] = [int]$Config.publishing_hour_ist }
foreach ($Mode in $Schedule.Keys) {
    $Arguments = "-NoProfile -NonInteractive -File `"$Script`" -Mode $Mode -ResultFile scheduled-$Mode.json"
    if ($Offline -and $Mode -eq "Generate") { $Arguments += " -Offline" }
    $Action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $Arguments -WorkingDirectory $Root
    $IstClock = [DateTime]::SpecifyKind([DateTime]::Today.AddHours(($Schedule[$Mode]+24)%24), [DateTimeKind]::Unspecified)
    $LocalTime = [DateTimeOffset]::new($IstClock, $Offset).LocalDateTime
    $Trigger = New-ScheduledTaskTrigger -Daily -At $LocalTime
    if ($PSCmdlet.ShouldProcess("$Name-$Mode","Register daily task at $($LocalTime.TimeOfDay) local time")) {
        Register-ScheduledTask -TaskName "$Name-$Mode" -Action $Action -Trigger $Trigger -Settings $Settings -Description "World in Context $Mode" -Force
    }
}
