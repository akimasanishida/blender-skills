#requires -Version 7
# Make a ready-to-use project in one go: scaffold, first build, measurement baseline, git, first commit.
#   new_project.ps1 -Target <new folder> -Scene <name>
# Stops at the first failure with its exit code (scaffold.py: 2 = files in the way, 3 = folder too deep).
param(
    [Parameter(Mandatory)][string]$Target,
    [Parameter(Mandatory)][string]$Scene
)

$scaffold = Join-Path $PSScriptRoot "scaffold.py"
& python $scaffold --target $Target --scene $Scene
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$Target = (Resolve-Path $Target).Path

Write-Host "First build..."
$log = & (Join-Path $Target "scripts\run.ps1")
if ($LASTEXITCODE -ne 0) {
    $log
    Write-Host "Build failed. The files are in place, nothing is committed: $Target"
    exit 1
}
if (-not (Test-Path (Join-Path $Target "$Scene.blend"))) {
    Write-Host "The build said DONE but $Scene.blend is missing: $Target"
    exit 1
}

& (Join-Path $Target ".claude\blender_metrics\measure.ps1") -Baseline
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

git -C $Target init -q -b main
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
git -C $Target add -A 2>$null      # (LF/CRLF warnings only)
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
git -C $Target commit -q -m "土台: $Scene のプロジェクトを立ち上げ"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host ""
Write-Host "Ready: $Target"
Write-Host "Next:  cd `"$Target`"; claude"
exit 0
