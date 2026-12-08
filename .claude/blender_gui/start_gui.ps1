# Start the GUI Blender with a .blend and its MCP bridge server, and wait until the bridge answers.
#   ./.claude/blender_gui/start_gui.ps1 -Blend <file.blend> [-Port 9876] [-Launcher <exe>] [-TimeoutSec 90]
# Prints one line: "ready pid=<pid> port=<port>", "already-running port=<port>", or "error: ...".
# Exit code 0 when the bridge answers. Does not touch a Blender that is already open (the bridge of an open
# Blender can only be started from its own UI or preferences).
param(
    [Parameter(Mandatory = $true)][string]$Blend,
    [int]$Port = 9876,
    [string]$Launcher = "",
    [int]$TimeoutSec = 90
)
$ErrorActionPreference = "Stop"

function Test-Port([int]$p) {
    $c = New-Object Net.Sockets.TcpClient
    try { $c.Connect("127.0.0.1", $p); return $true } catch { return $false } finally { $c.Dispose() }
}

if (Test-Port $Port) { "already-running port=$Port"; exit 0 }

$open = Get-Process -Name blender -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 }
if ($open) {
    "error: Blender is open (pid $($open.Id -join ',')) but its MCP bridge is not on port $Port. Start the bridge in that Blender (MCP panel or add-on preferences), or close it and run this again."
    exit 2
}

if (-not $Launcher) {
    $cmd = Get-Command blender -ErrorAction SilentlyContinue
    $store = Join-Path $env:LOCALAPPDATA "Microsoft\WindowsApps\blender-launcher.exe"
    $Launcher = if ($cmd) { $cmd.Source } elseif (Test-Path $store) { $store } else { "" }
}
if (-not $Launcher) { "error: no Blender found (pass -Launcher)"; exit 3 }

$blendPath = (Resolve-Path $Blend).Path
$tmp = Join-Path $env:TEMP "blender_gui_start"
New-Item -ItemType Directory -Force $tmp | Out-Null
$log = Join-Path $tmp "start_log.txt"
Remove-Item $log -ErrorAction SilentlyContinue
$py = Join-Path $tmp "start_bridge.py"
# (timers fire only in the GUI; the operator needs a window in its context)
@"
import bpy, traceback
LOG = r"$log"
def _start():
    try:
        win = bpy.context.window_manager.windows[0]
        with bpy.context.temp_override(window=win, screen=win.screen):
            r = bpy.ops.blmcp.server_start()
        open(LOG, "a", encoding="utf-8").write("server_start %s\n" % (r,))
    except Exception:
        open(LOG, "a", encoding="utf-8").write(traceback.format_exc())
    return None
bpy.app.timers.register(_start, first_interval=1.0)
"@ | Set-Content -Path $py -Encoding utf8

$before = @(Get-Process -Name blender -ErrorAction SilentlyContinue | ForEach-Object Id)
Start-Process $Launcher -ArgumentList "`"$blendPath`"", "--python", "`"$py`"" | Out-Null

$t0 = Get-Date
while (((Get-Date) - $t0).TotalSeconds -lt $TimeoutSec) {
    Start-Sleep -Milliseconds 1000
    if (Test-Port $Port) {
        $new = Get-Process -Name blender -ErrorAction SilentlyContinue | Where-Object { $before -notcontains $_.Id }
        "ready pid=$(($new | ForEach-Object Id) -join ',') port=$Port"
        exit 0
    }
    if ((Test-Path $log) -and (Select-String -Path $log -Pattern "Traceback|CANCELLED" -Quiet)) { break }
}
$detail = if (Test-Path $log) { (Get-Content $log -Raw) -replace "\r?\n", " | " } else { "no log (the startup script did not run)" }
"error: the bridge did not answer on port $Port within $TimeoutSec s: $detail"
exit 1
