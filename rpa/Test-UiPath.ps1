# Windows Studio CLI. Only package to an isolated local folder. Never deploy to a tenant.
[CmdletBinding()]
param([ValidateSet("Analyze","Pack","Report","Preflight")][string]$Mode = "Analyze")
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
function Find-UiPathProgram([string]$Component, [string]$FileName) {
    foreach ($Base in @("$env:LOCALAPPDATA\Programs", $env:ProgramFiles)) {
        $Candidates = Get-ChildItem "$Base\UiPathPlatform\$Component\*\$FileName","$Base\UiPath\Studio\$FileName" -File -ErrorAction SilentlyContinue
        $Program = $Candidates | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($Program) { return $Program.FullName }
    }
    throw "Could not find $FileName. Finish UiPath installation first."
}

$Studio = Find-UiPathProgram "Studio" "UiPath.Studio.CommandLine.exe"
$Run = Join-Path $Root ("output\rpa\build-" + [Guid]::NewGuid().ToString("N"))
$Source = Join-Path $Run "source"
$Feed = Join-Path $Run "packages"
New-Item -ItemType Directory -Path $Source, $Feed | Out-Null
foreach ($File in @("Main.xaml", "project.json")) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $File) -Destination $Source
}
$Project = Join-Path $Source "project.json"
if ($Mode -eq "Analyze") {
    & $Studio analyze --project-path $Project *> (Join-Path $Run "analyze.log")
    if ($LASTEXITCODE -ne 0) { throw "Studio analysis failed. Inspect $Run\analyze.log locally." }
    Write-Output "Studio analysis completed. Check warnings locally in $Run\analyze.log"
    return
}

& $Studio publish --project-path $Project --target Custom --feed $Feed *> (Join-Path $Run "build.log")
$Code = $LASTEXITCODE
$Packages = @(Get-ChildItem -LiteralPath $Feed -Filter "*.nupkg" -File -Recurse)
if ($Code -ne 0 -or $Packages.Count -ne 1) { throw "Local package build failed. Inspect $Run\build.log locally." }
Write-Output "Local Studio package built in $Feed"
if ($Mode -eq "Pack") { return }

$Robot = Find-UiPathProgram "Robot" "UiRobot.exe"
$ArgumentsJson = @{in_Root=$Root;in_Mode=$Mode} | ConvertTo-Json -Compress
if ($PSVersionTable.PSVersion.Major -lt 7 -or $PSNativeCommandArgumentPassing -eq "Legacy" -or !$PSNativeCommandArgumentPassing) {
    $ArgumentsJson = $ArgumentsJson.Replace('"', '\"')
}
$StartTime = [DateTime]::UtcNow
& $Robot execute --file $Packages[0].FullName --input $ArgumentsJson *> (Join-Path $Run "robot.log")
if ($LASTEXITCODE -ne 0) {
    if (Select-String -LiteralPath (Join-Path $Run "robot.log") -SimpleMatch "A local license is required" -Quiet) {
        throw "Sign in to UiPath Assistant with a licensed free account on this PC, then retry $Mode."
    }
    throw "Robot execution failed. Check Assistant sign-in and $Run\robot.log locally."
}
$Reports = @(Get-ChildItem -Path "$Root\output\rpa\uipath-*.json" -File | Where-Object LastWriteTimeUtc -ge $StartTime)
if ($Reports.Count -ne 1) { throw "Expected exactly one new workflow result. Inspect $Run\robot.log locally." }
$Report = Get-Content -LiteralPath $Reports[0].FullName -Raw | ConvertFrom-Json
if ($Mode -eq "Report" -and $Report.status -ne "reported") { throw "Unexpected report status." }
if ($Mode -eq "Preflight") {
    $Passed = @($Report.checks | Where-Object status -eq "PASS" | Select-Object -ExpandProperty check)
    if ("production smoke" -notin $Passed -or "local tests" -notin $Passed -or "FAIL" -in $Report.checks.status) {
        throw "Preflight checks incomplete."
    }
}
Write-Output "Native $Mode run returned the expected result. Review outstanding manual checks separately."
