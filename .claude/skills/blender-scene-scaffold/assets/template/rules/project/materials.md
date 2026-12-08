---
paths:
  - "scripts/mats/**"
  - "docs/materials/**"
---

# このプロジェクトのマテリアルのコード

ファイルは役割の名前で書く（太字。パスは `docs/project.md` の「コード構成」）。方針と決定は `docs/decisions/materials.md`。

## 分担（サブエージェントで並行するとき）
- GUI の Blender（MCP）を操作するのは main だけ（GUI と MCP のポートは 1 つ）。作業者は自分のバックグラウンドの Blender で実行して確かめる（同時に起動しても衝突しない。分け方は `parallel-build` スキル）。
- 作業者が書くのは担当の 2 ファイル（**マテリアルのコード** の `<系統>.py` と **マテリアルの調査メモ** の `<系統>.md`）だけ。ほかは読むだけ。共有のファイルへまとめるのは main。
- API を確かめて書く。

## コードの形（**マテリアルのコード** の `graph.py` の docstring が正本）
```python
from .graph import G, ATTR_GRAIN, ATTR_PIECE

INPUTS_WOOD = [
    # (name, type, default, (min, max))   type: "FLOAT" | "FACTOR" | "COLOR" | "VECTOR" | "INT"
    ("Light Color", "COLOR", (0.08, 0.046, 0.025), None),
    ("Ring Spacing mm", "FLOAT", 1.0, (0.1, 10.0)),
]

def build_wood(g, i):
    ...
    return g.bsdf(Base_Color=..., Roughness=..., Normal=...)     # or (shader, displacement)

GROUPS = {"MG_Wood": (INPUTS_WOOD, build_wood)}
MATERIALS = {"Wood_Panel": ("MG_Wood", {"Darkness": 0.9}), ...}      # values override the group defaults; "_solid": (r, g, b) sets the solid-view color
```
- 新しい系統のファイルは `mats/__init__.py` の `FAMILIES` に足す。
- パラメータ名は英語で、意味がすぐ分かるもの。物理的な単位があれば名前に入れる。1 グループ 6〜14 個、効きの大きいものに絞る。内部の定数はコードに置く。
- 系統の中で共通の作りは 1 つのグループにし、マテリアルは値違いにする。

## 座標と属性
- テクスチャ座標は `g.coord("Object")`（メートル、オブジェクトは拡大なし）。UV は画像を貼るものだけ。
- 属性 `grain`（`ATTR_GRAIN`、部材の繊維の向きの単位ベクトル。挽き物は回転軸）と `piece`（`ATTR_PIECE`、部材ごとの 0〜1 の乱数）。これらを読む材質の名前は `attrs.py` の `USE` に足す（足さないと書かれない）。属性のない物（値 0）でも破綻させない（`grain` が 0 ベクトルなら Z へ倒す）。
- 決定事項に書いた主な視点と距離から見た見え方を優先する。遠目にしか映らない小さい模様は簡略でよい。
- 細かい織り目は、1 画素が周期の 1/5 を超えたら平均に落とす（モアレ防止）。
- 凸部のすり減りや凹部の汚れには AO ノードを使ってよい。Cycles 専用のノード（Pointiness など）は使わない。
