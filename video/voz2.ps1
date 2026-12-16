# Voz Microsoft (Pablo o Laura) (es-ES, sin conexión) con SSML: más aguda, más rápida y con énfasis. Uso: powershell -File voz2.ps1 [-Tono 16] [-Ritmo 9]
param([string]$Voz = 'Pablo', [string]$Guion = "$PSScriptRoot\guion.json", [string]$Salida = "$PSScriptRoot\salida\voz", [int]$Tono = 16, [int]$Ritmo = 9)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime]
[void][Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Esperar($op, $tipo) { $t = $asTask.MakeGenericMethod($tipo).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result }
New-Item -ItemType Directory -Force $Salida | Out-Null
$sint = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$sint.Voice = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object { $_.DisplayName -match $Voz } | Select-Object -First 1
foreach ($f in (Get-Content $Guion -Raw -Encoding UTF8 | ConvertFrom-Json).frases) {
  $txt = [System.Security.SecurityElement]::Escape($f.texto)
  $ssml = "<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang='es-ES'><prosody pitch='+$Tono%' rate='+$Ritmo%' volume='loud'>$txt</prosody></speak>"
  $flujo = Esperar ($sint.SynthesizeSsmlToStreamAsync($ssml)) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
  $lector = New-Object Windows.Storage.Streams.DataReader($flujo); [void](Esperar ($lector.LoadAsync([uint32]$flujo.Size)) ([uint32]))
  $bytes = New-Object byte[] $flujo.Size; $lector.ReadBytes($bytes); [System.IO.File]::WriteAllBytes("$Salida\$($f.id).wav", $bytes)
  "$($f.id) ok ($([math]::Round($flujo.Size / 1KB)) KB)"
}
