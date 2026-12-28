[CmdletBinding(SupportsShouldProcess=$true)]
param([switch]$Remove, [switch]$Offline, [switch]$Research, [switch]$Publish, [switch]$AutoNews, [switch]$WhenAvailable)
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
if ($AutoNews -and !$Research) { throw "AutoNews requires Research." }
if ($WhenAvailable -and (!$AutoNews -or $Publish)) { throw "WhenAvailable requires Research and AutoNews and excludes Publish." }
if ($Publish -and $env:WORLD_IN_CONTEXT_YOUTUBE -ne "1") { throw "Publishing is disabled." }
$Config = Get-Content (Join-Path $Root "automation.json") -Raw | ConvertFrom-Json
$Offset = [TimeSpan]::FromMinutes(330)
$Account = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$Principal = New-ScheduledTaskPrincipal -UserId $Account -LogonType Interactive -RunLevel Limited
$Settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$Worker = New-ScheduledTaskAction -Execute (Join-Path $Root ".venv\Scripts\pythonw.exe") -Argument "-m video_worker.phase3" -WorkingDirectory $Root
if ((!$WhenAvailable -or !(Get-ScheduledTask -TaskName "$Name-Worker" -ErrorAction SilentlyContinue)) -and $PSCmdlet.ShouldProcess("$Name-Worker","Register studio at logon")) {
    Register-ScheduledTask -TaskName "$Name-Worker" -Action $Worker -Trigger (New-ScheduledTaskTrigger -AtLogOn -User $Account) -Principal $Principal -Settings $Settings -Description "Local production API and review studio" -Force
}
if ($WhenAvailable) {
    $Logon = New-ScheduledTaskTrigger -AtLogOn -User $Account
    $Check = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(15) -RepetitionInterval (New-TimeSpan -Minutes 15)
    $Settings.RunOnlyIfNetworkAvailable = $true
    $Action = New-ScheduledTaskAction -Execute (Join-Path $Root ".venv\Scripts\pythonw.exe") -Argument "-m video_worker.daily" -WorkingDirectory $Root
    if ($PSCmdlet.ShouldProcess("$Name-Generate","Replace fixed draft hours with sign-in and availability checks")) {
        Register-ScheduledTask -TaskName "$Name-Generate" -Action $Action -Trigger @($Logon,$Check) -Principal $Principal -Settings $Settings -Description "Daily research, drafts and report while signed in" -Force
        foreach ($Suffix in "Research","Report") {
            Get-ScheduledTask -TaskName "$Name-$Suffix" -ErrorAction SilentlyContinue | Disable-ScheduledTask
        }
    }
    return
}
$Schedule = [ordered]@{Generate = [int]$Config.generation_hour_ist; Report = [int]$Config.generation_hour_ist + 2}
if ($Research) { $Schedule["Research"] = [int]$Config.generation_hour_ist - 1 }
if ($Publish) { $Schedule["Publish"] = [int]$Config.publishing_hour_ist }
foreach ($Mode in $Schedule.Keys) {
    $Arguments = "-NoProfile -NonInteractive -WindowStyle Hidden -File `"$Script`" -Mode $Mode -ResultFile scheduled-$Mode.json"
    if ($Mode -eq "Research" -and $AutoNews) { $Arguments += " -AutoNews" }
    if ($Offline -and $Mode -eq "Generate") { $Arguments += " -Offline" }
    $Action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $Arguments -WorkingDirectory $Root
    $IstClock = [DateTime]::SpecifyKind([DateTime]::Today.AddHours(($Schedule[$Mode]+24)%24), [DateTimeKind]::Unspecified)
    $LocalTime = [DateTimeOffset]::new($IstClock, $Offset).LocalDateTime
    $Trigger = New-ScheduledTaskTrigger -Daily -At $LocalTime
    if ($PSCmdlet.ShouldProcess("$Name-$Mode","Register daily task at $($LocalTime.TimeOfDay) local time")) {
        Register-ScheduledTask -TaskName "$Name-$Mode" -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Description "World in Context $Mode" -Force
    }
}
