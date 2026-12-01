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

## 投稿の反応の集計
- サーバーの `igpost.py` が1日1回（朝5時以降の最初の実行）、最近45日の投稿の反応（リーチ・保存・シェア・いいね・コメント・再生）とフォロワー数を集計し、公開フォルダの `insights.json`（https://ai-work-note.com/ig-media/insights.json）に書き出す。
- 週次タスクが Supabase の `private.ig_insights_request()` → `private.ig_insights_import(番号)` で取り込み、`public.ig_insights` と `public.ig_account_daily` に記録する。
- 投稿JSONの `angle`（型）と `category`（話題／季節／定番／ブログ誘導）と突き合わせて、伸びた切り口を分析する（`skills/ig-trend-analyst/SKILL.md` の手順0）。
