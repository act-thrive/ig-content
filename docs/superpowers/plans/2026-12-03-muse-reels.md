# Muse の動画とインスタの曲でリールの出だしを面白くする — 実装プラン

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 毎週リール14本ぶんの Muse 用プロンプトとくまの画像を LINE に送り、送り返された動画でリールの出だしを自動で差し替え、投稿時にインスタの曲をつける。

**Architecture:** Supabase に依頼の表（`public.muse_requests`）と非公開の保存場所（Storage `muse`）を作り、Edge Function `line-blog` に「送る」「受け取る」「取り出す」を足す。`tools/build.py` は Muse 動画がある投稿だけ、出だしを「動画＋文字」に差し替えて作り直せるようにする。クラウドの定期タスク2つ（週次の作成・新しい組み込み）が全体をつなぎ、`server/igpost.py` は投稿時に Audio API で曲をつける。

**Tech Stack:** Python 3（Playwright・Pillow・ffmpeg）、Deno/TypeScript（Supabase Edge Function）、PostgreSQL（Supabase）、LINE Messaging API、Instagram Graph API（Facebook ログイン型）、claude.ai のクラウド定期タスク（RemoteTrigger）。

**Spec:** `docs/superpowers/specs/2026-12-03-muse-reels-design.md`

## Global Constraints
- ジンさんへの文言（LINE・報告）はすべて日本語。LINE は「依頼（週1回）」と「受け取りの返事」と「失敗で来週分が作れないとき」以外は送らない。
- 動画が無い・組み込み失敗・曲の失敗のどれでも、**投稿は止めない**（元のリール・曲なしで投稿）。
- 投稿時刻の **40分前** を過ぎたリールは差し替えない。
- Muse の操作は自動化しない。Muse 動画の音は消す（`-an`）。
- 秘密情報（LINE トークン、内部キー、`config.ini`）は読み上げない・書き出さない・コミットしない。Supabase の秘密は vault から読む。
- このリポジトリは公開。Muse の元動画はリポジトリに入れない（`muse_in/` を .gitignore）。作り直した `media/<id>/reel.mp4` と `cover.jpg` だけをコミットする。
- 動画の大きさ：1080x1920、30fps、H.264 `high`、`yuv420p`、`-b:v 3000k`、AAC 128k 44100Hz（いまの `make_reel` と同じ）。Muse 部分は 2.5〜3.0 秒。
- プッシュ通知の画像：元画像 10MB 以下・プレビュー 1MB 以下、https、JPEG/PNG。
- Audio API：検索は `GET /ig_audio?audio_type=music&user_id=<ig>`（検索語なし＝流行り）、指定は REELS 作成時の `audio_configuration={"audio_id":…,"audio_volume":100,"video_volume":1}`。

## Review Focus
1. **動画が投稿の直前に届く**：組み込みタスクが動いた時点で投稿まで40分未満なら差し替えず、`status` は `expired`。→ Task 4 / Task 5 のテスト。
2. **番号の指定と動画の順番がずれる**：「5」と送ってから10分以内の動画は⑤に入り、指定がなければ「まだ空いている、投稿時刻がいちばん早い番号」に入る。全部埋まっていれば「今週の分はもう全部そろっています」と返す。→ Task 3 のテスト。
3. **Muse の動画が横長・正方形・短すぎる（2.5秒未満）**：縦に合わせて切り抜き、短いときは最後のコマで止めて 2.5 秒にそろえる。→ Task 4 のテスト。
4. **Audio API が使えない・エラー**：曲なしで同じリールを作り直して投稿する。→ Task 6 のテスト。
5. **ジンさんのいつもの返信（「おまかせ公開」など）が動画の処理で壊れる**：文字の返信は今までどおり処理される。→ Task 3 のテスト。

---

### Task 0: 下準備（このパソコンで試せるようにする）と、クラウドから動画を取れるかの確認

**Files:**
- Modify: `.gitignore`（`muse_in/` を足す）

- [ ] **Step 1:** Python 3.12・ffmpeg・Deno を winget で入れる（ジンさんの了承を得てから）。`pip install playwright pillow` と `python -m playwright install chromium`。
  確認：`python --version` / `ffmpeg -version` / `deno --version` がそれぞれ表示される。
- [ ] **Step 2:** いまのビルドが動くかを確かめる：`python tools/build.py content/2026-12-03_to_12-09.json` を1本だけで動かせるよう、Task 4 の `--only` を待たずに一時的なJSON（`muse_in/tmp.json`、1投稿だけ）で実行。`media/<id>/reel.mp4` ができる。終わったら `git checkout media manifest.json` で元に戻す。
- [ ] **Step 3（クラウドの通信の確認）:** Supabase Storage に非公開の置き場 `muse` を作り（Task 1 の SQL と同じ）、小さなテスト動画を1つ置く。期限つきURL（10分）を発行し、一度だけ動くクラウドの定期タスク（RemoteTrigger `create`、`fireAt` なし→ `run`）で `curl -sf -o /tmp/t.mp4 '<URL>' && ls -l /tmp/t.mp4` を実行させる。
  - 取れた → 以下のプランのまま（クラウドから Storage の期限つきURLで取る）。
  - 取れない → Task 5 の取り出し方を「Edge Function が GitHub の `muse-inbox` ブランチにコミットする」に変える（ジンさんに GitHub のトークンを作って vault に入れてもらう必要がある）。ジンさんに相談してから進める。
- [ ] **Step 4:** テスト用のタスクと動画を消す。`.gitignore` に `muse_in/` を足してコミット。

### Task 1: Supabase の表と保存場所

**Files:**
- Create: `supabase/migrations/20261203_muse_requests.sql`（同じ内容を `apply_migration` で適用）

**Interfaces:**
- Produces: 表 `public.muse_requests`、Storage バケット `muse`（非公開）。

- [ ] **Step 1:** マイグレーションを書く：
  - `public.muse_requests(id bigserial pk, week_start date not null, no int not null, post_id text not null unique, post_at timestamptz not null, pose text not null, hook_text text not null, prompt_ja text not null, prompt_en text not null, status text not null default 'sent' check (status in ('sent','received','applied','expired','failed')), reserved_at timestamptz, video_path text, line_message_id text, received_at timestamptz, applied_at timestamptz, error text, created_at timestamptz default now(), unique(week_start,no))`
  - RLS を有効にし、ポリシーは作らない（service role だけが触る）。
  - `insert into storage.buckets(id,name,public) values ('muse','muse',false) on conflict do nothing;`
- [ ] **Step 2:** `apply_migration` で適用し、`select count(*) from public.muse_requests;` が 0、`select public from storage.buckets where id='muse';` が false を返すことを確かめる。`get_advisors`（security）で新しい警告が出ていないことを確認。
- [ ] **Step 3:** コミット。

### Task 2: Edge Function — LINE に依頼を送る（`muse_send`）

**Files:**
- Create: `supabase/functions/line-blog/muse.ts`（純粋な関数だけ）
- Create: `supabase/functions/line-blog/muse_test.ts`
- Create: `supabase/functions/line-blog/index.ts`（いま動いている版 v5 をそのまま置いてから変更する）
- Create: `assets/characters/line/bear_<pose>.jpg`（7枚、各 1MB 以下・幅 600px）

**Interfaces:**
- Produces: `museMessages(rows: MuseRow[], base: string): LineMessage[][]`（5件ずつに分けた送信のかたまり）。`type MuseRow = {no:number, post_id:string, post_at:string, pose:string, hook_text:string, prompt_ja:string, prompt_en:string}`。
- Produces: 内部操作 `{"action":"muse_send","week_start":"YYYY-MM-DD"}` → 送った件数を文字で返す。
- `base` = `https://raw.githubusercontent.com/act-thrive/ig-content/main`

- [ ] **Step 1: テストを書く**（`deno test`）：
  - 14行を渡すと、最初が案内の文字（「今週の Muse 動画のお願い（14本）」を含む）、続いて行ごとに画像→文字の順で、合計29件が `[5,5,5,5,5,4]` のかたまりになる。
  - 画像の `originalContentUrl` は `${base}/assets/characters/bear_surprise.png`、`previewImageUrl` は `${base}/assets/characters/line/bear_surprise.jpg`。
  - 文字は `③ 12/11（金）昼12:25のリール「表はこの一言で一発」` で始まり、`日本語：` と `English：` の行を含む（時刻は日本時間。朝＝7:55、昼＝12:25）。
- [ ] **Step 2:** `deno test supabase/functions/line-blog/` で失敗を確かめる。
- [ ] **Step 3:** `museMessages` を実装。index.ts に `muse_send` を足す（`muse_requests` から `week_start` の行を `no` 順に読み、かたまりごとに LINE の push。push 用の関数は文字以外も送れるよう `linePushRaw(messages)` を足す）。
- [ ] **Step 4:** テストが通ることを確認。プレビュー画像7枚を Pillow で作る（幅600px、JPEG 品質85、背景はクリーム色 `#F6F3EC`）。各 1MB 以下を `ls -l` で確認。
- [ ] **Step 5:** コミット（画像も）→ push（GitHub に画像が出てから送るため）。`deploy_edge_function` で `index.ts` と `muse.ts` を配置（`verify_jwt:false` のまま）。
- [ ] **Step 6: 1本で確認：** テスト行を1つ入れて（`week_start='2000-01-01'`）、`select private.blog_action('{"action":"muse_send","week_start":"2000-01-01"}')` → ジンさんの LINE に案内＋画像＋文字が届くかをジンさんに確かめてもらう。テスト行は消す。

### Task 3: Edge Function — 動画を受け取る・番号の指定

**Files:**
- Modify: `supabase/functions/line-blog/muse.ts`, `muse_test.ts`, `index.ts`

**Interfaces:**
- Produces: `pickSlot(rows: SlotRow[], now: Date): SlotRow | null`。`type SlotRow = {id:number, no:number, post_at:string, status:string, reserved_at:string|null}`。
- Produces: `parseNo(text: string): number | null`（「⑤」「5」「５」「5番」→ 5。1〜14 以外は null）。

- [ ] **Step 1: テストを書く：**
  - `pickSlot`：`status='sent'` で `post_at > now+40分` の行のうち、`reserved_at` が10分以内の行があればそれ、なければ `post_at` がいちばん早い行。該当なしは null。
  - 投稿まで39分の行は選ばれない。`received` の行は選ばれない。
  - `parseNo("⑤")===5`、`parseNo("５")===5`、`parseNo("5番")===5`、`parseNo("15")===null`、`parseNo("おまかせ公開")===null`。
- [ ] **Step 2:** テストが失敗することを確認。
- [ ] **Step 3:** 実装。index.ts の webhook：
  - `message.type==='video'` かつ本人から：`api-data.line.me/v2/bot/message/{id}/content` を取る。202 なら `/content/transcoding` を2秒おきに最大20回見て `succeeded` を待つ。取れたら `pickSlot` → Storage `muse/<week_start>/<no>_<post_id>.mp4` に保存 → 行を `received` に（`video_path`, `line_message_id`, `received_at`）。返事：`③ 12/11 昼のリールに入れます（あと11本）`。該当なしなら `今週の分はもう全部そろっています`。保存に失敗したら `受け取れませんでした。もう一度送ってください` と返す。
  - 文字で `parseNo` が数字を返し、その番号の行が `sent` なら `reserved_at=now()` にして `次の動画を ⑤ 12/12 朝のリールに入れます` と返す。そうでなければ今までの `handleText` に渡す（**今までの返信の動きを変えない**）。
  - LINE の返信用トークンは1分で切れるので、動画のときは先に保存してから返事をし、時間がかかりそうなら push で返す。
- [ ] **Step 4:** テストが通ることを確認。配置。
- [ ] **Step 5: 確認：** テスト行（投稿時刻は2時間後）を入れ、ジンさんに短い動画を1本 LINE で送ってもらう → 返事が来る、Storage にファイルがある、行が `received`。「一覧」と送ると今までどおりの返事が来る。テスト行とファイルを消す。
- [ ] **Step 6:** コミット。

### Task 4: `build.py` — Muse の動画で出だしを差し替える

**Files:**
- Modify: `tools/build.py`
- Create: `tests/test_build_muse.py`（標準の `unittest`）

**Interfaces:**
- Produces: コマンド `python tools/build.py content/<週>.json --only <post_id> --muse <post_id>=<動画のパス>`（`--only` は何度でも、`--muse` は `--only` と同じ投稿だけ）。
- Produces: `muse_filter(src_w:int, src_h:int, dur:float) -> tuple[str, float]`（ffmpeg の `-vf` 文字列と、使う長さ）。
- 動画の差し替えのしくみ：
  1. Muse 動画を `muse_filter` で 1080x1920・30fps・音なしにする（長さ `L` = min(max(dur,2.5),3.0)。2.5秒未満なら `tpad=stop_mode=clone` で伸ばす）。
  2. hook の文字だけを、背景透明で Playwright で1枚撮る（`omit_background=True`、くまなし、文字の後ろに読みやすい半透明のクリーム色の帯 `rgba(246,243,236,.86)`）。
  3. 1 と 2 を重ねたものが出だし。2場面目から後ろは、いまの `reel_anim.html` に hook を除いた場面を渡して作る。
  4. 2つをつないで `reel.mp4`（無音のAAC入り）。`cover.jpg` は出だしの 1.5 秒目から取る。

- [ ] **Step 1: テストを書く：**
  - `muse_filter(1920,1080,5.0)` → `("scale=-2:1920,crop=1080:1920,fps=30", 3.0)` を含む（横長は高さに合わせて切り抜く）。
  - `muse_filter(1080,1080,2.0)` → 長さ 2.5、`tpad=stop_mode=clone:stop_duration=0.5` を含む。
  - `muse_filter(1080,1920,2.8)` → 長さ 2.8、`tpad` を含まない。
  - `parse_args(["c.json","--only","A","--muse","A=x.mp4"])` → `(["c.json"], {"A"}, {"A":"x.mp4"})`。`--muse` に `--only` に無い id があれば `ValueError`。
- [ ] **Step 2:** `python -m unittest tests/test_build_muse.py` で失敗を確認。
- [ ] **Step 3:** 実装。`--only` のときは manifest のほかの項目を変えない。Muse なしの投稿は今までどおり。
- [ ] **Step 4:** テストが通ることを確認。
- [ ] **Step 5: 目で確認：** 手元のテスト動画（横長・正方形・縦長の3種類）で1本ずつ作り、`ffprobe` で 1080x1920・30fps・音声ありを確認。0.5秒目・1.5秒目・3.5秒目のコマを切り出して見て、1秒目で結論の文字が読めることを確認。
- [ ] **Step 6:** README のリールの節に `--only` と `--muse` を書いてコミット。

### Task 5: 組み込みの定期タスク（クラウド、1日3回）と週次タスクの変更

**Files:**
- Create: `skills/muse-apply/SKILL.md`（組み込みタスクの手順書。タスクの指示文は「この手順書を読んで従う」だけにする）
- Modify: `skills/ig-trend-analyst/SKILL.md` は変えない。週次タスクの指示文（RemoteTrigger `update`、`trig_01MRTkPFu2arohaNAavzQ2go`）に手順を足す。
- Modify: `supabase/functions/line-blog/index.ts`（`muse_fetch` を足す）

**Interfaces:**
- Consumes: `muse_requests`（Task 1）、`muse_send`（Task 2）、`--only/--muse`（Task 4）。
- Produces: 内部操作 `{"action":"muse_fetch","id":N}` → `{"url": 期限30分の署名つきURL}`（`net._http_response` の `content` から読む）。

- [ ] **Step 1:** `muse_fetch` を実装・配置。テスト行で `select private.blog_action('{"action":"muse_fetch","id":1}')` → 数秒後に `select content from net._http_response where id=<返った番号>` に `url` があることを確認。
- [ ] **Step 2:** `skills/muse-apply/SKILL.md` を書く。手順：
  1. `update public.muse_requests set status='expired' where status in ('sent','received') and post_at < now() + interval '40 minutes';`
  2. `status='received'` の行ごとに：`muse_fetch` → `curl` で `muse_in/<post_id>.mp4` に保存 → その投稿が入っている `content/*.json` を探す → `python3 tools/build.py <json> --only <post_id> --muse <post_id>=muse_in/<post_id>.mp4`。
  3. できた動画のコマ（0.5・1.5・3.5秒）を見て、文字が読めないときは作り直さずに `failed`（`error` に理由）。
  4. 成功した分をまとめて `git add media manifest.json` → コミット「Muse動画を組み込み（③④）」→ `git -c push.negotiate=true push origin HEAD:main`。push できたら `applied`（`applied_at`）。
  5. 直前にもう一度 40分のルールを確かめ、過ぎていたらその分は push に含めず `expired`。
  6. LINE は送らない。報告は日本語で短く。
- [ ] **Step 3:** 組み込みタスクを作る（RemoteTrigger `create`、`CRON_TZ=Asia/Tokyo 30 6,11,22 * * *`、リポジトリ act-thrive/ig-content、Supabase コネクタあり）。指示文：「`skills/muse-apply/SKILL.md` を読み、その手順どおりに進める。日本語で報告する。」
- [ ] **Step 4:** 週次タスクの指示文に足す（12. の直後）：
  - 各リールに `"muse": {"no", "pose", "prompt_ja", "prompt_en"}` を書く。プロンプトは hook の結論に合わせたくまの動き3〜5秒、オレンジのマフラーの茶色い子グマ、背景は無地のクリーム色、縦長 9:16、カメラ固定、**文字を入れない**。番号は投稿時刻の早い順に 1〜14。
  - push のあと、14行を `public.muse_requests` に insert（`week_start` は最初の投稿の日付、`hook_text` は hook の text の `**` と改行を取ったもの）→ `select private.blog_action('{"action":"muse_send","week_start":"…"}')`。送れなかったときだけ LINE で失敗を知らせる。
  - `build.py` は `muse` を無視して今までどおり作る（Muse なしの版が投稿の保険になる）。
- [ ] **Step 5: 通しの確認（1本）：** テスト用の投稿（2時間後に予定、テスト用の id `20991231-reel` などは使わず、実際の予定の1本を選ぶ）で、送る → ジンさんが動画を送る → 組み込みタスクを `run` → GitHub の `media/<id>/reel.mp4` が新しくなる → 行が `applied`。
- [ ] **Step 6:** CLAUDE.md（手元のみ）と README に、新しいタスクと流れを書く。コミット。

### Task 6: `igpost.py` — 投稿のときにインスタの曲をつける

**Files:**
- Modify: `server/igpost.py`
- Create: `tests/test_igpost_music.py`

**Interfaces:**
- Produces: `pick_audio(audios: list[dict], used: set[str]) -> str | None`（`audio_id` が `used` に無い最初のもの。全部使用済みなら先頭）。
- Produces: `reel_params(video:str, cover:str|None, caption:str, audio_id:str|None) -> dict`（`audio_id` があれば `audio_configuration` に JSON 文字列 `{"audio_id":…,"audio_volume":100,"video_volume":1}` を入れる）。
- 使った曲は既存の `read_set("used_audio.txt")` / `add_line("used_audio.txt", id)` で記録。`cfg.get("reel_music","on")` が `off` なら曲をつけない。

- [ ] **Step 1: テストを書く：** `pick_audio([{"audio_id":"1"},{"audio_id":"2"}], {"1"})=="2"`、`pick_audio([], set()) is None`、`pick_audio([{"audio_id":"1"}],{"1"})=="1"`。`reel_params(...,"9")["audio_configuration"]` を JSON として読むと `{"audio_id":"9","audio_volume":100,"video_volume":1}`。`audio_id=None` なら `audio_configuration` が無い。
- [ ] **Step 2:** `python -m unittest tests/test_igpost_music.py` で失敗を確認。
- [ ] **Step 3:** 実装。`publish()` のリール：曲を探す（`GET ig_audio`、`audio_type=music`、`user_id=ig`）→ 曲つきで作る。**探す・作る・待つのどこかで失敗したら、ログに書いて曲なしで作り直す**（投稿は止めない、LINE も送らない）。投稿できたら曲の id を記録。`--dry-run` のときは記録しない。
- [ ] **Step 4:** テストが通ることを確認。コミット・push。
- [ ] **Step 5: サーバーに反映（ジンさんがいるとき）：** ジンさんにエックスサーバーのファイルマネージャへログインしてもらい、サーバーの `ig_autopost/igpost.py`（場所は CLAUDE.md） を GitHub の版に差し替える（`config.ini` は触らない）。そのあと次の予定のリールで `python3 igpost.py --dry-run <id>` を実行してもらい、「テストOK」が出ることを確認。曲つきで失敗して曲なしに切り替わった場合はログの内容を見て、案B（著作権フリーの曲）を別のプランにする。
