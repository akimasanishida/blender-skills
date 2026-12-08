# このマシンの Blender の環境

- `%LOCALAPPDATA%\Microsoft\WindowsApps\blender-launcher.exe` を `Start-Process -Wait` で起動する。標準出力は取れないので、ログはファイルに書く。
- MCP サーバーは公式 Blender Lab MCP（`<BLENDER_MCP_DIR>`、v1.0.3）。`uv ... run --python 3.13 blender-mcp` で起動する（`.mcp.json` に登録済み）。
- Blender の Python API とマニュアルの RST は `<BLENDER_MCP_DIR>\mcp\blmcp\data\api\`・`data\manual\`。
