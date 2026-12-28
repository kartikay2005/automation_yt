param(
    [ValidateSet("Generate","Research","Report","Maintain","Preflight","Publish")]
    [string]$Mode="Preflight",
    [switch]$Offline,
    [switch]$AutoNews,
    [string]$ResultFile
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$Code = 1
try {
    if ($Offline -and $Mode -in @("Research","Publish")) { throw "Online mode requested" }
    if ($AutoNews -and $Mode -ne "Research") { throw "AutoNews requires Research" }
    if ($AutoNews) { $env:WORLD_IN_CONTEXT_AUTO_NEWS = "1" }
    if ($Offline -and $Mode -eq "Generate") { throw "Generation requires online Gemini Kore narration." }
    if ($Mode -eq "Preflight") {
        $Lines = & $Python -m video_worker.phase4 --production-only --run-tests --smoke --json
    } else {
        $Lines = & $Python -m video_worker.workflow $Mode
    }
    $Code = $LASTEXITCODE
    $Report = ($Lines -join [Environment]::NewLine) | ConvertFrom-Json
    if ($null -eq $Report) { throw "Empty worker response" }
    $Json = $Report | ConvertTo-Json -Depth 10 -Compress
    if ($ResultFile) {
        $Output = Join-Path $Root "output\rpa"
        if ($ResultFile -notmatch '^[A-Za-z0-9_-]{1,64}\.json$') { throw "Invalid result filename" }
        New-Item -ItemType Directory -Force -Path $Output | Out-Null
        $File = Join-Path $Output $ResultFile
        $Temp = Join-Path $Output ([Guid]::NewGuid().ToString() + ".tmp")
        [IO.File]::WriteAllText($Temp, $Json, [Text.UTF8Encoding]::new($false))
        if ([IO.File]::Exists($File)) { [IO.File]::Replace($Temp, $File, [NullString]::Value) }
        else { [IO.File]::Move($Temp, $File) }
    }
    Write-Output $Json
} catch {
    Write-Output '{"status":"failed","error_type":"RunnerError"}'
    exit 1
}
exit $Code
