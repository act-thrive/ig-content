"""ブラウザ（Muse のページ）から分けて読み出した動画の base64 をつなげて mp4 に戻す。

使い方:
  python3 -I tools/muse_join.py <出力.mp4> <期待する文字数> <断片1> [<断片2> ...]

断片は次のどちらでもよい:
  - javascript_tool の結果が大きすぎてファイルに保存されたときの、そのファイルのパス
    （中身は [{"type": "text", "text": "\"AAAA...\""}] の形の JSON）
  - base64 の文字列だけを書いたテキストファイル
"""
import base64
import json
import re
import sys


def piece(path: str) -> str:
    raw = open(path, encoding="utf-8").read().strip()
    text = raw
    try:
        data = json.loads(raw)
        if isinstance(data, list) and data and isinstance(data[0], dict):
            text = data[0].get("text", "")
        elif isinstance(data, str):
            text = data
    except json.JSONDecodeError:
        pass
    text = text.strip()
    m = re.match(r'^"?([A-Za-z0-9+/=]+)"?', text)
    if not m:
        raise SystemExit(f"base64 が見つかりません: {path}")
    return m.group(1)


def main() -> None:
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    out, expected, parts = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
    s = "".join(piece(p) for p in parts)
    if len(s) != expected:
        raise SystemExit(f"長さが合いません: {len(s)} / 期待 {expected}")
    data = base64.b64decode(s)
    if data[4:8] != b"ftyp":
        raise SystemExit("mp4 ではないようです")
    open(out, "wb").write(data)
    print(f"ok {out} {len(data)} bytes")


if __name__ == "__main__":
    main()
