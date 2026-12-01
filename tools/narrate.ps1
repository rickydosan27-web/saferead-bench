$ErrorActionPreference = 'Stop'
$root = Join-Path (Split-Path -Parent $PSScriptRoot) 'out\walkthrough'
Add-Type -AssemblyName System.Speech
$sentences = Get-Content -LiteralPath (Join-Path $root 'narration.json') -Raw | ConvertFrom-Json
for ($i=0; $i -lt $sentences.Count; $i++) {
    $voice = [System.Speech.Synthesis.SpeechSynthesizer]::new()
    try {
        $voice.SelectVoice('Microsoft Zira Desktop')
        $voice.Rate = -1
        $file = Join-Path $root ('voice-{0:00}.wav' -f ($i+1))
        $voice.SetOutputToWaveFile($file)
        $voice.Speak($sentences[$i])
    } finally {
        $voice.Dispose()
    }
}
Get-ChildItem -LiteralPath $root -Filter 'voice-*.wav' | Select-Object Name,Length

