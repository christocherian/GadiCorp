<#
.SYNOPSIS
  HOST ONLY: build + test the portable C core (the same ho_*.c / soundkey/*.c the CM55 compiles) with the
  portable TinyCC in firmware/tools/tcc. No Arm image is produced here (see build_target.ps1).
  From C:\Users\chris\Desktop\hackathon:   ./firmware/host/build.ps1   [-SkipSlow]
#>
param([string]$Compiler = "$PSScriptRoot/../tools/tcc/tcc.exe", [string]$Python = "$PSScriptRoot/../../.venv/Scripts/python.exe", [switch]$SkipSlow)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path "$PSScriptRoot/..").Path
$repo = (Resolve-Path "$root/..").Path
$core = "$root/app/proj_cm55/source/handover"
$sk = @('sk_sha256.c', 'sk_hmac.c', 'sk_crc8.c', 'sk_verify.c', 'sk_decoder.c') | ForEach-Object { "$core/soundkey/$_" }
$gui = "$root/app/proj_cm55/lcd_utlis"
$out = "$root/host/out"
New-Item -ItemType Directory -Force $out, "$out/previews" | Out-Null
function Invoke-Step([string]$name, [scriptblock]$cmd) {
    Write-Host "== $name"
    & $cmd
    if ($LASTEXITCODE -ne 0) { throw "$name failed (exit $LASTEXITCODE)" }
}
Invoke-Step 'pure-C core smoke test' {
    & $Compiler -std=c99 -Wall -Werror "-I$core" "$core/ho_core.c" "$core/ho_json.c" @sk "$root/tests/test_core.c" -o "$out/test_core.exe"
    if ($LASTEXITCODE -eq 0) { & "$out/test_core.exe" }
}
Invoke-Step 'host CLI (serve.py)' {
    & $Compiler -std=c99 -Wall -Werror "-I$core" "$core/ho_core.c" "$core/ho_json.c" @sk "$root/host/host_main.c" -o "$out/handover_host.exe"
}
Invoke-Step 'card renderer + stock font' {
    & $Compiler -Wall -Werror -D_IFX_IMAGE_UTILS_H_ -include "$root/tests/font_host.h" "-I$core" "-I$root/tests" "-I$gui/include" `
        "$core/ho_core.c" "$core/ho_json.c" "$core/ho_card.c" "$core/soundkey/sk_verify.c" "$core/soundkey/sk_crc8.c" `
        "$core/soundkey/sk_hmac.c" "$core/soundkey/sk_sha256.c" "$gui/source/ifx_gui_render.c" "$root/tests/test_card.c" -o "$out/test_card.exe"
    if ($LASTEXITCODE -eq 0) { & "$out/test_card.exe" "$out/previews" }
}
Invoke-Step 'board-only sources vs stub headers' { & $Python "$root/tests/check_target_sources.py" }
Invoke-Step 'vendor + vendored-library integrity' { & $Python "$root/tools/verify_source.py" }
$mark = @()
if ($SkipSlow) { $mark = @('-m', 'not slow') }
Push-Location $repo
try {
    Invoke-Step 'sim test-suite (T1-T25, R1-R14, TCP) against the C core' { & $Python -m pytest firmware/tests/test_c_policy_parity.py -q -p no:cacheprovider @mark }
    Invoke-Step 'Sound Key in the C path (vectors, WAVs, T25, Slot-1 probe pipeline)' { & $Python -m pytest firmware/tests/test_c_soundkey.py -q -p no:cacheprovider }
    Invoke-Step 'host CLI: malformed frames + TCP probe' { & $Python firmware/tests/test_e2e.py }
} finally { Pop-Location }
Write-Host 'HOST BUILD + TESTS PASS (host evidence only; no board claim). End-to-end: python firmware/tests/run_e2e_c.py'
