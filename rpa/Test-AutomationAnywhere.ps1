# Attended checks only. Each invocation has a distinct pair of private reports.
$ErrorActionPreference = 'Stop'
$runner = Join-Path $PSScriptRoot 'Invoke-Workflow.ps1'
$runId = [Guid]::NewGuid().ToString('N')
$outputDir = Join-Path (Split-Path -Parent $PSScriptRoot) 'output\rpa'
New-Item -ItemType Directory -Force -Path $outputDir | Out-Null
$trace = Join-Path $outputDir "aa-$runId.log"
function Write-CheckStage([string]$Stage) {
    Add-Content -LiteralPath $trace -Value "$([DateTime]::UtcNow.ToString('o')) $Stage"
}
trap {
    Write-CheckStage "Failed $mode"
    exit 1
}
foreach ($mode in 'Report', 'Preflight') {
    Write-CheckStage "Started $mode"
    $file = "aa-$runId-$mode.json"
    $json = & $runner -Mode $mode -ResultFile $file
    if ($LASTEXITCODE -ne 0) { throw "$mode failed" }
    $result = $json | ConvertFrom-Json
    if ($mode -eq 'Report') {
        if ($result.status -ne 'reported') { throw 'Unexpected report status' }
    } else {
        foreach ($name in 'database', 'local tests', 'production smoke') {
            $check = @($result.checks | Where-Object check -eq $name)
            if ($check.Count -ne 1 -or $check[0].status -ne 'PASS') { throw "$name failed" }
        }
    }
    Write-CheckStage "Passed $mode"
}
