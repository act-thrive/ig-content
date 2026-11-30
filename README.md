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

投稿枠：朝 7:55 カルーセル／昼 12:25 リール／夜 19:55 カルーセル（日本時間）

## リールの場面（scenes）
- `hook`：最初の一言（`kicker`, `text`, `sub`）
- `point`：ポイント（`no`, `text`, `lines`）
- `chat`：AIとのやりとりを再現（`label`, `prompt`, `reply`［1〜3行］, `tags`）
- `check`：チェックリスト（`head`, `items`［2〜3個］）
- `cta`：まとめ・フォローのお願い（`text`, `lines`）

くまのポーズは自動で選ばれます。変えたいときは場面やスライドに `"bear": "idea"` のように書きます（`"none"` で非表示）。
