# Stop: Blender の測定（.claude/blender_metrics）の差分のうち、まだ Claude に渡していないものを返し、終了を止める。
# 止めるのは欠陥（report.py の DEFECTS）が増えたときだけ。数の変化や欠陥の減少は、黙って渡し済みにする。
# 渡すのは事実の表だけ。直すかどうかは Claude が判断する。止めるのは 1 回の終了につき連続 2 回まで。
$ErrorActionPreference = 'Stop'
# Claude Code writes stdin and reads stdout as UTF-8; the console default (CP932) garbles the Japanese and
# breaks the JSON (stdin holds the last answer: last_assistant_message)
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
$claude = Split-Path $PSScriptRoot -Parent
$tools = Join-Path $claude "blender_metrics"
$state = Join-Path $claude "state"
New-Item -ItemType Directory -Force $state | Out-Null
# (Claude Code shows only "Stop hook error": keep what went wrong)
trap { "$(Get-Date -Format s) $($_ | Out-String)$($_.ScriptStackTrace)" | Add-Content (Join-Path $state "hook_error.txt"); exit 1 }
$in = [Console]::In.ReadToEnd() | ConvertFrom-Json
$cur = Join-Path $state "metrics.json"
$seen = Join-Path $state "metrics_reported.json"
$counter = Join-Path $state ("stop_" + $in.session_id + ".txt")
$MAX = 2

# the .blend saved since the last measurement (in the GUI, by hand or through the MCP): measure it
& (Join-Path $tools "measure.ps1") -IfNewer
if (-not (Test-Path $cur)) { exit 0 }
$table = (& python (Join-Path $tools "report.py") $seen $cur --quiet-if-same) -join "`n"

# a stop right after the user's turn starts a new count; a stop while continuing for this hook adds to it
$n = if ($in.stop_hook_active -and (Test-Path $counter)) { [int](Get-Content $counter) } else { 0 }
if (-not $table) {
    if (Test-Path $counter) { Remove-Item -LiteralPath $counter }
    exit 0
}
if ($n -ge $MAX) { exit 0 }
Copy-Item $cur $seen -Force
# no defect grew (counts changed, or defects went away): nothing to fix, and stopping after the final answer
# would push that answer up under a one-line reply
if ($table -notmatch ' !') {
    if (Test-Path $counter) { Remove-Item -LiteralPath $counter }
    exit 0
}
Set-Content $counter ($n + 1)

$last = if ($n + 1 -ge $MAX) { "これが $MAX 回目です。まだ残っている問題は直さずに、残った項目をユーザーに報告して終える。" } else { "" }
$reason = @"
Blender の測定の差分です（前回 Claude に渡した測定から）。
$table

オブジェクトの形と照らして判断してください。問題（裏返り、向きの食い違い、閉じるはずの形の穴・非多様体、空のスロットの面、画像の欠落）は確認を取らずに直してビルドし直す。ユーザーに聞くのは、直し方が意匠・配置・寸法の判断になるときと、わざとそうしたのかが分からないときだけ。開いていてよい形（一枚の板、断面の開いたモールディング）の開いた辺は直さない。材質未割り当て（スロットのないオブジェクト）は欠陥ではない。開いた面がどちらを向いているかは測っていない（裏返りは閉じた形だけ）。問題がなければ一言そう書いて終える。$last
"@
@{ decision = 'block'; reason = $reason } | ConvertTo-Json -Compress
