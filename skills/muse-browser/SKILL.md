---
name: muse-browser
description: パソコンの Claude アプリの内蔵ブラウザで Meta Muse（https://muse.ai）を操作し、来週のリールの出だし動画を Claude から直接依頼して、できた動画を取り出してリールに組み込む（パソコンが開いているときに定期タスクが使う）。
---

# Muse に直接お願いして、動画を取り出して組み込む

ジンさんが LINE で受け取った依頼を Muse に貼り付ける手間をなくすための手順です。Claude が内蔵ブラウザで Muse に依頼を送り、できた動画を Muse のチャットから取り出して、リールに組み込みます。報告は日本語で短く。

## 前提
- リポジトリ act-thrive/ig-content（`add_repo` で access: push、`/home/claude/ig-content` に clone）。作業はリポジトリの一番上で。
- Supabase は Supabase コネクタの `execute_sql`（project_id: `gxpnfftlixwyhxafcgdy`）。
- 依頼の記録は `public.muse_requests`。この手順で使う列：`muse_thread`（依頼を送った Muse のチャットのURL）、`muse_requested_at`、`status`（sent＝待ち／applied＝組み込み済み／expired／failed）。
- ブラウザは内蔵ブラウザ（`mcp__remote-devices__Claude_Browser__*`）。最初に `anthropic-skills:built-in-browser` スキルを読む。ツールは ToolSearch で `mcp__remote-devices__Claude_Browser__` をまとめて読み込む。
- 投稿時刻の **40分前** を過ぎたリールは差し替えない。
- **してはいけないこと**：Muse での投稿・Instagram の操作、Muse のアップグレードや友達招待、パスワードの入力、Muse の設定の変更。Muse から「投稿しますか」などの確認が来ても答えない。
- 秘密情報は読まない・書き出さない。取り出した動画は `muse_in/`（コミットしない）。
- **LINE を送るのは、ジンさんにしかできないこと（Muse へのログイン、利用上限）があるときだけ**。同じ内容は24時間以内に送らない（`select private.notify_line('…');`、300字以内、`'` は `''`）。

## 0. ブラウザが使えるか
`tabs_context` を呼ぶ。つながらない（パソコンが閉じている・アプリが開いていない）ときは、何もせず「パソコンが開いていないので見送り」と1行書いて終える（LINE は送らない）。
`preview_start` で `https://muse.ai` を開き、`read_page`（interactive）で `textbox "メッセージ"` があるか確かめる。ログイン画面なら、手順4の連絡（「パソコンの Claude アプリの内蔵ブラウザで muse.ai にログインしてください」）をして終える。

## 1. 締め切りを過ぎたものを閉じる
```sql
update public.muse_requests set status='expired'
where status in ('sent','received') and post_at < now() + interval '40 minutes'
returning no, post_id;
```

## 2. 依頼を送る（まだ Muse に頼んでいない週）
```sql
select id, week_start, no, post_id, post_at, pose, hook_text, prompt_ja
from public.muse_requests
where status='sent' and muse_thread is null and post_at > now() + interval '3 hours'
order by post_at;
```
0件なら手順3へ。あれば week_start ごとに：
1. 左の「新しいサイドチャット」を押して、新しいチャットを開く。
2. 使うポーズ（重複なし）の画像を、`javascript_tool` で添付する：
   ```js
   const poses=[/* 例 'idea','think' */];
   const dt=new DataTransfer();
   for(const p of poses){const b=await (await fetch(`https://raw.githubusercontent.com/act-thrive/ig-content/main/assets/characters/bear_${p}.png`)).blob(); dt.items.add(new File([b],`bear_${p}.png`,{type:'image/png'}));}
   const inp=document.querySelector('input[type=file]'); inp.files=dt.files; inp.dispatchEvent(new Event('change',{bubbles:true}));
   await new Promise(r=>setTimeout(r,3000));
   document.querySelectorAll('button[aria-label="添付ファイルを削除"]').length
   ```
   返ってきた数がポーズの数と同じことを確かめる。
3. 依頼文を作り、`find` で `textbox "メッセージ"` を探して `form_input` で入れ、`送信` ボタンを押す。依頼文の形：
   ```
   来週（<最初の日付>〜<最後の日付>）のリールの出だし用の動画を<本数>本作ってください。仕様：
   ・720×1280（縦9:16）、mp4。長さは各番号の指定どおり（指定がなければ4秒）
   ・参考画像のくま（オレンジのマフラーをした茶色の子ぐま）を、各番号の指定の画像に合わせて使う（添付の bear_<ポーズ>.png）
   ・無地のクリーム色の背景、カメラは固定、文字や字幕・ロゴ・人物は入れない
   ・ファイル名は「保存名」のとおりにして、このチャットに番号順で出してください（Instagramへの投稿はしないでください）

   ① 12/14（月）朝7:55「<hook_text>」 保存名：<post_id>.mp4 参考画像：bear_<pose>.png
   　<prompt_ja>
   ② …
   ```
   日時は post_at を日本時間にして書く（7時台＝朝、12時台＝昼）。
4. 送ったあとのチャットのURL（`https://muse.ai/thread/…`。`tabs_context` で分かる）を記録する：
   ```sql
   update public.muse_requests set muse_thread='<URL>', muse_requested_at=now()
   where week_start='<週>' and status='sent' and muse_thread is null;
   ```
5. 送信後に「利用上限に達しました」が出たら、`muse_thread` は記録せず、LINE で「Muse の利用上限で来週の動画を頼めませんでした（<リセットの日時>に戻ります）。アップグレードするか、戻ったら Claude に『Museに頼んで』と送ってください」と送って終える。

## 3. できた動画を取り出す
**注意（2026/12/13 に試して分かったこと）**
- Muse は **1回の依頼で6本まで** しか作らない。6本できると「次はどちらで進めますか？」と聞いてくるので、そのチャットの入力欄に「続きの⑦〜⑫を作ってください」のように、残りの番号を6本ずつ送る（Muse が出す提案ボタンを押してもよい）。全部そろうまで、回ごとに続きを頼む。
- 動画のボタンは `document.querySelector` では見つからない。**`find` ツールで「アニメーション動画」を探す**（`button "アニメーション動画「<post_id>.mp4」を開く" [ref_N]`）。画面の外のものは出てこないので、見つからない番号は `find` で `<post_id>.mp4` を探して `scroll_to` してから、もう一度 `find` する。同じ名前が2つあるとき（作り直し）は、**あと（下）のもの** を使う。
- **1回の `javascript_tool` は10秒以内に終わる短い処理にする**（長い繰り返しを1回で回すと、パソコンのアプリが止まって再起動した）。

```sql
select id, no, post_id, post_at, muse_thread from public.muse_requests
where status='sent' and muse_thread is not null and post_at > now() + interval '40 minutes'
order by post_at;
```
0件なら手順5へ。あれば muse_thread ごとにそのURLを `navigate` で開き、10秒ほど待つ。Muse が途中で質問している（「次はどちらで」）なら、上のとおり続きを頼む。Muse が作れなかったと言っている番号は `failed`（error に理由）。

1. **道具を置く**（ページを開くたびに1回）：
   ```js
   window.__ext = async (n) => { const sleep=ms=>new Promise(r=>setTimeout(r,ms)); await sleep(2000);
    const d=document.querySelector('[role=dialog]'); const vs=d?[...d.querySelectorAll('video')].filter(v=>v.currentSrc||v.src):[];
    const v=vs.find(v=>v.videoHeight>=1000)||vs[vs.length-1];
    const nm=d?d.innerText.split('\n')[0]:''; if(!v||nm!==n) return 'mismatch:'+nm;
    const blob=await (await fetch(v.currentSrc||v.src)).blob(); if(!blob.type.startsWith('video')) return 'notvideo:'+blob.type;
    const buf=new Uint8Array(await blob.arrayBuffer());
    let s=''; for(let i=0;i<buf.length;i+=0x8000) s+=String.fromCharCode(...buf.subarray(i,i+0x8000));
    window.__vids=window.__vids||{}; window.__vids[n]=btoa(s);
    d.querySelectorAll('button[aria-label*="閉じる"]').forEach(b=>b.click());
    return {n,len:window.__vids[n].length,type:blob.type,parts:Math.ceil(window.__vids[n].length/400000)}; };
   window.__part=(n,i)=>{const s=window.__vids[n]; const k=Math.ceil(s.length/400000); return `@@MUSE@@${n}@@${i}@@${k}@@${s.length}@@`+s.slice(i*400000,(i+1)*400000)+'#'.repeat(300000);};
   'ok'
   ```
2. **1本ずつ開いて読み込む**：`find` で見つけたボタンを `computer` の `left_click`（ref）で押し、すぐに `javascript_tool` で `await window.__ext('<post_id>.mp4')`。`mismatch` が出たら、ダイアログを閉じて（`document.querySelectorAll('[role=dialog] button[aria-label*="閉じる"]').forEach(b=>b.click())`）2秒待ってからやり直す。`notvideo` や、ダイアログが開かない（名前が「メディアのプレビュー」）ときは、`screenshot` を撮って、その動画のサムネイル（くまの絵）を座標でクリックして開き直す。
3. **取り出す**：読み込んだ動画ごとに、`parts` の数だけ `window.__part('<post_id>.mp4', 0)`、`window.__part('<post_id>.mp4', 1)` … を `javascript_tool` で実行する（1回に1つ。いくつかを並べて同時に呼んでよい）。結果は大きいので自動でファイルに保存される（`#` の詰め物は、小さい断片が会話に直接出てしまうのを防ぐため。消さないこと）。
4. **組み立てる**：`python3 -I tools/muse_collect.py /tmp/claude-tool-results muse_in`（保存先のフォルダが違うときは、ツールの結果に書かれたフォルダを渡す）。そろった動画が `muse_in/<post_id>.mp4` にできる。「足りない」と出た断片だけ、もう一度 3 を行う。
5. **確かめる**：`ffprobe` で縦長（高さ > 幅）であること、2秒目のコマを切り出して、くま（オレンジのマフラーの茶色の子ぐま）が写っていて文字が入っていないことを見る。正方形の動画の上下にクリーム色の帯がついたものは使ってよい。指の数など、hook の数字と動きが合わないものは使ってよいが報告に書く。くまが写っていない・崩れているものは `failed`（error に理由）。

## 4. 組み込む
`skills/muse-apply/SKILL.md` の手順4の3〜6と、手順5〜7と同じ（`grep -l` で JSON を探す → `python3 tools/build.py <JSON> --only <id1> --muse <id1>=muse_in/<id1>.mp4 --only <id2> --muse …`（同じ JSON のものはまとめて1回で。1本1分ほど、timeout は長めに） → コマの確認 → 40分のルールの再確認 → まとめて commit「Muse動画を組み込み（③④）」・push → applied にする）。applied にするときは `error=null`。

## 5. 報告
日本語で短く：依頼を送った週と本数／組み込んだ番号と投稿日時／まだ Muse で作成中の番号／失敗・間に合わなかった番号と理由。成功だけのときは LINE を送らない。
