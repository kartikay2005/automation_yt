#Requires -Version 5.1
#Requires -PSEdition Desktop
param([ValidateSet('Report','Preflight')][string]$Mode='Report')
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Activities
Add-Type -AssemblyName System.Xaml
Add-Type -AssemblyName Microsoft.VisualBasic
$Root = Split-Path -Parent $PSScriptRoot
$Xml = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'Main.xaml')

# Adapt only assembly references for the .NET Framework test host, in memory.
# The actual UiPath Windows project and VB expressions stay unchanged.
$Xml = $Xml.Replace('assembly=System.Diagnostics.Process"', 'assembly=System"')
$Xml = $Xml.Replace('assembly=System.Private.CoreLib"', 'assembly=mscorlib"')
$References = @{
    'System.Diagnostics.Process' = 'System'
    'System.Private.CoreLib' = 'mscorlib'
    'System.Runtime' = 'System.Core'
    'System.IO.FileSystem' = 'System.Activities'
    'Microsoft.VisualBasic.Core' = 'Microsoft.VisualBasic'
}
foreach ($Name in $References.Keys) {
    $Xml = $Xml.Replace("<AssemblyReference>$Name</AssemblyReference>",
                       "<AssemblyReference>$($References[$Name])</AssemblyReference>")
}
$Reader = [System.IO.StringReader]::new($Xml)
try {
    $Activity = [System.Activities.XamlIntegration.ActivityXamlServices]::Load($Reader)
    $Result = [System.Activities.Validation.ActivityValidationServices]::Validate($Activity)
    if ($Result.Errors.Count) { throw ($Result.Errors.Message -join [Environment]::NewLine) }
    $Inputs = [System.Collections.Generic.Dictionary[string,object]]::new()
    $Inputs.Add('in_Root', $Root)
    $Inputs.Add('in_Mode', $Mode)
    $Reply = [System.Activities.WorkflowInvoker]::Invoke($Activity, $Inputs, [TimeSpan]::FromMinutes(10))
    $Summary = $Reply['out_Report'] | ConvertFrom-Json
    if ($Mode -eq 'Report') {
        if ($Summary.mode -ne 'Report' -or $Summary.status -ne 'reported') { throw 'Unexpected report' }
    } else {
        $Passed = @($Summary.checks | Where-Object status -eq 'PASS' | Select-Object -ExpandProperty check)
        if ('local tests' -notin $Passed -or 'production smoke' -notin $Passed) { throw 'Preflight incomplete' }
    }
    Write-Output "Windows Workflow Foundation $Mode passed. Native UiPath acceptance still required."
} finally {
    $Reader.Dispose()
}
