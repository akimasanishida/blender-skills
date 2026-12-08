# プロジェクト：{{SCENE}}

（何を作るか、設定資料の場所、世界の決まりをここに書く。）

決定事項は [decisions/](decisions/README.md)、段階とこれからやることは [progress.md](progress.md)。

## コード構成
役割の名前（太字）は、`.claude/rules/project/` と CLAUDE.md がファイルを指すのに使う。パスはここにだけ書く。

- **ビルドの入口**：`scripts/build_scene.py`（引数、全体ビルド、`--only`）。GUI では `importlib.reload(build_scene)` → `build_scene.rebuild("<パーツ>")`。
- **ビルドの実行**：`scripts/run.ps1`（バックグラウンドの Blender。ログは `renders/build_log.txt`、パーツごとの所要時間付き）。
  - 全体：`./scripts/run.ps1`。パーツだけ：`./scripts/run.ps1 --only part1,part2`。
  - 焼き付けを強制的に計算し直す：`--rebake`。計算させない：`--no-sim`。
- **ビルドの成果物**：`{{SCENE}}.blend`（git に入らない）。
- **パーツのファイル**：`scripts/parts/<パーツ>.py`（1 パーツ 1 ファイル）。各パーツが作ったオブジェクトにはカスタムプロパティ `part` が付く。
- **共有のモジュール**：`scripts/core/`。
  - **パーツの登録**：`core/registry.py`（`PARTS` / `PART_ORDER` / `PART_DEPENDS` / `rebuild` / `measure_scene`）。
  - **配置の定数**：`core/layout.py`（複数のパーツが使う寸法と配置の値）。
  - **造形の基本**：`core/meshkit.py`（`Part`、`lathe` / `sweep` / `param_box` などの基本関数、`box_object`、`add_modifiers`、`outward_by_volume`）。
  - そのほか：`env`（プロジェクトのパス、ログ）・`objects`（コレクション、Empty、材質の表 `MATS`）・`lighting`（光源の値と作り方、`harvest_lights`）・`sim`（焼き付けのキャッシュ）・`materials`（仮の材質 `PLACEHOLDER_MATERIALS`）・`render`（ワールド、カメラ、Cycles、`harvest_render`）。
- **焼き付け**：`bake/sim_place.json`。入力のハッシュがキー。コードは `scripts/sim_place.py`。
- **光源の値**：`scripts/light_params.json`（最初に回収したときにできる）。
- **画づくりの値**：`scripts/render_params.json`（同じ）。露出は **光源の値**。
- **マテリアルのコード**：`scripts/mats/`（`graph.py` が組み立て、系統ごとのファイル `<系統>.py`）。`scripts/attrs.py` が属性 `grain` / `piece` を書く。
- **マテリアルの値**：`scripts/mat_params.json`（同じ）。
- **マテリアルの調査メモ**：`docs/materials/<系統>.md`。
- **値の回収**（GUI の Python コンソールか MCP で 1 行ずつ。**ビルドの成果物** を開いたまま実行する）：
  ```python
  import sys, bpy; sys.path.insert(0, bpy.path.abspath("//scripts"))
  from mats import graph; graph.harvest(["<材質>"])              # マテリアルの値
  from core.lighting import harvest_lights; harvest_lights()      # 光源の値（露出を含む）
  from core.render import harvest_render; harvest_render()        # 画づくりの値
  ```
- **スナップショット**：`scripts/tools/`（`snap.ps1 <blend> <out.json>` で .blend のオブジェクト・メッシュ・材質・光源を JSON に、`python scripts/tools/snapdiff.py <before> <after>` で比べる）。
- **測定**：`.claude/blender_metrics/`（使い方は同じフォルダーの `README.md`）。測定値は `.claude/state/`。
- **視点の操作**：`scripts/view_tools.py`（`look(eye, tgt, lens)`、`local(names)`、`solid()`）。`scripts/view_tools_render.py` の `still()` は Cycles の小さな静止画。
