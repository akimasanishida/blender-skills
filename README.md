# Claude Code 向け Blender 制作

Claude Code で Blender を操作し制作を行うためのルールやスキルなどをまとめたものです。

### 使い方

1. このレポジトリをダウンロードし Claude を起動

   - MCP を使うかの質問は現時点ではどれを選択しても大丈夫です
2. Claude にセットアップを指示。例）このプロジェクトで blender の制作をしたいのでセットアップを行ってください

## Claude Code 向け記述

### 準備

`harness-setup` スキルで、利用者の環境に合わせて準備してください。スキルは次のことを行います。

1. 必要なソフトウェアのインストール
2. [Blender MCP Server](https://www.blender.org/lab/mcp-server/) をインストールし`.mcp.json` に登録する
3. プレースホルダー `<BLENDER_MCP_DIR>` と Blender の場所・PowerShell・OS に依存する箇所を書き換える
4. ビルドと MCP の接続が動くことを確かめる
