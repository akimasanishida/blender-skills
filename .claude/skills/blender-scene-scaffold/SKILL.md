---
name: blender-scene-scaffold
description: 新しい Blender のシーンを、スクリプトから作り直せるプロジェクトとして立ち上げる。部分ごとの作り直し（パーツ）、形の造形関数、プロシージャルなマテリアルの組み立て、GUI で調整した値の回収、測定、シミュレーションの焼き付け、プロジェクト用のルールと docs のひな形を一度に用意する。「新しい Blender のプロジェクトを始めたい」「別のシーンを作りたい」「スクリプトで Blender のシーンを作る土台を用意して」「このハーネスを別のプロジェクトで使いたい」と言われたとき、また空のフォルダーで Blender のシーンをコードから作り始めるときに必ず使う。ビルドのコードをゼロから書くと、ここまでに直した不具合をまた踏むため。すでにビルドのコードがあるプロジェクトでパーツを足す・直すだけのときは使わない。
---

# スクリプトで作る Blender シーンの土台

## 1. 土台を作る

新しいプロジェクトのフォルダーとシーンの名前をユーザーに確認し、スクリプトを実行する（中身を読む必要はない）。ビルドと git まで済ませるなら、`scaffold.py` の代わりに同じフォルダーの `new_project.ps1 -Target <フォルダー> -Scene <名前>` を使う。

```powershell
python "${CLAUDE_SKILL_DIR}/scripts/scaffold.py" --target "<フォルダー>" --scene <名前>
```

- `<名前>` は小文字・数字・`_`。`<名前>.blend` がビルドの成果物になる。
- フォルダーに `.claude/skills` がなければ、一般のハーネス（`.claude/` と `.mcp.json`）も一緒に写す。写さないのは、1 つのプロジェクトやマシンに属する物（`rules/project/` の既存分、`state/`、`metrics.json`、`settings.local.json`）。
- フォルダーに `.mcp.json` がなければ写し、`settings.local.json` がなければ Blender の MCP を有効にする設定を書く。
- 書き込む先にファイルが 1 つでもあるか、`.claude/state/` に測定値が残っていれば、何も書かずに一覧を出して終了コード 2 で止まる。**上書きのために消さない。** ビルドのコードがすでにあるプロジェクトなら、このスキルは合っていない。ユーザーに伝える。
- フォルダーのパスが長すぎると、何も書かずに終了コード 3 で止まる（Blender の Python は 260 文字以上のパスで失敗する）。メッセージの上限の字数をユーザーに伝え、短いフォルダーを確認する。

## 2. 動くことを確かめる

新しいフォルダーで実行する。パーツが `lights` だけの空のシーンが作られる。

```powershell
./scripts/run.ps1
```

終了コードが 0、ログの最後が `DONE`、`<名前>.blend` が作られていれば成功。失敗したら `renders/build_log.txt` を読んで原因を直し、もう一度実行する（ログが空なら、読み込みの段階のエラー）。

別のプロジェクトのセッションから土台を作ったときは、ここからそのフォルダーで新しいセッションを開くようユーザーに伝える（ルールと `CLAUDE.md` はセッションの開始時に読み込まれるため）。

## 3. 最初のパーツを足す

`scripts/parts/<パーツ>.py` を作り、`core/registry.py` の `PARTS` に `lights` より前に足す。材質の名前は `core/materials.py` の `PLACEHOLDER_MATERIALS` に足す。

```python
"""Part 'desk'."""
from core.meshkit import Part
from core.objects import coll


def part_desk():
    p = Part("Desk")
    p.box((0, 0, 0.72), (1.2, 0.6, 0.03), "Wood")      # (center, size, material name)
    p.build(coll("Furniture"), smooth=None, bevel=0.002)
```

`./scripts/run.ps1` の全体ビルドの後は、`./scripts/run.ps1 --only desk` で 1 パーツだけ作り直せる。

## 4. ユーザーに決めてもらう

次を `docs/project.md` に書く。根拠のない値は埋めず、質問する。

- 何を作るか（設定資料があればその場所）
- 世界の決まり（時代、様式、物理）

## 土台に入っていない物

- **作例：** 系統ごとのマテリアル、浮き彫りなどの造形は入れていない。

## 土台のコードを直したとき

新しいプロジェクトで土台の不具合を直したら、`assets/template/` にも同じ修正を入れるようユーザーに提案する（写した後は自動で同期されないため）。
