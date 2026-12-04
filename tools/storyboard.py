#!/usr/bin/env python3
"""Codex でリールの絵コンテと Muse 用プロンプトを作る（このパソコンで動かす）

使い方:
  python tools/storyboard.py content/<ファイル>.json --only <投稿ID> [--only ...]
  （--only を省くと、そのファイルのリール全部）

storyboards/<投稿ID>.json（build.py が読む）と storyboards/<投稿ID>.md（人が読む）を作る。
最後に {"ok": [...], "failed": {ID: 理由}} を1行で表示する。
"""
import concurrent.futures, json, os, re, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, "tools")
OUT = os.path.join(ROOT, "storyboards")
POSES = ["wave", "point", "idea", "good", "surprise", "thanks", "think"]
DUR_MIN, DUR_MAX = 15, 28
LIMITS = {"kicker": (1, 16), "title": (3, 10), "body": (3, 18)}   # (行数, 1行の字数)
PARALLEL = 3


def scene_text(s):
    t = s.get("type")
    if t == "hook":
        return f"- つかみ（hook）：小見出し「{s.get('kicker', '')}」／見出し「{s['text']}」"
    if t == "point":
        return f"- ポイント {s.get('no', '')}：「{s['text']}」 補足「{' '.join(s.get('lines', []))}」"
    if t == "chat":
        return (f"- AIへの頼み方（{s.get('label', '')}）：頼む文「{s['prompt']}」 → AIの返事："
                + " ／ ".join(f"{tag} {r}" for tag, r in zip(s.get("tags", []), s.get("reply", []))))
    if t == "check":
        return f"- チェック「{s.get('head', '')}」：" + " ／ ".join(s.get("items", []))
    if t == "cta":
        return f"- 締め（cta・次回予告）：「{s['text']}」 フォローする理由「{' '.join(s.get('lines', []))}」"
    return f"- {json.dumps(s, ensure_ascii=False)}"


def build_prompt(post):
    tpl = open(os.path.join(HERE, "storyboard_prompt.md"), encoding="utf-8").read()
    body = "\n".join(scene_text(s) for s in post["scenes"])
    return tpl.replace("{content}", body)


def plain_len(s):
    return len(s.replace("**", ""))


def normalize(sb):
    """長さを 15〜28 秒に、テロップとカットを 0〜長さにすき間なく並べ直す。文字が長すぎたら ValueError"""
    sb = json.loads(json.dumps(sb))
    sb["duration"] = round(min(max(float(sb["duration"]), DUR_MIN), DUR_MAX), 1)
    if sb.get("pose") not in POSES:
        sb["pose"] = "wave"
    for key in ("telops", "cuts"):
        items = sorted(sb[key], key=lambda x: x["start"])
        if not items:
            raise ValueError(f"{key} が空です")
        items[0]["start"] = 0
        for a, b in zip(items, items[1:]):
            a["end"] = b["start"] = round(min(max(b["start"], a["start"] + 0.5), sb["duration"]), 2)
        items[-1]["end"] = sb["duration"]
        sb[key] = items
    for t in sb["telops"]:
        for k, (rows, width) in LIMITS.items():
            lines = t.get(k, "").split("\n") if t.get(k) else []
            if len(lines) > rows or any(plain_len(x) > width for x in lines):
                raise ValueError(f"テロップの{k}が長すぎます：{t.get(k)!r}（{rows}行・1行{width}字まで）")
    return sb


def to_markdown(sb, post):
    md = [f"# 絵コンテ：{post['id']}（{post.get('at', '')}）", "", f"**長さ** {sb['duration']}秒・縦9:16　**参考画像** bear_{sb['pose']}.png",
          "", f"**狙い** {sb['concept']}", "", "## カット", "", "| 時間 | 構図 | くまの演技 | カメラ | 光・色 | 音 |", "|---|---|---|---|---|---|"]
    for c in sb["cuts"]:
        md.append(f"| {c['start']}–{c['end']}s | {c['shot']} | {c['action']} | {c['camera']} | {c['light']} | {c['sound']} |")
    md += ["", "## テロップ（あとで重ねる）", "", "| 時間 | 小見出し | 見出し | 本文 |", "|---|---|---|---|"]
    for t in sb["telops"]:
        f = lambda s: s.replace("\n", "／")
        md.append(f"| {t['start']}–{t['end']}s | {f(t['kicker'])} | {f(t['title'])} | {f(t['body'])} |")
    md += ["", "## Muse に貼るプロンプト（日本語）", "", "```text", sb["prompt_ja"], "```", "",
           "## 同じプロンプト（English）", "", "```text", sb["prompt_en"], "```", ""]
    return "\n".join(md)


def run_codex(prompt, timeout=900):
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "out.json")
        r = subprocess.run(["codex", "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only",
                            "--output-schema", os.path.join(HERE, "storyboard_schema.json"), "-o", out, "-"],
                           input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=timeout,
                           shell=(os.name == "nt"))
        if r.returncode != 0 or not os.path.exists(out):
            raise RuntimeError("codex が失敗しました：" + (r.stderr or r.stdout)[-400:])
        txt = open(out, encoding="utf-8").read()
        m = re.search(r"\{.*\}", txt, re.S)
        return json.loads(m.group(0) if m else txt)


def make_one(post):
    prompt = build_prompt(post)
    try:
        sb = normalize(run_codex(prompt))
    except ValueError as e:   # 文字が長すぎたら、理由を添えてもう1回だけ
        sb = normalize(run_codex(prompt + f"\n\n## 前回の出力の問題\n{e}\nこの制限を必ず守って作り直してください。"))
    os.makedirs(OUT, exist_ok=True)
    json.dump(sb, open(os.path.join(OUT, f"{post['id']}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open(os.path.join(OUT, f"{post['id']}.md"), "w", encoding="utf-8").write(to_markdown(sb, post))
    return sb


def main(argv):
    paths, only, it = [], set(), iter(argv)
    for a in it:
        if a == "--only":
            only.add(next(it))
        else:
            paths.append(a)
    posts = [p for path in paths for p in json.load(open(path, encoding="utf-8"))["posts"]
             if p["type"] == "reel" and (not only or p["id"] in only)]
    ok, failed = [], {}
    with concurrent.futures.ThreadPoolExecutor(PARALLEL) as ex:
        futs = {ex.submit(make_one, p): p["id"] for p in posts}
        for f in concurrent.futures.as_completed(futs):
            pid = futs[f]
            try:
                f.result()
                ok.append(pid)
            except Exception as e:
                failed[pid] = str(e)[:300]
    print(json.dumps({"ok": sorted(ok), "failed": failed}, ensure_ascii=False))
    return 0 if ok or not posts else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
