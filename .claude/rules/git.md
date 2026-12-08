# git（Claude が管理する）

- コミットする時：変更を含むビルドが成功した後（判定のしかたはプロジェクトの指示ファイル）、docs を更新した後、大きな変更や削除の直前。
- 1 コミット 1 まとまり。メッセージは日本語で「パーツ名やトピック: 何をしたか」。
- コミット前に `git status` を見て、5MB を超えるファイルや `.gitignore` 漏れがないことを確かめる。
- `reset --hard`・`rebase`・`--amend`・`--force`・`--no-verify` はユーザーに聞いてから。`.claude/settings.json` の `permissions` が典型の書き方で確認を出すが、`git -C . reset --hard` や `-f` など別の書き方では出ないので、言い換えて通さない。
