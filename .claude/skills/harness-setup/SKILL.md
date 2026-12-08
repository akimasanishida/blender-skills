---
name: harness-setup
description: 配布されたこの Blender 制作のハーネス（.claude/ と .mcp.json）を、受け取った人のマシンで動くようにする。必要なソフトと Blender MCP Server を入れ、プレースホルダー BLENDER_MCP_DIR と環境に依存する箇所を書き換え、ビルドと MCP の接続を確かめる。「準備して」「セットアップして」「このハーネスを使えるようにして」と言われたとき、また .mcp.json にプレースホルダーが残っているのに気づいたときに使う。
---
# ハーネスの準備

このハーネスは Windows・Microsoft Store 版の Blender・PowerShell 7 の環境で作られた。既定は Windows として扱い、受け取った人の環境と違う所だけを書き換える。

## 必要なもの

- 必須：Python 3.9 以上（scaffold と測定）、Blender
- 推奨：git（`new_project.ps1` の初期化とコミット、git のルール）。入れないなら、それらが使えないと伝えて進める
- uv は、MCP サーバーを `.mcp.json` の書き方で起動するときだけ要る

足りないものは、了承を得て Claude が入れるか、入れ方のコマンドを示す。

## Blender MCP Server

公式の Blender Lab MCP Server（https://www.blender.org/lab/mcp-server/ ）を入れる。PyPI の `blender-mcp`・`mcp-for-blender` は別物のコミュニティ版。ルールとレビュワーは公式版のツール（`get_screenshot_of_area_as_image` など）を前提にしている。Blender 側の拡張機能も要る。サーバーを置いたフォルダー（`mcp` を含む）が `<BLENDER_MCP_DIR>`。

## 環境に依存する箇所

- `.mcp.json`：`<BLENDER_MCP_DIR>`。uv 以外で起動するなら `command` と `args` も
- `.claude/rules/blender_env.md`：作者のマシンの記述。確かめたこのマシンの事実（Blender の起動方法と標準出力が取れるか、MCP サーバーとその API・マニュアルのデータの場所）に書き直す
- Blender の場所：`run.ps1`・`snap.ps1`・`start_gui.ps1` の既定の候補と、ひな形の `metrics.json` が Store 版の `blender-launcher.exe` を前提にしている
- `pwsh`：`.claude/settings.json` のフック、`.claude/blender_metrics/README.md`、`new_project.ps1` の `#requires -Version 7`
- Windows 以外では、フックと `.ps1` のスクリプト全体。書き換えが大きいので、先に直し方の案を示して了承を得る

## 確かめる

書き換えた所は、実際に動かして確かめる。

1. フックのコマンドを `settings.json` のとおりに実行してエラーにならない
2. 一時フォルダーに土台を作り（`blender-scene-scaffold` スキル）、ビルドで `DONE` が出て `.blend` ができる
3. その `.blend` で `start_gui.ps1` が `ready` を返す

一時フォルダーは消す。確かめられなかった所と、利用者がすること（セッションを開き直して `/mcp` で `blender` を確かめる、など）を報告する。
