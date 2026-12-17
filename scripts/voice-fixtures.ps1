<#
.SYNOPSIS
  EZARIA - genere l'audio de recette vocale (lot 06) avec la synthese vocale Windows (SAPI).
.DESCRIPTION
  Lit services/voice/fixtures/phrases.json et ecrit un WAV 16 kHz mono par phrase dans
  artifacts/voice-fixtures (ignore par Git). Necessite une voix fr-FR et une voix en-US installees.
  Aucun appel reseau, aucune voix humaine.
#>
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Add-Type -AssemblyName System.Speech
$spec = Get-Content (Join-Path $root 'services/voice/fixtures/phrases.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$out = Join-Path $root 'artifacts/voice-fixtures'
New-Item -ItemType Directory -Force $out | Out-Null
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
foreach ($p in $spec.phrases) {
    $voice = $synth.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -eq $p.voice } | Select-Object -First 1
    if (-not $voice) { throw "voix $($p.voice) absente (Parametres Windows > Heure et langue > Voix)" }
    $synth.SelectVoice($voice.VoiceInfo.Name)
    $synth.Rate = 0
    $file = Join-Path $out "$($p.id).wav"
    $synth.SetOutputToWaveFile($file, $fmt)
    $synth.Speak($p.text)
    $synth.SetOutputToNull()
    Write-Host "$($p.id) -> $file ($($voice.VoiceInfo.Name))"
}
$synth.Dispose()
