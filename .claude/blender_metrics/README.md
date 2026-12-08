# blender_metrics：Blender のファイルを測り、差分を Claude に返す

事実だけを測る（判断はしない）。Stop フックが、まだ Claude に渡していない差分を返して終了を止め、Claude が直す。

## 測るもの（`measure.py`、評価後のメッシュ）
最上位のコレクションごとにまとめ、オブジェクトごとにも残す。
- 頂点数（評価後と、モディファイアの前）・面数
- 開いた辺（面 1 枚）・非多様体の辺（面 3 枚以上）・向きの食い違い（隣り合う 2 面が辺を同じ向きに回る）
- 裏返った閉じた島（開いた辺・非多様体・食い違いのない島で、体積が負）。鏡像の変換（負の拡大）は Blender が描画で正すので数えない
- 空のスロットを指す面、材質未割り当てのオブジェクト（スロットなし。まだ付けていないだけなので欠陥にしない）、ファイルのない画像、材質ごとのノード数

## ファイル
| ファイル | 役割 |
|---|---|
| `measure.py` | 測る（bpy と numpy だけ）。関数（`measure()`・`store(r, state_dir)`）としても、`blender -b <file> --python measure.py -- <state_dir>` としても使う |
| `report.py` | 2 つの測定の差分の表（ただの Python 3）。`python report.py <前> <後> [--all] [--quiet-if-same]` |
| `measure.ps1` | 保存済みの .blend をバックグラウンドの Blender で測る。`-IfNewer`（.blend が新しいときだけ）、`-Baseline`（いまの測定を渡し済みにする） |
| `../hooks/metrics_stop.ps1` | Stop フック |
| `../metrics.json` | プロジェクトの設定：`{"blend": "<ルートからのパス>", "blender": "<exe>"}`。なければ、ルートで最も新しい .blend と、`$env:BLENDER`・PATH の `blender` |
| `../state/` | 測定値（`metrics.json`・`metrics_prev.json`）、Claude に渡した測定（`metrics_reported.json`）、フックの回数。git に入れない |

## フックの動き
1. .blend が前回の測定より新しければ測る（GUI で保存した変更も拾う）。
2. `metrics_reported.json` と比べて差がなければ、何もせずに終わる。欠陥の数が増えていなければ（頂点数の変化、欠陥の減少）、渡し済みにして黙って終わる（直すことがないのに止めると、最後の報告の下に一言の返事が付いて報告が埋もれる）。
3. 差があれば、表と判断の指示を `{"decision":"block"}` の理由として返し、渡し済みにする。ユーザーの 1 回の発言につき連続 2 回まで。2 回目には、残った問題をユーザーに報告するよう指示する。

ビルドのスクリプトから `measure()`・`store()` を呼べば、保存前の状態（GUI の作り直し）も測れ、Blender を起動し直さずに済む。

## 別のプロジェクトに入れる
新しいプロジェクトは `blender-scene-scaffold` スキルで始める（下の手順を含めて済み、`rules/project/` と `metrics.json` はひな形から置かれる）。以下は、物がすでにあるプロジェクトに手で入れるとき。

`.claude/` の一般の指示（`rules/*.md`・`skills/`・`hooks/`）も一緒に写してよい。`rules/project/`・`metrics.json`・`state/`・`settings.local.json` は写さない（このプロジェクト専用）。
1. `.claude/blender_metrics/` と `.claude/hooks/metrics_stop.ps1` を写す。
2. `.claude/settings.json` の `hooks` に足す：
   ```json
   "Stop": [{"hooks": [{"type": "command", "shell": "powershell", "timeout": 180,
     "command": "pwsh -NoProfile -ExecutionPolicy Bypass -File \"$env:CLAUDE_PROJECT_DIR/.claude/hooks/metrics_stop.ps1\""}]}]
   ```
3. 必要なら `.claude/metrics.json` を書く。`.gitignore` に `.claude/state/` を足す。
4. 物がすでにあるプロジェクトでは、`measure.ps1` → `measure.ps1 -Baseline` で、いまの状態を基準にする（しないと、最初の終了で全部が新規として渡る）。

要るもの：PowerShell 7（`pwsh`）、PATH の `python`（3.9 以上）、Blender。
