<#
.SYNOPSIS
  Overlay the HANDOVER changes onto an EXISTING, buildable mtb-example-psoc-edge-ml-aihub-deploy-vision
  project (e.g. the Live Lab's stock "Deploy Vision" project), so no `make getlibs` / internet is needed.
.EXAMPLE
  ./firmware/tools/apply_overlay.ps1 -Target C:\Users\DELL\mtb\ml-aihub-deploy-vision -DryRun
  ./firmware/tools/apply_overlay.ps1 -Target C:\Users\DELL\mtb\ml-aihub-deploy-vision
  ./firmware/tools/apply_overlay.ps1 -Target <same> -Restore <Target>\handover_overlay_backup_<stamp>
.NOTES
  Checks the target's 4 vendor files against the official v1.1.2 hashes (tools/overlay_manifest.json) and
  stops on a mismatch (a different example version) unless -Force. Backs up what it replaces first.
  Touches only proj_cm55/Makefile, proj_cm55/source/{main,inference_task,lcd_task}.c and source/handover/.
  Boot/security projects (proj_cm33_s, proj_cm33_ns) and configs are never touched.
#>
param(
    [Parameter(Mandatory = $true)][string]$Target,
    [switch]$DryRun,
    [switch]$Force,
    [string]$Restore = ''
)
$ErrorActionPreference = 'Stop'
$fw = (Resolve-Path "$PSScriptRoot/..").Path
$src = Join-Path $fw 'app'
$t = (Resolve-Path $Target).Path
$manifest = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'overlay_manifest.json') | ConvertFrom-Json
function Get-Sha([string]$p) { if (Test-Path -LiteralPath $p) { (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLower() } else { 'missing' } }
# the same file checked out with CRLF (git core.autocrlf=true) still counts as stock: hash it with CRLF -> LF
function Get-ShaLf([string]$p) {
    if (-not (Test-Path -LiteralPath $p)) { return 'missing' }
    $enc = [Text.Encoding]::GetEncoding(28591)
    $b = $enc.GetBytes($enc.GetString([IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $p).Path)).Replace("`r`n", "`n"))
    -join ([Security.Cryptography.SHA256]::Create().ComputeHash($b) | ForEach-Object { $_.ToString('x2') })
}

if ($Restore) {
    $b = (Resolve-Path $Restore).Path
    foreach ($rel in $manifest.modified.PSObject.Properties.Name) {
        $from = Join-Path $b $rel
        if (Test-Path -LiteralPath $from) { Copy-Item -LiteralPath $from -Destination (Join-Path $t $rel) -Force; "restored $rel" }
    }
    $h = Join-Path $t 'proj_cm55/source/handover'
    if (Test-Path -LiteralPath $h) {
        # out of proj_cm55 entirely, or ModusToolbox's source auto-discovery would still compile it
        $aside = Join-Path $t ('handover_overlay_removed_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
        Move-Item -LiteralPath $h -Destination $aside
        "moved source/handover to $aside (not deleted; outside proj_cm55 so it is not compiled)"
    }
    if (Test-Path -LiteralPath (Join-Path $b 'proj_cm55/source/handover')) {
        Copy-Item -Recurse -LiteralPath (Join-Path $b 'proj_cm55/source/handover') -Destination $h; 'restored the previous source/handover'
    }
    'RESTORED. Rebuild with make build / make program to put the stock image back.'
    return
}
foreach ($need in @('proj_cm55/Makefile', 'proj_cm55/source/inference_task.c', 'proj_cm33_s', 'proj_cm33_ns')) {
    if (-not (Test-Path -LiteralPath (Join-Path $t $need))) { throw "$t does not look like the ml-aihub-deploy-vision application (missing $need)" }
}
$bad = @()
foreach ($p in $manifest.modified.PSObject.Properties) {
    $now = Get-Sha (Join-Path $t $p.Name)
    $state = if ($now -eq $p.Value.vendor_sha256) { 'stock v1.1.2' } elseif ($now -eq $p.Value.ours_sha256) { 'already HANDOVER' }
             elseif ((Get-ShaLf (Join-Path $t $p.Name)) -eq $p.Value.vendor_sha256) { 'stock v1.1.2 (CRLF checkout)' } else { $bad += $p.Name; 'DIFFERENT' }
    "{0,-36} {1}" -f $p.Name, $state
}
if ($bad.Count -and -not $Force) { throw "These files are neither stock v1.1.2 nor ours: $($bad -join ', '). Different example version? Compare first; -Force overrides." }
if ($DryRun) { 'DRY RUN: nothing copied.'; return }
$backup = Join-Path $t ('handover_overlay_backup_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
foreach ($rel in $manifest.modified.PSObject.Properties.Name) {
    $dst = Join-Path $backup $rel
    New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null
    Copy-Item -LiteralPath (Join-Path $t $rel) -Destination $dst
}
$h = Join-Path $t 'proj_cm55/source/handover'
if (Test-Path -LiteralPath $h) { Copy-Item -Recurse -LiteralPath $h -Destination (Join-Path $backup 'proj_cm55/source/handover') }
foreach ($rel in $manifest.modified.PSObject.Properties.Name) { Copy-Item -LiteralPath (Join-Path $src $rel) -Destination (Join-Path $t $rel) -Force }
foreach ($p in $manifest.added.PSObject.Properties) {
    $dst = Join-Path $t $p.Name
    New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null
    Copy-Item -LiteralPath (Join-Path $src $p.Name) -Destination $dst -Force
}
$errors = 0
foreach ($p in $manifest.modified.PSObject.Properties) { if ((Get-Sha (Join-Path $t $p.Name)) -ne $p.Value.ours_sha256) { "VERIFY FAIL $($p.Name)"; $errors++ } }
foreach ($p in $manifest.added.PSObject.Properties) { if ((Get-Sha (Join-Path $t $p.Name)) -ne $p.Value) { "VERIFY FAIL $($p.Name)"; $errors++ } }
if ($errors) { throw "$errors files did not verify after the copy" }
"OVERLAY OK: $($manifest.modified.PSObject.Properties.Name.Count) vendor files replaced, $(@($manifest.added.PSObject.Properties).Count) files added; backup in $backup"
"Next (modus-shell PowerShell, see hardware_checks\slot1.md): ./firmware/build_target.ps1 -ProjectPath `"$t`" -RoomKey <test|env> -HoDefines `"HO_PROBE=1 HO_AUDIO_PDM=1`""
