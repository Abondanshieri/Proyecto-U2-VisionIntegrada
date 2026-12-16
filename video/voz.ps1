# Genera un WAV por frase con la voz Microsoft Helena (offline). Uso: powershell -File voz.ps1
param([string]$Guion = "$PSScriptRoot\guion.json", [string]$Salida = "$PSScriptRoot\salida\voz", [int]$Velocidad = 1)
Add-Type -AssemblyName System.Speech
New-Item -ItemType Directory -Force $Salida | Out-Null
$voz = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voz.SelectVoice("Microsoft Helena Desktop"); $voz.Rate = $Velocidad; $voz.Volume = 100
foreach ($f in (Get-Content $Guion -Raw -Encoding UTF8 | ConvertFrom-Json).frases) {
  $voz.SetOutputToWaveFile("$Salida\$($f.id).wav"); $voz.Speak($f.texto); $voz.SetOutputToNull()
  "$($f.id) ok"
}
