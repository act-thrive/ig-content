#!/usr/bin/env python3
"""Instagram自動投稿（予定表方式：カルーセル＋リール、1日複数回）

GitHub（act-thrive/ig-content）の manifest.json に書かれた予定のうち、
時刻が来たものを投稿します。cronで1時間ごとに実行してください。

使い方:
  python3 igpost.py                  時刻が来た投稿を行う（cron用）
  python3 igpost.py --list           これからの予定を表示（投稿しない）
  python3 igpost.py --dry-run ID     指定IDを投稿直前まで確認（投稿しない）
  python3 igpost.py --now ID         指定IDを今すぐ投稿
  python3 igpost.py --insights       投稿の反応（リーチ・保存など）を今すぐ集計する

投稿の反応は1日1回自動で集計し、公開フォルダの insights.json に書き出します
（Claudeの週次タスクがこれを読み、どの投稿が伸びたかを分析に使います）。
"""
import configparser, datetime, json, os, shutil, sys, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
API = "https://graph.facebook.com/v25.0"
JST = datetime.timezone(datetime.timedelta(hours=9))
MAX_LATE_HOURS = 12      # 予定時刻からこれ以上遅れたものは投稿しない
MAX_PER_RUN = 2          # 1回の実行で投稿する最大数
KEEP_DAYS = 14           # 投稿済み素材をサーバーに残す日数
INSIGHT_DAYS = 45        # 反応を集計する対象（投稿から何日以内か）
INSIGHT_HOUR = 5         # この時刻（日本時間）以降の最初の実行で、1日1回集計する


def parse_at(s):
    """'2026-11-25T07:55:00+09:00' を日本時間の日時に（古いPythonでも動くように自前で変換）"""
    s = s.strip()
    base = datetime.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")
    rest = s[19:]
    if rest in ("", "Z"):
        tz = JST if rest == "" else datetime.timezone.utc
    else:
        sign = -1 if rest[0] == "-" else 1
        hh, mm = rest[1:].split(":")
        tz = datetime.timezone(sign * datetime.timedelta(hours=int(hh), minutes=int(mm)))
    return base.replace(tzinfo=tz)


def log(msg):
    line = f"[{datetime.datetime.now(JST):%Y-%m-%d %H:%M:%S}] {msg}"
    print(line)
    with open(os.path.join(HERE, "igpost.log"), "a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_cfg():
    cp = configparser.ConfigParser()
    cp.read(os.path.join(HERE, "config.ini"), encoding="utf-8")
    return cp["instagram"]


def call(method, path, token, **params):
    params["access_token"] = token
    data = urllib.parse.urlencode(params).encode()
    url = f"{API}/{path}"
    req = urllib.request.Request(url + "?" + data.decode()) if method == "GET" else urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"APIエラー {e.code}: {e.read().decode(errors='replace')}") from None


def notify(cfg, text):
    tok, uid = cfg.get("line_token", "").strip(), cfg.get("line_user_id", "").strip()
    if not tok or "ここに" in tok or not uid:
        return
    body = json.dumps({"to": uid, "messages": [{"type": "text", "text": text[:4900]}]}).encode()
    req = urllib.request.Request("https://api.line.me/v2/bot/message/push", data=body, method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + tok})
    try:
        urllib.request.urlopen(req, timeout=30).read()
    except Exception as e:
        log(f"LINE通知に失敗しました: {e}")


def short_error(e):
    msg = str(e)
    try:
        err = json.loads(msg.split(": ", 1)[1])["error"]
        return err.get("error_user_msg") or err.get("error_user_title") or err.get("message") or msg
    except Exception:
        return msg[:300]


def fetch(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": "igpost/1.0", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def manifest_url(cfg):
    return cfg.get("manifest_url", "https://raw.githubusercontent.com/act-thrive/ig-content/main/manifest.json").strip()


def load_manifest(cfg):
    url = manifest_url(cfg)
    data = fetch(url + ("&" if "?" in url else "?") + "t=" + str(int(time.time())))
    return json.loads(data.decode("utf-8"))["items"]


def media_paths(cfg):
    d = cfg.get("media_dir", os.path.join(os.path.dirname(HERE), "public_html", "ig-media")).strip()
    base = cfg.get("media_base_url", "https://ai-work-note.com/ig-media").strip().rstrip("/")
    return d, base


def stage_files(cfg, item):
    """GitHubから素材を取得し、サーバーの公開フォルダに置いて公開URLを返す"""
    raw_base = manifest_url(cfg).rsplit("/", 1)[0]
    mdir, mbase = media_paths(cfg)
    dest = os.path.join(mdir, item["id"])
    os.makedirs(dest, exist_ok=True)
    urls = {}
    for rel in item["files"]:
        name = os.path.basename(rel)
        path = os.path.join(dest, name)
        if not os.path.exists(path) or os.path.getsize(path) == 0:
            data = fetch(f"{raw_base}/{urllib.parse.quote(rel)}", timeout=300)
            with open(path + ".part", "wb") as f:
                f.write(data)
            os.replace(path + ".part", path)
        urls[name] = f"{mbase}/{urllib.parse.quote(item['id'])}/{urllib.parse.quote(name)}"
    # 公開URLで取得できるか確認
    for name, u in urls.items():
        req = urllib.request.Request(u, method="HEAD", headers={"User-Agent": "igpost/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            ctype = r.headers.get("Content-Type", "")
            if r.status != 200 or not (ctype.startswith("image/") or ctype.startswith("video/")):
                raise RuntimeError(f"素材の公開URLが正しくありません: {u}（{r.status} {ctype}）")
    return [urls[os.path.basename(rel)] for rel in item["files"]]


def wait_ready(cid, token, tries=60, sleep=10):
    for _ in range(tries):
        res = call("GET", cid, token, fields="status_code,status")
        st = res.get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"メディアの準備に失敗しました（{st} {res.get('status', '')}）")
        time.sleep(sleep)
    raise RuntimeError("メディアの準備がタイムアウトしました")


def pick_audio(audios, used):
    """流行りの曲の一覧から、まだ使っていない最初の曲の id を返す（全部使用済みなら先頭、空なら None）"""
    ids = [str(a["audio_id"]) for a in audios if a.get("audio_id")]
    for i in ids:
        if i not in used:
            return i
    return ids[0] if ids else None


def reel_params(video, cover, caption, audio_id):
    """リールを作るときの引数。audio_id があればインスタの曲をつける（動画自体の音はほぼ消す）"""
    params = dict(media_type="REELS", video_url=video, caption=caption, share_to_feed="true")
    if cover:
        params["cover_url"] = cover
    if audio_id:
        params["audio_configuration"] = json.dumps({"audio_id": str(audio_id), "audio_volume": 100, "video_volume": 1})
    return params


def find_audio(cfg):
    """Audio API で流行りの曲を探す。使えない設定・エラーのときは None（投稿は止めない）"""
    if cfg.get("reel_music", "on").strip().lower() == "off":
        return None
    try:
        res = call("GET", "ig_audio", cfg["token"], audio_type="music", user_id=cfg["ig_user_id"])
        return pick_audio(res.get("audio", []), read_set("used_audio.txt"))
    except Exception as e:
        log(f"曲を探せませんでした（曲なしで投稿します）: {short_error(e)}")
        return None


def publish(cfg, item, dry=False):
    token, ig = cfg["token"], cfg["ig_user_id"]
    urls = stage_files(cfg, item)
    if item["type"] == "reel":
        video = next(u for u in urls if u.endswith(".mp4"))
        cover = next((u for u in urls if u.endswith(".jpg")), None)
        audio_id = find_audio(cfg)
        try:
            cid = call("POST", f"{ig}/media", token, **reel_params(video, cover, item["caption"], audio_id))["id"]
            wait_ready(cid, token)
            if not dry:
                mid = call("POST", f"{ig}/media_publish", token, creation_id=cid)["id"]
        except Exception as e:
            if not audio_id:
                raise
            log(f"{item['id']}: 曲つきで作れませんでした（曲なしで作り直します）: {short_error(e)}")
            audio_id = None
            cid = call("POST", f"{ig}/media", token, **reel_params(video, cover, item["caption"], None))["id"]
            wait_ready(cid, token)
            if not dry:
                mid = call("POST", f"{ig}/media_publish", token, creation_id=cid)["id"]
        if dry:
            return "テストOK（投稿の準備まで成功・投稿はしていません）" + (f"／曲 {audio_id}" if audio_id else "／曲なし")
        if audio_id:
            add_line("used_audio.txt", audio_id)
        return mid
    else:
        children = []
        for u in urls:
            children.append(call("POST", f"{ig}/media", token, image_url=u, is_carousel_item="true")["id"])
        for c in children:
            wait_ready(c, token, tries=30, sleep=5)
        cid = call("POST", f"{ig}/media", token, media_type="CAROUSEL", children=",".join(children),
                   caption=item["caption"])["id"]
        wait_ready(cid, token, tries=30, sleep=5)
    if dry:
        return "テストOK（投稿の準備まで成功・投稿はしていません）"
    return call("POST", f"{ig}/media_publish", token, creation_id=cid)["id"]


def read_set(name):
    p = os.path.join(HERE, name)
    return set(open(p, encoding="utf-8").read().split()) if os.path.exists(p) else set()


def add_line(name, text):
    with open(os.path.join(HERE, name), "a", encoding="utf-8") as f:
        f.write(text + "\n")


def cleanup(cfg, items):
    mdir, _ = media_paths(cfg)
    if not os.path.isdir(mdir):
        return
    limit = datetime.datetime.now(JST) - datetime.timedelta(days=KEEP_DAYS)
    ats = {it["id"]: parse_at(it["at"]) for it in items}
    for name in os.listdir(mdir):
        at = ats.get(name)
        if at is None or at < limit:
            p = os.path.join(mdir, name)
            if os.path.isdir(p) and os.path.getmtime(p) < limit.timestamp():
                shutil.rmtree(p, ignore_errors=True)


def low_stock_alert(cfg, items, now):
    future = [it for it in items if parse_at(it["at"]) > now]
    days_left = 0
    if future:
        days_left = (parse_at(future[-1]["at"]) - now).total_seconds() / 86400
    if days_left < 2:
        stamp = now.strftime("%Y-%m-%d")
        if stamp not in read_set("alert_days.txt"):
            add_line("alert_days.txt", stamp)
            notify(cfg, f"⚠️ Instagram：予約済みの投稿が残り{len(future)}件（約{max(days_left, 0):.1f}日分）です。"
                        "自動作成がうまく動いていない可能性があるので、Claudeに確認を頼んでください。")


def metric_value(d):
    if "total_value" in d:
        return d["total_value"].get("value")
    vals = d.get("values") or [{}]
    return vals[0].get("value")


def media_insights(mid, token):
    """1つの投稿の反応。指標の組み合わせが通らない場合は少ない組み合わせで再試行する"""
    for metrics in ("reach,saved,shares,total_interactions,views", "reach,saved,shares,total_interactions", "reach,saved"):
        try:
            res = call("GET", f"{mid}/insights", token, metric=metrics)
            return {d["name"]: metric_value(d) for d in res.get("data", [])}
        except Exception:
            continue
    return {}


def collect_insights(cfg, items):
    """最近の投稿の反応を集計し、公開フォルダの insights.json に書き出す"""
    token, ig = cfg["token"], cfg["ig_user_id"]
    now = datetime.datetime.now(JST)
    since = now - datetime.timedelta(days=INSIGHT_DAYS)
    acct = call("GET", ig, token, fields="username,followers_count,follows_count,media_count")
    medias, res = [], call("GET", f"{ig}/media", token, limit=50,
                           fields="id,media_type,media_product_type,timestamp,permalink,caption,like_count,comments_count")
    while True:
        batch = res.get("data", [])
        medias += batch
        nxt = res.get("paging", {}).get("next")
        if not batch or not nxt or parse_at(batch[-1]["timestamp"][:19] + "+00:00") < since:
            break
        res = json.loads(fetch(nxt).decode())
    # 投稿IDとの対応（投稿時の記録 → なければ予定時刻に近いものを当てる）
    by_media = {}
    p = os.path.join(HERE, "posted_media.txt")
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            parts = line.split()
            if len(parts) == 2:
                by_media[parts[1]] = parts[0]
    ats = [(parse_at(it["at"]), it) for it in items]
    out = []
    for m in medias:
        ts = parse_at(m["timestamp"][:19] + "+00:00")
        if ts < since:
            continue
        kind = "reel" if m.get("media_product_type") == "REELS" else ("carousel" if m.get("media_type") == "CAROUSEL_ALBUM" else "other")
        pid = by_media.get(m["id"])
        if not pid:
            near = [(abs((ts - at).total_seconds()), it["id"]) for at, it in ats
                    if it["type"] == kind and datetime.timedelta(minutes=-10) <= ts - at <= datetime.timedelta(hours=MAX_LATE_HOURS)]
            pid = min(near)[1] if near else None
        row = {"post_id": pid, "media_id": m["id"], "type": kind, "posted_at": ts.astimezone(JST).isoformat(),
               "permalink": m.get("permalink"), "caption_head": (m.get("caption") or "").split("\n")[0][:80],
               "likes": m.get("like_count"), "comments": m.get("comments_count")}
        row.update(media_insights(m["id"], token))
        out.append(row)
    data = {"updated_at": now.isoformat(), "username": acct.get("username"),
            "followers": acct.get("followers_count"), "follows": acct.get("follows_count"),
            "media_count": acct.get("media_count"), "items": out}
    mdir, mbase = media_paths(cfg)
    os.makedirs(mdir, exist_ok=True)
    path = os.path.join(mdir, "insights.json")
    with open(path + ".part", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(path + ".part", path)
    log(f"反応を集計しました（{len(out)}件、フォロワー {acct.get('followers_count')}）→ {mbase}/insights.json")


def daily_insights(cfg, items, now):
    stamp = now.strftime("%Y-%m-%d")
    if now.hour < INSIGHT_HOUR or stamp in read_set("insights_days.txt"):
        return
    try:
        collect_insights(cfg, items)
        add_line("insights_days.txt", stamp)
    except Exception as e:  # 集計の失敗で投稿を止めない（LINE通知もしない）
        log(f"反応の集計に失敗: {e}")


def main():
    cfg = load_cfg()
    if not cfg.get("token") or "ここに" in cfg.get("token"):
        log("config.ini にトークンが入っていません")
        sys.exit(1)
    items = load_manifest(cfg)
    now = datetime.datetime.now(JST)
    posted = read_set("posted_ids.txt")

    if "--insights" in sys.argv:
        collect_insights(cfg, items)
        return
    if "--list" in sys.argv:
        for it in items:
            mark = "済" if it["id"] in posted else "  "
            print(mark, it["at"], it["type"], it["id"], len(it["files"]))
        return
    for flag in ("--dry-run", "--now"):
        if flag in sys.argv:
            iid = sys.argv[sys.argv.index(flag) + 1]
            item = next(it for it in items if it["id"] == iid)
            try:
                res = publish(cfg, item, dry=(flag == "--dry-run"))
                if flag == "--now":
                    add_line("posted_ids.txt", iid)
                    add_line("posted_media.txt", f"{iid} {res}")
                log(f"{iid}: {res}")
                notify(cfg, f"🧪 Instagram {iid}（{item['type']}）：{res}" if flag == "--dry-run" else f"✅ Instagram：{iid} を投稿しました。")
            except Exception as e:
                log(f"{iid} でエラー: {e}")
                notify(cfg, f"❌ Instagram {iid} でエラー：{short_error(e)}")
            return

    fail_counts = {}
    p = os.path.join(HERE, "failed_ids.txt")
    if os.path.exists(p):
        for l in open(p, encoding="utf-8").read().split():
            fail_counts[l] = fail_counts.get(l, 0) + 1

    done = 0
    for it in items:
        if done >= MAX_PER_RUN:
            break
        at = parse_at(it["at"])
        if it["id"] in posted or at > now or now - at > datetime.timedelta(hours=MAX_LATE_HOURS):
            continue
        if fail_counts.get(it["id"], 0) >= 3:
            continue
        try:
            mid = publish(cfg, it)
            add_line("posted_ids.txt", it["id"])
            add_line("posted_media.txt", f"{it['id']} {mid}")
            log(f"{it['id']}（{it['type']}）を投稿しました（media_id={mid}）")
            done += 1
        except Exception as e:
            add_line("failed_ids.txt", it["id"])
            n = fail_counts.get(it["id"], 0) + 1
            log(f"{it['id']} の投稿に失敗（{n}回目）: {e}")
            if n == 3:
                notify(cfg, f"❌ Instagram：{it['id']}（{'リール' if it['type'] == 'reel' else '投稿'}）が3回続けて投稿できませんでした。"
                            f"\n原因：{short_error(e)}\nClaudeに確認を頼んでください。")
    low_stock_alert(cfg, items, now)
    cleanup(cfg, items)
    daily_insights(cfg, items, now)


if __name__ == "__main__":
    main()
