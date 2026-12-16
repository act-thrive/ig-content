#!/usr/bin/env python3
"""Instagram投稿素材のビルド。

使い方:
  python3 tools/build.py content/2026-11-26.json [content/...json ...]

各JSONは {"posts": [...]} 形式。posts の各要素:
  カルーセル: {"id","at","type":"carousel","slides":[...],"caption"}
  リール    : {"id","at","type":"reel","scenes":[...],"caption"}
              scenes の type: hook / point / chat / check / cta（くまのアニメーションつき動画になる）
                chat : {"type":"chat","label","prompt","reply":[...],"tags":[...]}  AIとのやりとりを再現
                check: {"type":"check","head","items":[...]}                    チェックリスト
              各シーン・各スライドに "bear": "wave|point|idea|good|surprise|thanks|think|none" で、くまのポーズを指定できる（省略時は自動）
  at は "2026-11-26T08:00:00+09:00" のような日時（この時刻以降に投稿される）

出力:
  media/<id>/01.jpg ... （カルーセル 1080x1350）
  media/<id>/reel.mp4, cover.jpg （リール 1080x1920, H.264 + 無音AAC）
  manifest.json に予定を追加・更新（同じidは上書き）
"""
import html, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHAR_DIR = os.path.join(ROOT, "assets", "characters")
POSES = ["wave", "point", "idea", "good", "surprise", "thanks", "think"]
_BEAR_CACHE = {}


def bear(pose, width):
    """くま画像を data URI で返す（(uri, 縦横比)）。ファイルが無ければ None"""
    key = (pose, width)
    if key not in _BEAR_CACHE:
        path = os.path.join(CHAR_DIR, f"bear_{pose}.png")
        if not os.path.exists(path):
            _BEAR_CACHE[key] = None
        else:
            import base64, io
            from PIL import Image
            im = Image.open(path)
            im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
            buf = io.BytesIO(); im.save(buf, "PNG", optimize=True)
            _BEAR_CACHE[key] = ("data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(), im.height / im.width)
    return _BEAR_CACHE[key]


BRAND = "AIで仕事をラクにする｜非エンジニアの実践ノート"
HANDLE = "@556bear_556"

BASE_CSS = """
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Noto Sans CJK JP','Noto Sans JP',sans-serif;background:#F6F3EC;color:#1E2A3A;overflow:hidden}
.bar{position:absolute;left:0;top:0;width:100%;height:22px;background:#E8743B}
.brand{position:absolute;left:96px;bottom:70px;font-size:26px;color:#7A8594;letter-spacing:.04em}
.page{position:absolute;right:96px;bottom:70px;font-size:26px;color:#7A8594}
.kicker{display:inline-block;background:#1E2A3A;color:#fff;font-size:40px;font-weight:700;padding:14px 32px;border-radius:999px}
.title{font-weight:900;line-height:1.3;white-space:pre-line;display:block;width:100%}
.title em,.head em{font-style:normal;color:#E8743B}
.sub{font-size:44px;color:#4A5668;font-weight:500;white-space:pre-line}
.no{font-size:120px;font-weight:900;color:#E8743B;line-height:1}
.head{font-size:72px;font-weight:900;line-height:1.35;white-space:pre-line;display:block;width:100%}
.rule{width:120px;height:10px;background:#1E2A3A;margin:56px 0 60px}
.lines p{font-size:46px;line-height:1.75;font-weight:500}
.box{border-radius:28px;padding:40px 48px;margin-top:40px}
.box .lab{font-size:36px;font-weight:900;margin-bottom:14px}
.box .txt{font-size:46px;line-height:1.6;font-weight:700;white-space:pre-line}
.bad{background:#E9E5DC}.bad .lab{color:#8A8F98}.bad .txt{color:#6B7280}
.good{background:#1E2A3A;color:#fff}.good .lab{color:#F2A47B}
.follow{display:inline-block;background:#E8743B;color:#fff;font-size:44px;font-weight:900;padding:22px 48px;border-radius:999px}
"""

CAROUSEL_CSS = BASE_CSS + """
body{width:1080px;height:1350px}
.wrap{position:relative;width:100%;height:100%;padding:110px 96px}
.kicker{margin-top:150px}
.title{font-size:104px;margin-top:70px}
.sub{margin-top:60px}
.no{margin-top:60px}
.head{margin-top:36px}
.cta{display:flex;flex-direction:column;justify-content:center;height:100%;padding-bottom:120px}
.cta .head{font-size:88px}
.cta .lines p{font-size:44px;color:#4A5668}
.cta .follow{margin-top:70px;align-self:flex-start}
.bear{position:absolute;right:30px;bottom:0;filter:drop-shadow(0 10px 20px rgba(30,42,58,.18))}
.hasbear .page{top:56px;bottom:auto}
"""

FIT_JS = """
() => { for (const el of document.querySelectorAll('.title,.head,.box .txt')) {
  el.style.whiteSpace = 'pre'; let fs = parseFloat(getComputedStyle(el).fontSize);
  const max = el.parentElement.clientWidth - (el.classList.contains('txt') ? 0 : 0);
  while (el.scrollWidth > el.clientWidth + 1 && fs > 30) { fs -= 2; el.style.fontSize = fs + 'px'; }
} }
"""


def e(s):
    return html.escape(str(s))


def em(s):
    """「**強調**」を色付きにする"""
    out, parts = "", str(s).split("**")
    for i, p in enumerate(parts):
        out += f"<em>{e(p)}</em>" if i % 2 else e(p)
    return out


def slide_inner(s):
    t = s.get("type", "body")
    if t == "cover":
        return (f'<div class="kicker">{e(s["kicker"])}</div><div class="title">{em(s["title"])}</div>'
                f'<div class="sub">{e(s.get("sub", ""))}</div>')
    if t == "compare":
        return (f'<div class="no">{e(s.get("no", ""))}</div><div class="head">{em(s["head"])}</div>'
                f'<div class="box bad"><div class="lab">✕ {e(s.get("bad_label", "よくある例"))}</div><div class="txt">{e(s["bad"])}</div></div>'
                f'<div class="box good"><div class="lab">◯ {e(s.get("good_label", "おすすめ"))}</div><div class="txt">{e(s["good"])}</div></div>')
    if t == "cta":
        return (f'<div class="cta"><div class="head">{em(s["head"])}</div><div class="rule"></div><div class="lines">'
                + "".join(f"<p>{e(l)}</p>" for l in s.get("lines", []))
                + f'</div><div class="follow">{HANDLE} をフォロー</div></div>')
    return (f'<div class="no">{e(s.get("no", ""))}</div><div class="head">{em(s["head"])}</div><div class="rule"></div>'
            '<div class="lines">' + "".join(f"<p>{e(l)}</p>" for l in s.get("lines", [])) + "</div>")


def page_html(css, inner, i, n, bear_html=""):
    cls = ' class="hasbear"' if bear_html else ""
    return (f'<html><head><meta charset="utf-8"><style>{css}</style></head><body{cls}><div class="bar"></div>'
            f'<div class="wrap">{inner}</div>{bear_html}<div class="brand">{e(BRAND)}</div><div class="page">{i}/{n}</div></body></html>')


def slide_bear(post, s, i):
    """カルーセルのスライドに置くくま（表紙・本文・まとめ。比較スライドには置かない）"""
    t = s.get("type", "body")
    pose = s.get("bear")
    if pose == "none" or (t == "compare" and not pose):
        return ""
    seed = sum(map(ord, post["id"]))
    if not pose:  # 右下に置くので、右を指す point は自動では使わない
        if t == "cover":
            pose = ["idea", "surprise", "good", "think"][seed % 4]
        elif t == "cta":
            pose = ["wave", "thanks"][seed % 2]
        else:
            pose = ["think", "idea", "good"][(seed + i) % 3]
    width = {"cover": 380, "cta": 330}.get(t, 290)
    b = bear(pose, width)
    return f'<img class="bear" src="{b[0]}" style="width:{width}px">' if b else ""


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(" ".join(cmd[:3]) + "...\n" + r.stderr[-1500:])


MUSE_MIN, MUSE_MAX = 2.5, 3.0   # Muse の動画を使う長さ（秒）
ENC = ["-c:v", "libx264", "-preset", "veryfast", "-profile:v", "high", "-pix_fmt", "yuv420p",
       "-r", "30", "-b:v", "3000k", "-maxrate", "5M", "-bufsize", "8M",
       "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-movflags", "+faststart"]


def parse_args(argv):
    """['c.json', '--only', 'A', '--muse', 'A=x.mp4'] → (['c.json'], {'A'}, {'A': 'x.mp4'})"""
    paths, only, muse = [], set(), {}
    it = iter(argv)
    for a in it:
        if a == "--only":
            only.add(next(it))
        elif a == "--muse":
            k, _, v = next(it).partition("=")
            muse[k] = v
        else:
            paths.append(a)
    for k in muse:
        if k not in only:
            raise ValueError(f"--muse {k} は --only {k} と一緒に指定してください")
    return paths, only, muse


def muse_filter(w, h, dur):
    """Muse の動画を 1080x1920・30fps にそろえる ffmpeg の -vf と、使う長さ（秒）を返す"""
    scale = "scale=-2:1920" if w / h > 1080 / 1920 else "scale=1080:-2"
    vf = f"{scale},crop=1080:1920,setsar=1,fps=30"
    if dur < MUSE_MIN:
        vf += f",tpad=stop_mode=clone:stop_duration={round(MUSE_MIN - dur, 2):g}"
        return vf, MUSE_MIN
    return vf, round(min(dur, MUSE_MAX), 2)


HOOK_OVERLAY_CSS = """
*{margin:0;padding:0;box-sizing:border-box}
html,body{width:1080px;height:1920px;overflow:hidden;background:transparent;font-family:'Noto Sans CJK JP','Noto Sans JP',sans-serif;color:#1E2A3A}
.bar{position:absolute;left:0;top:0;width:100%;height:22px;background:#E8743B}
.card{position:absolute;left:60px;bottom:270px;width:960px;padding:40px 36px 44px;border-radius:48px;background:rgba(246,243,236,.86)}
.brand{font-size:26px;color:#7A8594;letter-spacing:.04em;margin-bottom:24px}
em{font-style:normal;color:#E8743B}
.kicker{display:inline-block;background:#1E2A3A;color:#fff;font-size:40px;font-weight:700;padding:14px 32px;border-radius:999px}
.title{font-size:92px;font-weight:900;line-height:1.24;white-space:pre;margin-top:28px}
.sub{font-size:46px;color:#4A5668;font-weight:500;margin-top:40px}
"""


def hook_overlay_png(page, hook, path):
    """hook の文字だけを、背景透明の 1080x1920 の画像にする（Muse の動画に重ねる用）"""
    inner = (f'<div class="bar"></div><div class="card"><div class="brand">AIで仕事をラクにする｜{e(HANDLE)}</div>'
             f'<div class="kicker">{e(hook.get("kicker") or "AI活用")}</div>'
             f'<div class="title">{em(hook["text"])}</div>'
             + (f'<div class="sub">{e(hook["sub"])}</div>' if hook.get("sub") else "") + "</div>")
    page.set_viewport_size({"width": 1080, "height": 1920})
    page.set_content(f'<html><head><meta charset="utf-8"><style>{HOOK_OVERLAY_CSS}</style></head><body>{inner}</body></html>')
    page.evaluate("""() => { const el = document.querySelector('.title'); let fs = 92;
      while (el.scrollWidth > 888 && fs > 30) { fs -= 2; el.style.fontSize = fs + 'px'; } }""")
    page.wait_for_timeout(150)
    page.screenshot(path=path, omit_background=True)


def probe(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                        "-of", "json", video], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffprobe failed: " + r.stderr[-500:])
    d = json.loads(r.stdout)
    st = d["streams"][0]
    return int(st["width"]), int(st["height"]), float(d["format"]["duration"])


def make_reel_muse(page, post, outdir, video):
    """出だし（hook）を「Muse の動画（音なし）＋ hook の文字」に差し替えたリール。
    文字の帯は下寄せ（Muse の動画はくまが中央・上下に余白があるため。下端270pxはインスタの説明文と重なるので空ける）"""
    scenes = post["scenes"]
    if not scenes or scenes[0].get("type") != "hook":
        raise ValueError(f"{post['id']}: 最初の場面が hook ではないので Muse の動画を入れられません")
    w, h, dur = probe(video)
    vf, length = muse_filter(w, h, dur)
    ov = os.path.join(outdir, "tmp_hook.png")
    hook_overlay_png(page, scenes[0], ov)
    opening = os.path.join(outdir, "tmp_open.mp4")
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-loop", "1", "-i", ov,
         "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
         "-filter_complex", f"[0:v]{vf}[bg];[bg][1:v]overlay=0:0:shortest=0,format=yuv420p[v]",
         "-map", "[v]", "-map", "2:a", "-t", f"{length:g}", *ENC, opening])
    make_reel(page, {**post, "scenes": scenes[1:]}, outdir, out="tmp_rest.mp4", cover=False)
    rest = os.path.join(outdir, "tmp_rest.mp4")
    final = os.path.join(outdir, "tmp_final.mp4")
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", opening, "-i", rest,
         "-filter_complex", "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]", *ENC, final])
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1.5", "-i", final, "-frames:v", "1", "-q:v", "3",
         os.path.join(outdir, "cover.jpg")])
    os.replace(final, os.path.join(outdir, "reel.mp4"))
    for f in (ov, opening, rest):
        os.remove(f)
    return ["reel.mp4", "cover.jpg"]


FULL_CSS = """
*{margin:0;padding:0;box-sizing:border-box}
html,body{width:1080px;height:1920px;overflow:hidden;background:transparent;font-family:'Noto Sans CJK JP','Noto Sans JP','Yu Gothic',sans-serif;color:#1E2A3A}
.brand{position:absolute;left:48px;top:64px;font-size:30px;font-weight:700;color:#fff;text-shadow:0 2px 8px rgba(0,0,0,.45)}
.card{position:absolute;left:54px;right:54px;bottom:300px;padding:34px 40px 40px;border-radius:40px;background:rgba(246,243,236,.9);box-shadow:0 10px 30px rgba(30,42,58,.18)}
.kicker{display:inline-block;background:#1E2A3A;color:#fff;font-size:36px;font-weight:700;padding:10px 28px;border-radius:999px}
.kicker em{color:#FFB27A}
.title{font-size:84px;font-weight:900;line-height:1.22;margin-top:20px;white-space:nowrap}
.body{font-size:50px;font-weight:700;line-height:1.45;margin-top:18px;color:#24324A;white-space:nowrap}
em{font-style:normal;color:#E8743B}
"""


def load_storyboard(post_id):
    """storyboards/<id>.json（Codex の絵コンテ）。無ければ None"""
    p = os.path.join(ROOT, "storyboards", f"{post_id}.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


def scale_telops(telops, sb_dur, video_dur):
    """絵コンテの時刻を、実際の動画の長さに合わせて伸び縮みさせる。最後の文字は動画の終わりまで出す"""
    k = video_dur / sb_dur
    out = [{**t, "start": round(t["start"] * k, 2), "end": round(t["end"] * k, 2)} for t in telops]
    if out:
        out[-1]["end"] = round(video_dur, 2)
    return out


def telop_inner(t):
    br = lambda s: em(s).replace("\n", "<br>")
    return (f'<div class="brand">{e(HANDLE)}</div><div class="card">'
            + (f'<div class="kicker">{br(t["kicker"])}</div>' if t.get("kicker") else "")
            + (f'<div class="title">{br(t["title"])}</div>' if t.get("title") else "")
            + (f'<div class="body">{br(t["body"])}</div>' if t.get("body") else "") + "</div>")


def make_reel_full(page, post, outdir, video, sb):
    """Muse の動画（まるごと）に、絵コンテの時刻どおりテロップを重ねたリール"""
    w, h, dur = probe(video)
    scale = "scale=-2:1920" if w / h > 1080 / 1920 else "scale=1080:-2"
    telops = scale_telops(sb["telops"], float(sb["duration"]), dur)
    page.set_viewport_size({"width": 1080, "height": 1920})
    pngs = []
    for i, t in enumerate(telops):
        page.set_content(f'<html><head><meta charset="utf-8"><style>{FULL_CSS}</style></head><body>{telop_inner(t)}</body></html>')
        page.evaluate("""() => { for (const [sel, max] of [['.title', 84], ['.body', 50]]) {
            const el = document.querySelector(sel); if (!el) continue; let fs = max;
            while (el.scrollWidth > 892 && fs > 24) { fs -= 2; el.style.fontSize = fs + 'px'; } } }""")
        page.wait_for_timeout(100)
        f = os.path.join(outdir, f"tmp_t{i}.png")
        page.screenshot(path=f, omit_background=True)
        pngs.append(f)
    has_audio = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                                "-of", "csv=p=0", video], capture_output=True, text=True).stdout.strip() != ""
    args = ["ffmpeg", "-y", "-loglevel", "error", "-i", video]
    for f in pngs:
        args += ["-i", f]
    if not has_audio:
        args += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]
    chain, last = [f"[0:v]{scale},crop=1080:1920,setsar=1,fps=30[b]"], "[b]"
    for i, t in enumerate(telops):
        chain.append(f"{last}[{i + 1}:v]overlay=0:0:enable='between(t,{t['start']},{t['end'] - 0.001:.3f})'[v{i}]")
        last = f"[v{i}]"
    chain.append(f"{last}format=yuv420p[vo]")
    audio = "0:a" if has_audio else f"{len(pngs) + 1}:a"
    tmp = os.path.join(outdir, "tmp_full.mp4")
    run(args + ["-filter_complex", ";".join(chain), "-map", "[vo]", "-map", audio, "-t", f"{dur:.3f}", *ENC, tmp])
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1.5", "-i", tmp, "-frames:v", "1", "-q:v", "3",
         os.path.join(outdir, "cover.jpg")])
    os.replace(tmp, os.path.join(outdir, "reel.mp4"))
    for f in pngs:
        os.remove(f)
    return ["reel.mp4", "cover.jpg"]


def make_reel(page, post, outdir, out="reel.mp4", cover=True):
    """くまのアニメーションつきリール（tools/reel_anim.html を1フレームずつ撮影して動画にする）"""
    tpl = open(os.path.join(ROOT, "tools", "reel_anim.html"), encoding="utf-8").read()
    bears = {}
    for p in POSES:
        b = bear(p, 640)
        if b:
            bears[p] = {"src": b[0], "r": b[1]}
    html_ = (tpl.replace("/*DATA*/null", json.dumps({"scenes": post["scenes"], "seed": int(post["id"][:8]) if post["id"][:8].isdigit() else 0}, ensure_ascii=False))
                .replace("/*BEARS*/{}", json.dumps(bears)))
    with tempfile.TemporaryDirectory() as td:
        hp = os.path.join(td, "reel.html")
        open(hp, "w", encoding="utf-8").write(html_)
        page.set_viewport_size({"width": 1080, "height": 1920})
        page.goto("file://" + hp)
        page.wait_for_timeout(400)
        total = page.evaluate("TOTAL")
        tmp = os.path.join(outdir, "tmp_reel.mp4")
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", "30", "-i", "-",
                               "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100", "-shortest",
                               "-c:v", "libx264", "-preset", "veryfast", "-profile:v", "high", "-pix_fmt", "yuv420p",
                               "-r", "30", "-b:v", "3000k", "-maxrate", "5M", "-bufsize", "8M",
                               "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-movflags", "+faststart", tmp],
                              stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        # 表紙は出だし（hook）の文字が出ている瞬間を使う（2秒の hook だと2.4秒目は次の場面になるため）
        hook_sec = post["scenes"][0].get("sec")
        cover_t = round(min(2.4, total, hook_sec * 0.75 if hook_sec else 2.4) * 30) / 30
        for f in range(int(total * 30)):
            t = f / 30
            page.evaluate(f"render({t})")
            shot = page.screenshot(type="jpeg", quality=92)
            ff.stdin.write(shot)
            if cover and abs(t - cover_t) < 1 / 60:
                open(os.path.join(outdir, "cover.jpg"), "wb").write(shot)
        ff.stdin.close()
        if ff.wait() != 0:
            raise RuntimeError("ffmpeg (reel) failed: " + ff.stderr.read().decode()[-1500:])
        os.replace(tmp, os.path.join(outdir, out))
    return ["reel.mp4", "cover.jpg"]


def make_carousel(page, post, outdir):
    slides = post["slides"]
    n = len(slides)
    if not 2 <= n <= 10:
        raise ValueError(f"{post['id']}: スライドは2〜10枚にしてください（{n}枚）")
    files = []
    page.set_viewport_size({"width": 1080, "height": 1350})
    for i, s in enumerate(slides, 1):
        page.set_content(page_html(CAROUSEL_CSS, slide_inner(s), i, n, slide_bear(post, s, i)))
        page.evaluate(FIT_JS)
        page.wait_for_timeout(150)
        png = os.path.join(outdir, f"{i:02d}.png")
        page.screenshot(path=png)
        jpg = os.path.join(outdir, f"{i:02d}.jpg")
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", png, "-q:v", "3", jpg])
        os.remove(png)
        files.append(f"{i:02d}.jpg")
    return files


def main(argv):
    from playwright.sync_api import sync_playwright
    paths, only, muse = parse_args(argv)
    mpath = os.path.join(ROOT, "manifest.json")
    manifest = json.load(open(mpath, encoding="utf-8")) if os.path.exists(mpath) else {"items": []}
    items = {it["id"]: it for it in manifest["items"]}
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        for path in paths:
            for post in json.load(open(path, encoding="utf-8"))["posts"]:
                if only and post["id"] not in only:
                    continue
                if len(post.get("caption", "")) > 2200:
                    raise ValueError(f"{post['id']}: キャプションが2200字を超えています")
                outdir = os.path.join(ROOT, "media", post["id"])
                os.makedirs(outdir, exist_ok=True)
                for f in os.listdir(outdir):
                    os.remove(os.path.join(outdir, f))
                if post["type"] == "reel" and post["id"] in muse and load_storyboard(post["id"]):
                    files = make_reel_full(page, post, outdir, muse[post["id"]], load_storyboard(post["id"]))
                elif post["type"] == "reel" and post["id"] in muse:
                    files = make_reel_muse(page, post, outdir, muse[post["id"]])
                elif post["type"] == "reel":
                    files = make_reel(page, post, outdir)
                else:
                    files = make_carousel(page, post, outdir)
                items[post["id"]] = {"id": post["id"], "at": post["at"], "type": post["type"],
                                     "files": [f"media/{post['id']}/{f}" for f in files],
                                     "caption": post["caption"]}
                print("built", post["id"], post["type"], len(files))
        b.close()
    manifest["items"] = sorted(items.values(), key=lambda x: x["at"])
    json.dump(manifest, open(mpath, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("manifest items:", len(manifest["items"]))


if __name__ == "__main__":
    main(sys.argv[1:])
