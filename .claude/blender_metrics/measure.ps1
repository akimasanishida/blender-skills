# Measure the saved .blend with background Blender (never saves): .claude/state/metrics.json.
#   measure.ps1            measure now
#   measure.ps1 -IfNewer   only when the .blend is newer than the last measurement (the Stop hook)
#   measure.ps1 -Baseline  take the last measurement as already seen (when adding this to a project that
#                          already has many open shapes: only what changes from now on is handed to Claude)
# Settings in .claude/metrics.json: {"blend": "<file, from the project root>", "blender": "<exe>"}.
# Without them: the newest .blend in the project root; $env:BLENDER, then blender on PATH.
param([switch]$IfNewer, [switch]$Baseline)
$claude = Split-Path $PSScriptRoot -Parent
$root = Split-Path $claude -Parent
$state = Join-Path $claude "state"
$cur = Join-Path $state "metrics.json"
if ($Baseline) {
    if (-not (Test-Path $cur)) { Write-Error "no measurement yet: $cur"; exit 1 }
    Copy-Item $cur (Join-Path $state "metrics_reported.json") -Force
    exit 0
}
$cfgPath = Join-Path $claude "metrics.json"
$cfg = if (Test-Path $cfgPath) { Get-Content $cfgPath -Raw -Encoding utf8 | ConvertFrom-Json } else { $null }

$blend = if ($cfg.blend) { Join-Path $root $cfg.blend } else {
    (Get-ChildItem $root -Filter *.blend | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName }
if (-not $blend -or -not (Test-Path $blend)) { exit 0 }            # nothing built yet
if ($IfNewer -and (Test-Path $cur) -and (Get-Item $blend).LastWriteTime -le (Get-Item $cur).LastWriteTime) { exit 0 }

$blender = if ($cfg.blender) { [Environment]::ExpandEnvironmentVariables($cfg.blender) }
           elseif ($env:BLENDER) { $env:BLENDER }
           else { (Get-Command blender -ErrorAction SilentlyContinue).Source }
if (-not $blender) { Write-Error "Blender not found: set `"blender`" in $cfgPath"; exit 1 }

$script = Join-Path $PSScriptRoot "measure.py"
$err = Join-Path $state "measure_error.txt"
New-Item -ItemType Directory -Force $state | Out-Null
if (Test-Path $err) { Remove-Item -LiteralPath $err }
$t = if (Test-Path $cur) { (Get-Item $cur).LastWriteTime } else { [datetime]::MinValue }
# (the Microsoft Store build is started through its launcher and gives no stdout: the result is a file)
Start-Process $blender -ArgumentList @('-b', '--factory-startup', "`"$blend`"", '--python', "`"$script`"", '--', "`"$state`"") -Wait -WindowStyle Hidden
if (-not (Test-Path $cur) -or (Get-Item $cur).LastWriteTime -le $t) {
    $why = if (Test-Path $err) { Get-Content $err -Raw } else { "no result written" }
    Write-Error "measuring $blend failed: $why"; exit 1
}
