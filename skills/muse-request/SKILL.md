---
name: muse-request
description: 週次タスクが作った来週のリール14本について、Meta Muse で出だしの動画を作るための依頼（くまの参考画像＋プロンプト）をジンさんの LINE に送る（土曜の夜にクラウドの定期タスクが使う）。
---

# Muse の動画の依頼を送る

**代わり役です。** ふだんは土曜 22:13 にこのパソコンの定期タスク（skills/muse-storyboard）が Codex の絵コンテで依頼を送るので、手順2で「送信済み」となって何もしません。パソコンが止まっていた週だけ、ここで「出だし3〜5秒」の依頼を送ります。

土曜 21:13 の週次タスクが作った来週分のリールについて、ジンさんが Meta の Muse で「出だしの3〜5秒の動画」を作れるように、依頼を LINE に送るタスクです。報告は日本語で短く。

## 前提
- リポジトリ act-thrive/ig-content が手元にある（なければ clone する）。読むだけで、commit・push はしない。
- Supabase コネクタの `execute_sql`（project_id: `gxpnfftlixwyhxafcgdy`）を使う。
- 秘密情報（トークン・キー）は読まない・書き出さない。

## 手順
1. **対象の週を決める**：`manifest.json` の items のうち、`type` が `reel` で、`at` が今から24時間後〜9日後のものを集める。0件なら「来週のリールがまだありません」と報告して終わる（LINE は送らない。週次タスクの失敗は週次タスク側が知らせる）。
2. **もう送ってあるか確かめる**：`select count(*) from public.muse_requests where post_id in (…集めたid…);` が1件以上なら「送信済み」と報告して終わる（二重に送らない）。
3. **中身を読む**：`content/*.json` から各リールの投稿（`id` が一致するもの）を探し、`scenes[0]`（hook）の `text` を取る。
4. **14本ぶんの依頼を作る**（投稿日時の早い順に no = 1, 2, …）：
   - `hook_text`：hook の text から `**` と改行を取ったもの。
   - `pose`：hook の内容に合うくまのポーズ（wave / point / idea / good / surprise / thanks / think）。hook に `bear` があればそれを使う（`none` のときは内容に合うものを選ぶ）。
   - `prompt_ja`：日本語2〜3文。参考画像のくま（オレンジのマフラーをした茶色の子ぐま）が、hook の内容に合った動き（驚く・ひらめく・指さす・うなずく など）を3〜5秒する様子。必ず「無地のクリーム色の背景」「縦長9:16」「カメラは固定」「文字や字幕は入れない」を含める。人物・実在の商品やロゴは出さない。
   - `prompt_en`：prompt_ja の英訳（plain cream background, vertical 9:16, static camera, no text を含める）。
5. **記録する**：
   ```sql
   insert into public.muse_requests (week_start, no, post_id, post_at, pose, hook_text, prompt_ja, prompt_en)
   values ('<最初のリールの日付 YYYY-MM-DD>', 1, '<id>', '<at>', '<pose>', '<hook_text>', '<prompt_ja>', '<prompt_en>'), …
   on conflict (post_id) do nothing;
   ```
   文字の中の `'` は `''` にする。
6. **LINE に送る**：`select private.blog_action('{"action":"muse_send","week_start":"<同じ日付>"}'::jsonb) as rid;`
   → 数秒待って `select status_code, content from net._http_response where id=<rid>;`（まだ無ければ少し待ってもう一度）。200 なら成功。
7. 失敗したとき（insert か送信ができなかった）だけ、`select private.notify_line('⚠️ 今週の Muse 動画の依頼を送れませんでした：<理由を短く>');` を実行する。成功したときは LINE を追加で送らない（依頼そのものが届くため）。
8. **報告**（日本語・短く）：送った本数と週の日付、または送れなかった理由。
