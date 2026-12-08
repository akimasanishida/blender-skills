# Blender の MCP

（`paths:` を付けない：MCP の操作では `paths:` 付きの rules が読み込まれないため、毎回読み込む。）

- GUI の Blender が要る作業で MCP が繋がらない（`Cannot connect to Blender`）ときは、「起動していないのでできない」と止めたり、ユーザーに起動を頼んだりしない。`.claude/blender_gui/start_gui.ps1 -Blend <開くファイル>` で GUI とブリッジを起動する（`ready` まで待つ。開くファイルはプロジェクトの指示ファイルにあるビルドの成果物）。ユーザーに頼むのは、スクリプトが exit 2（ブリッジのない Blender が開いている。ユーザーの作業中かもしれないので閉じない）を返したときだけ。
- MCP は生成したコードを保護なしで実行する。大事なファイルを開いたまま使わない。
- 形をスクリプトから作っているプロジェクトでは、MCP で試した形の変更をスクリプトに書き戻す（スクリプトが正本。ビルドで .blend が作り直され、GUI だけの変更は消える）。
- `execute_blender_code` のコードは `import bpy` で始め、結果を dict にして `result` に入れる。戻り値は小さくする（大きいと文脈を圧迫する）。
- スクリーンショットの前に `bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=1)` で再描画する。
- `bpy.ops.wm.open_mainfile` と、視点の操作・再描画・撮影を同じ呼び出しに入れない。直後は `bpy.context.window` が `None` になることがあるので `bpy.context.window_manager.windows[0]` を使う。
- 作り直したオブジェクトがローカルビューに入らないときは `local_view_set` で加える。
