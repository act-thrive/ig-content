---
name: muse-storyboard
description: 来週のリール14本について、このパソコンの Codex でプロ仕様の絵コンテと Muse 用プロンプトを作り、GitHub に保存して、ジンさんの LINE に依頼を送る（土曜の夜にこのパソコンの定期タスクが使う）。
---

# Codex の絵コンテで Muse の依頼を送る

報告は日本語で短く。**成功しても LINE で報告はしない**（依頼そのものが LINE に届くため）。秘密情報は読まない・書き出さない。

## 前提
- 作業フォルダ：`C:\dev\ig-content`（act-thrive/ig-content）。Bash（Git Bash）で動かす。
- 道具の場所：最初に `export PATH="/c/Users/Admin/AppData/Local/Programs/Python/Python312:/c/Users/Admin/AppData/Local/Programs/Python/Python312/Scripts:$PATH"; export PYTHONIOENCODING=utf-8`。Codex は `codex`（ログイン済み）。
- Supabase は Supabase の `execute_sql`（project_id: `gxpnfftlixwyhxafcgdy`）。
- 動かなかった週は、土 23:43 のクラウドのタスク（skills/muse-request）が「出だし3秒」の依頼を代わりに送る。だから、**失敗しても LINE で知らせなくてよい**。

## 手順
1. `cd /c/dev/ig-content && git checkout main && git pull --ff-only origin main`（ほかの変更が残っていて切り替えられないときは、何もせず理由を報告して終わる）。
2. **対象を決める**：`manifest.json` の items のうち `type` が `reel` で、`at` が今から24時間後〜9日後のもの。そのうち `select post_id from public.muse_requests where post_id in (…)` で、もう依頼がある ID は除く。0件なら「対象なし」と報告して終わる。
3. **絵コンテを作る**：対象の ID が入っている `content/*.json` ごとに
   `python tools/storyboard.py content/<ファイル>.json --only <ID> --only <ID> …`
   （14本で20〜40分。timeout は長く、必要ならバックグラウンドで待つ）。最後の行の `{"ok": [...], "failed": {...}}` を控える。ok が0本なら、理由を報告して終わる（LINE は送らない）。
4. **保存**：`git add storyboards && git commit -m "来週のリールの絵コンテ（Codex）を追加" && git -c push.negotiate=true push origin HEAD:main`。拒否されたら `git pull --rebase origin main` してもう一度。push できなければ、ここで終える（依頼を送っても組み込めないため）。
5. **依頼を記録する**：ok の ID を投稿日時の早い順に no = 1, 2, … として、各 ID の `storyboards/<ID>.json` と `content` の投稿から
   - `week_start`：最初の投稿の日付（YYYY-MM-DD）
   - `pose`：絵コンテの pose
   - `hook_text`：その投稿の hook の text から `**` と改行を取ったもの
   - `prompt_ja`：`【長さ<duration>秒・縦9:16】` + 改行 + 絵コンテの prompt_ja
   - `prompt_en`：`（英語版は GitHub の storyboards/<ID>.md）`
   ```sql
   insert into public.muse_requests (week_start, no, post_id, post_at, pose, hook_text, prompt_ja, prompt_en)
   values (…), (…) on conflict (post_id) do nothing;
   ```
   文字の中の `'` は `''` にする。長いので数件ずつに分けてもよい。
6. **LINE に送る**：`select private.blog_action('{"action":"muse_send","week_start":"<同じ日付>"}'::jsonb) as rid;` → 数秒後に `select status_code, content from net._http_response where id=<rid>;` が 200 なら成功。
7. 送れなかったときだけ `select private.notify_line('⚠️ 来週の Muse 動画の依頼を送れませんでした：<理由を短く>');`。
8. **報告**：作れた本数・作れなかった ID と理由・送れたかどうか。
