"""ブラウザから印つきで読み出した動画の断片を、フォルダの中から自動で探して mp4 に戻す。

ブラウザ側では window.__part(name, i) が
  @@MUSE@@<name>@@<i>@@<断片の数>@@<base64 の全長>@@<base64 の断片>#####...
の形の文字を返す（大きいので、ツールの結果はファイルに保存される）。

使い方:
  python3 -I tools/muse_collect.py <探すフォルダ> <出力フォルダ>
そろった動画だけを <出力フォルダ>/<name> に書き、足りない断片を表示する。
"""
import base64
import os
import re
import sys

PAT = re.compile(r"@@MUSE@@([\w.\-]+)@@(\d+)@@(\d+)@@(\d+)@@([A-Za-z0-9+/=]*)")


def main() -> None:
    src, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    parts: dict[str, dict] = {}
    for root, _, files in os.walk(src):
        for f in files:
            p = os.path.join(root, f)
            try:
                head = open(p, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            for m in PAT.finditer(head):
                name, i, k, total, data = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4)), m.group(5)
                d = parts.setdefault(name, {"k": k, "total": total, "p": {}})
                d["p"][i] = data
    for name, d in sorted(parts.items()):
        missing = [i for i in range(d["k"]) if i not in d["p"]]
        if missing:
            print(f"足りない {name}: 断片 {missing}")
            continue
        s = "".join(d["p"][i] for i in range(d["k"]))
        if len(s) != d["total"]:
            print(f"長さが合わない {name}: {len(s)} / {d['total']}")
            continue
        data = base64.b64decode(s)
        if data[4:8] != b"ftyp":
            print(f"mp4 ではない {name}")
            continue
        open(os.path.join(out, name), "wb").write(data)
        print(f"ok {name} {len(data)} bytes")


if __name__ == "__main__":
    main()
