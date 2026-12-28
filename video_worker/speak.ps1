param([Parameter(Mandatory=$true)][string]$Destination)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Speech
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
$Speaker = [System.Speech.Synthesis.SpeechSynthesizer]::new()
try {
    $English = $Speaker.GetInstalledVoices() | Where-Object {
        $_.Enabled -and $_.VoiceInfo.Culture.TwoLetterISOLanguageName -eq "en"
    } | Select-Object -First 1
    if (-not $English) { throw "English voice missing" }
    $Speaker.SelectVoice($English.VoiceInfo.Name)
    $Speaker.Rate = -1
    $Speaker.SetOutputToWaveFile($Destination)
    $Speaker.Speak([Console]::In.ReadToEnd())
} finally {
    $Speaker.Dispose()
}
