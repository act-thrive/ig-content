# Muse の20秒動画でリールをまるごと作る 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 毎週のリール14本を「Codex の絵コンテ → ジンさんが Muse で20秒動画 → テロップを重ねて投稿」にする。

**Architecture:** 絵コンテは `tools/storyboard.py`（このパソコンで `codex exec --output-schema`）が `storyboards/<ID>.json/.md` に保存。組み込みは既存の `build.py --muse` が、`storyboards/<ID>.json` があればまるごと版に切り替える（コマンドは変えない）。依頼の送信・受け取り・組み込みタスクは既存のまま。

**Tech Stack:** Python 3（Playwright・ffmpeg）、Codex CLI、Supabase（muse_requests・muse_send）、ローカル定期タスク、claude.ai クラウドタスク。

**Spec:** docs/superpowers/specs/2026-12-04-muse-full-reels-design.md

## Global Constraints
- 映像に文字を入れない。テロップは帯（下端から300pxあけた位置）に重ねる。強調語 `**語**` はオレンジ。
- 体験談・誇大表現・健康医療の話題を入れない。人物・実在の商品・ロゴを出さない。
- 投稿40分前を過ぎたら差し替えない／失敗したら元のリールのまま（既存ルール）。
- LINE は prompt_ja のみ（英語は .md に残す）。1メッセージ5000字以内。
- 秘密情報は読まない・書き出さない。

## Review Focus
- 動画の長さが絵コンテと違う（例：15秒・30秒）→ テロップ時刻を長さに合わせて伸縮し、最後まで文字が出る。
- 横長・正方形の Muse 動画 → 1080x1920 に切り抜いても壊れない（既存 muse_filter と同じ扱い）。
- Codex の出力に telops の重なり・すき間・はみ出し → 正規化で直すか、不正ならそのリールだけ飛ばす。
- 音のない Muse 動画 → 無音を足して投稿できる動画にする。
- パソコンが止まった週 → 23:43 のクラウドの依頼が出だし版を送る。

---

### Task 1: build.py のまるごと版
**Files:** Modify `tools/build.py`；Test `tests/test_build_full.py`
**Interfaces:** Produces `scale_telops(telops, sb_dur, video_dur) -> list`, `telop_inner(t) -> str`, `make_reel_full(page, post, outdir, video, sb) -> ["reel.mp4","cover.jpg"]`, `load_storyboard(post_id) -> dict|None`（`storyboards/<id>.json`）。main は `--muse` 対象で storyboard があれば make_reel_full。
- [ ] テスト：scale_telops（20秒→20秒は同じ／20→25 で1.25倍／最後の end は動画の長さ）、telop_inner（`**質問**` が `<em>質問</em>`、改行が `<br>`、HTMLエスケープ）、load_storyboard（無ければ None）
- [ ] 失敗を確認 → 実装 → 成功を確認
- [ ] 12/6 の動画と試作の絵コンテで通しの確認（1080x1920・音あり・20秒、1.5/8.5/19秒のコマ）
- [ ] commit

### Task 2: tools/storyboard.py（Codex で絵コンテ）
**Files:** Create `tools/storyboard.py`, `tools/storyboard_schema.json`, `tools/storyboard_prompt.md`；Test `tests/test_storyboard.py`
**Interfaces:** Produces `build_prompt(post) -> str`、`normalize(sb, post) -> dict`（duration 15〜28、cuts と telops を 0〜duration に並べ直し、telop の文字数上限：kicker 16・title 1行10字×3行・body 1行18字×3行、超えたら ValueError）、`to_markdown(sb, post) -> str`、CLI `python tools/storyboard.py content/<f>.json --only <id> ...`（codex を最大3本並列、失敗したリールは飛ばして一覧を表示）。JSON の形：`{duration, concept, cuts:[{start,end,shot,action,camera,light,sound}], telops:[{start,end,kicker,title,body}], pose, prompt_ja, prompt_en}`。
- [ ] テスト（build_prompt にリールの hook と中身が入る、normalize の並べ直し・上限、to_markdown に表と両プロンプト）
- [ ] 実装、codex で 1本通し（12/9 のリール）
- [ ] commit

### Task 3: 手順書とタスク
**Files:** Create `skills/muse-storyboard/SKILL.md`；Modify `skills/muse-apply/SKILL.md`（まるごと版の確認コマ）、`skills/muse-request/SKILL.md`（23:43 の代わり役であることを明記）、README
- [ ] muse-storyboard：pull → 来週のリール（muse_requests に無いもの）→ storyboard.py → storyboards を push → muse_requests に14行（prompt_ja の先頭に「【長さN秒・縦9:16】」）→ muse_send → 失敗時だけ LINE
- [ ] ローカル定期タスク（土 22:13）を作る、muse-request のクラウドタスクを 23:43 に
- [ ] main に合流（ジンさんの OK 済み：設計承認時）
