# Snapshot a .blend into JSON with background Blender (never saves). Example:
#   ./scripts/tools/snap.ps1 {{SCENE}}.blend renders/checks/snap_before.json
param([string]$Blend, [string]$Out)
$launcher = Join-Path $env:LOCALAPPDATA "Microsoft\WindowsApps\blender-launcher.exe"
$script = Join-Path $PSScriptRoot "snapshot.py"
$Blend = (Resolve-Path $Blend).Path
$Out = [IO.Path]::GetFullPath($Out)
New-Item -ItemType Directory -Force (Split-Path $Out) | Out-Null
Remove-Item $Out -ErrorAction SilentlyContinue
Start-Process $launcher -ArgumentList @('-b', '--factory-startup', '--python', "`"$script`"", '--', "`"$Blend`"", "`"$Out`"") -Wait -WindowStyle Hidden
if (-not (Test-Path $Out)) { Write-Error "snapshot failed: $Out not written"; exit 1 }
Write-Output $Out
