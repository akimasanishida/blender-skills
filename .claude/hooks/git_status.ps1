# SessionStart: コミットしていない変更があれば、事実として文脈に足す
$ErrorActionPreference = 'SilentlyContinue'
# Claude Code reads stdout as UTF-8; the console default (CP932) garbles the Japanese and breaks the JSON
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
Set-Location $env:CLAUDE_PROJECT_DIR
$lines = @(git status --short)
if ($lines.Count -eq 0) { exit 0 }
$shown = ($lines | Select-Object -First 20) -join "`n"
$more = if ($lines.Count -gt 20) { "`n...ほか $($lines.Count - 20) 件" } else { '' }
$ctx = "git の作業ツリーに、コミットされていない変更が $($lines.Count) 件ある（前のセッションの残りの可能性）:`n$shown$more"
@{ hookSpecificOutput = @{ hookEventName = 'SessionStart'; additionalContext = $ctx } } | ConvertTo-Json -Compress
