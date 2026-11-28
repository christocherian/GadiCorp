# start_demo_stack.ps1 - the laptop side of the Velxio demo, in one command.
# Opens two windows: the HANDOVER backend (http://127.0.0.1:8000/) and the MQTT bridge to the Velxio board.
# The bridge uses the private topic prefix baked into the Velxio bundle you imported
# (esp32_velxio\velxio_bundle\files\hx_config.h). A fresh random BRIDGE_TOKEN is made for each start and
# passed through the environment only. Public broker = demo data only; close both windows after the demo.
#
#   powershell -ExecutionPolicy Bypass -File esp32_velxio\tools\start_demo_stack.ps1
param([string]$Broker = "broker.hivemq.com:1883")
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"
$cfg = Join-Path $root "esp32_velxio\velxio_bundle\files\hx_config.h"
if (-not (Test-Path $cfg)) {
  throw "No Velxio bundle yet. Make one:  `$P = .\.venv\Scripts\python bridge\serial_bridge.py --new-topic-prefix; .\.venv\Scripts\python esp32_velxio\tools\make_velxio_bundle.py --topic-prefix `$P"
}
$m = Select-String -Path $cfg -Pattern 'HX_TOPIC_PREFIX\s+"([0-9a-f]{16})"'
if (-not $m) { throw "hx_config.h has no 16-hex HX_TOPIC_PREFIX; rebuild the bundle with --topic-prefix" }
$prefix = $m.Matches[0].Groups[1].Value
try {
  Invoke-WebRequest http://127.0.0.1:8000/api/health -UseBasicParsing -TimeoutSec 2 | Out-Null
  throw "Something already answers on port 8000. Close the old backend window first."
} catch [System.Net.WebException] { }  # nothing listening: good

$bytes = New-Object byte[] 16
[Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
$env:BRIDGE_TOKEN = -join ($bytes | ForEach-Object { $_.ToString("x2") })   # inherited by both windows
$env:SOUNDKEY_DEV = "1"                                                     # the public test key, as the sketch default

Start-Process powershell -ArgumentList "-NoExit", "-Command",
  "`$host.UI.RawUI.WindowTitle = 'HANDOVER backend'; Set-Location '$root'; & '$py' -m uvicorn backend.app:app --host 127.0.0.1 --port 8000 --no-access-log"
$up = $false
for ($i = 0; $i -lt 60 -and -not $up; $i++) {
  try { Invoke-WebRequest http://127.0.0.1:8000/api/health -UseBasicParsing -TimeoutSec 2 | Out-Null; $up = $true }
  catch { Start-Sleep -Milliseconds 500 }
}
if (-not $up) { throw "The backend did not answer within 30 s; look at the 'HANDOVER backend' window." }
Start-Process powershell -ArgumentList "-NoExit", "-Command",
  "`$host.UI.RawUI.WindowTitle = 'HANDOVER bridge (Velxio, MQTT)'; Set-Location '$root'; & '$py' bridge\serial_bridge.py --mqtt $Broker --allow-public-broker --topic-prefix $prefix --backend ws://127.0.0.1:8000/ws/bridge"
Write-Host "OK. Backend: http://127.0.0.1:8000/  (window 'HANDOVER backend')"
Write-Host "    Bridge: MQTT $Broker with the bundle's private topic prefix (window 'HANDOVER bridge')."
Write-Host "    Next: Velxio -> import the zip, paste velxio_page_helpers.js, pick the 3 PNGs, Run, Camera + Mic on."
