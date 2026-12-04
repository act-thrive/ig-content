# ig-content

Instagram（@556bear_556）の自動投稿用の素材置き場です。

- `content/*.json` … 投稿の中身（スライドの文章・リールの場面・キャプション）
- `tools/build.py` … 中身から画像（1080x1350）とリール動画（1080x1920）を作り、`manifest.json` に予定を書き込む
- `tools/reel_anim.html` … リールのアニメーション（くまが場面ごとにポーズを変えて登場する）のテンプレート
- `skills/ig-trend-analyst/SKILL.md` … 世の中の動向・流行りを分析して、来週の投稿計画（21本）を作る手順
- `trends/` … 毎週のトレンド分析の記録
- `assets/characters/` … マスコットのくま（`bear_<ポーズ>.png` は背景透過版、`_original` は元画像）。ポーズ：wave / point / idea / good / surprise / thanks / think
- `media/<id>/` … できあがった画像・動画
- `manifest.json` … 投稿予定表。エックスサーバーの igpost.py が1時間ごとに読み、時刻が来た投稿を行う

投稿枠：朝 7:55 リール／昼 12:25 リール／夜 19:55 カルーセル（日本時間。2026/12/10分から。それ以前は朝もカルーセル）

## リールの場面（scenes）
- `hook`：最初の一言（`kicker`, `text`, `sub`）
- `point`：ポイント（`no`, `text`, `lines`）
- `chat`：AIとのやりとりを再現（`label`, `prompt`, `reply`［1〜3行］, `tags`）
- `check`：チェックリスト（`head`, `items`［2〜3個］）
- `cta`：まとめ・フォローのお願い（`text`, `lines`）

くまのポーズは自動で選ばれます。変えたいときは場面やスライドに `"bear": "idea"` のように書きます（`"none"` で非表示）。

## Muse の動画で出だしを差し替える
- `python tools/build.py content/<週>.json --only <投稿id> --muse <投稿id>=muse_in/<投稿id>.mp4`
  - `--only` を付けると、その投稿だけを作り直す（manifest のほかの予定は変えない）。
  - `--muse` を付けたリールは、最初の場面（hook）を「Muse の動画（音は消す）＋ hook の文字」に差し替える。動画は 1080x1920 に切り抜き、2.5〜3.0 秒にそろえる（短いときは最後のコマで止める）。表紙は 1.5 秒目から取る。
- Muse の元動画は `muse_in/` に置く（公開しないので .gitignore 済み）。
- 流れ全体：土曜の週次タスクが LINE で依頼 → ジンさんが動画を LINE に送り返す → Supabase に保存（`public.muse_requests`）→ 組み込みタスク（`skills/muse-apply/SKILL.md`）が1日3回差し替えて push。

## 投稿の反応の集計
- サーバーの `igpost.py` が1日1回（朝5時以降の最初の実行）、最近45日の投稿の反応（リーチ・保存・シェア・いいね・コメント・再生）とフォロワー数を集計し、公開フォルダの `insights.json`（https://ai-work-note.com/ig-media/insights.json）に書き出す。
- 週次タスクが Supabase の `private.ig_insights_request()` → `private.ig_insights_import(番号)` で取り込み、`public.ig_insights` と `public.ig_account_daily` に記録する。
- 投稿JSONの `angle`（型）と `category`（話題／季節／定番／ブログ誘導）と突き合わせて、伸びた切り口を分析する（`skills/ig-trend-analyst/SKILL.md` の手順0）。

## Muse の動画でリールをまるごと作る（2026/12/4〜）
1. 土 22:13、このパソコンの定期タスクが `skills/muse-storyboard` に従い、`python tools/storyboard.py content/<ファイル>.json --only <ID>` で Codex に絵コンテを作らせ、`storyboards/<ID>.json`・`.md` を push して、LINE に依頼（①〜⑭）を送る。
2. ジンさんが Muse で動画を作り、LINE に番号順で送る。
3. 組み込みタスクが `build.py --muse <ID>=<動画>` を実行。`storyboards/<ID>.json` があれば、動画まるごとに絵コンテの時刻どおりテロップを重ねる（無ければ出だし3秒だけ差し替え）。
4. パソコンが止まっていた週は、土 23:43 のクラウドのタスク（`skills/muse-request`）が出だし3秒用の依頼を送る。
