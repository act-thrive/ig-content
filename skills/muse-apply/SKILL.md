---
name: muse-apply
description: ジンさんが LINE で送り返した Muse の動画を、リールの出だしに組み込んで GitHub に push する（クラウドの定期タスクが1日3回使う）。
---

# Muse の動画をリールに組み込む

Instagram（@556bear_556）のリールの出だし（最初の2〜3秒）を、ジンさんが Meta の Muse で作って LINE に送り返した動画に差し替えるタスクです。報告はすべて日本語で、短く。**LINE は送らない**（成功でも失敗でも。手順0の依頼だけは例外）。

## 前提
- リポジトリ act-thrive/ig-content が手元にある（なければ clone する）。作業はリポジトリの一番上で行う。
- Supabase コネクタの `execute_sql` を使う（project_id: `gxpnfftlixwyhxafcgdy`）。
- 依頼の記録は `public.muse_requests`（status：sent＝待ち／received＝動画あり／applied＝組み込み済み／expired＝間に合わず／failed＝失敗）。
- 動画は Supabase Storage の非公開の置き場にある。取り出し用の30分だけ使えるURLを、Edge Function の `muse_fetch` で発行する。
- 投稿時刻の **40分前** を過ぎたリールは差し替えない（途中の状態で投稿されるのを防ぐ）。
- 秘密情報（トークン・キー）は読まない・書き出さない。Muse の元動画は `muse_in/` に置く（.gitignore 済み。コミットしない）。

## 手順
0. **LINE での代わりの依頼（パソコンが閉じていたとき）**：ふだんは Claude が内蔵ブラウザで Muse に直接頼む（skills/muse-browser）。まだ Muse に頼めていない週が、最初のリールの30時間前になっても残っていたら、LINE で依頼を送る：
   ```sql
   select week_start, count(*) n, min(post_at) first_at from public.muse_requests
   where status='sent' and muse_thread is null and line_sent_at is null
   group by week_start having min(post_at) < now() + interval '30 hours';
   ```
   あれば week_start ごとに `select private.blog_action('{"action":"muse_send","week_start":"<週>"}'::jsonb) as rid;` → 数秒後に `select status_code from net._http_response where id=<rid>;` が 200 なら
   `update public.muse_requests set line_sent_at=now() where week_start='<週>' and line_sent_at is null;`。
   この LINE は依頼そのものなので、これだけは送ってよい。
1. **間に合わないものを締める**
   ```sql
   update public.muse_requests set status='expired'
   where status in ('sent','received') and post_at < now() + interval '40 minutes'
   returning no, post_id, status;
   ```
2. **組み込む対象を探す**
   ```sql
   select id, no, post_id, post_at, video_path from public.muse_requests
   where status='received' order by post_at;
   ```
   0件なら「組み込む動画はありませんでした」と報告して終わる（ほかは何もしない）。
3. **道具の確認**：`python3 -c "import playwright, PIL"`・`ffmpeg -version`・`ffprobe -version` が動くこと。足りなければ `pip install playwright pillow`、`python3 -m playwright install --with-deps chromium`、`apt-get install -y ffmpeg fonts-noto-cjk` で入れる。
4. **1行ずつ**（id ごとに）：
   1. 取り出しURLを発行：`select private.blog_action('{"action":"muse_fetch","id":<id>}'::jsonb) as rid;`
      → 数秒待って `select status_code, content from net._http_response where id=<rid>;`（まだ無ければ少し待ってもう一度）。`content` は `{"url":"…"}`。status_code が 200 でなければ、その行を `failed`（error に content の先頭）にして次へ。
   2. ダウンロード：`mkdir -p muse_in && curl -sSf -m 120 -o muse_in/<post_id>.mp4 '<url>'`
   3. その投稿が入っている JSON を探す：`grep -l '"id": "<post_id>"' content/*.json`
   4. 作り直す：`python3 tools/build.py <そのJSON> --only <post_id> --muse <post_id>=muse_in/<post_id>.mp4`（1本1〜2分。timeout は長めに）
   5. 確認：`ffprobe` で 1080x1920・音声ありを確かめ、0.5秒・1.5秒・3.5秒のコマを切り出して見る。**1秒目〜1.5秒目に結論の文字が読めること**。`storyboards/<post_id>.json` がある投稿は、Muse の動画まるごとにテロップを重ねた版になる（長さは Muse の動画と同じ）。このときは最後の1秒のコマも見て、締めの文字が読めることも確かめる。読めない・真っ黒・動画が崩れている場合は、`git checkout -- media/<post_id> manifest.json` で元に戻し、その行を `failed`（error に理由）にする。
   6. 成功したら、その行の id を「成功リスト」に入れておく（まだ applied にしない）。
5. **push の直前にもう一度、40分のルールを確かめる**：成功リストのうち `post_at < now() + interval '40 minutes'` になったものは、`git checkout -- media/<post_id>` で元に戻し、`expired` にする。
6. **まとめて push**：成功リストが1件以上あれば
   `git add media manifest.json` → `git commit -m "Muse動画を組み込み（③④）"`（番号は丸数字）→ `git -c push.negotiate=true push origin HEAD:main`。
   push が拒否されたら `git pull --rebase origin main` してからもう一度。
7. **記録**：push できたら成功リストの行を
   `update public.muse_requests set status='applied', applied_at=now(), error=null where id in (…);`
   push できなかったら applied にせず（次の回にもう一度やる）、原因を報告に書く。
8. **報告**（日本語・短く）：組み込んだ番号と投稿日時、失敗・間に合わなかった番号と理由。
