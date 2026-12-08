# Run build_scene.py in background Blender and print the log. Blender: $env:BLENDER, else the Microsoft Store
# build's launcher alias, else blender on the PATH.
# Example: ./scripts/run.ps1 --only part1,part2
$root = Split-Path $PSScriptRoot -Parent
$script = Join-Path $PSScriptRoot "build_scene.py"
$blender = $env:BLENDER
if (-not $blender) {
    $launcher = Join-Path $env:LOCALAPPDATA "Microsoft\WindowsApps\blender-launcher.exe"
    $blender = if (Test-Path $launcher) { $launcher } else { "blender" }
}
# (PowerShell turns "a,b" into an array: join it back, e.g. --only part1,part2)
$argList = @('-b', '--python', "`"$script`"", '--') + ($args | ForEach-Object { $_ -join ',' })
# clear the old log first: an error while importing the script never reaches the log, and a stale "DONE" would pass
$logFile = Join-Path $root "renders\build_log.txt"
Remove-Item $logFile -ErrorAction SilentlyContinue
Start-Process $blender -ArgumentList $argList -Wait -WindowStyle Hidden
$log = if (Test-Path $logFile) { Get-Content $logFile } else { @() }
$log
if (-not ($log -contains "DONE")) { Write-Error "build failed (see renders\build_log.txt; no log at all means the script failed while importing)"; exit 1 }
exit 0      # (Start-Process does not set $LASTEXITCODE: the shell would keep an earlier command's)
