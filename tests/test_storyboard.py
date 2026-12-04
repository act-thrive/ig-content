import copy, json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import storyboard  # noqa: E402

POST = {"id": "20261206-am", "type": "reel", "at": "2026-12-06T07:55:00+09:00", "scenes": [
    {"type": "hook", "kicker": "年末の振り返り", "text": "振り返りは\nAIに\n**質問**させる", "sec": 2},
    {"type": "chat", "label": "1つずつ聞いてもらう", "prompt": "今年の仕事を振り返りたい", "reply": ["Q1です"], "tags": ["Q1"]},
    {"type": "check", "head": "答えるときは", "items": ["社名は\nぼかす"]},
    {"type": "cta", "text": "お昼は\nスライドの\n頼み方", "lines": ["毎日1つ"]}]}
SB = json.load(open(os.path.join(os.path.dirname(__file__), "fixtures", "storyboard_sample.json"), encoding="utf-8"))


class TestBuildPrompt(unittest.TestCase):
    def test_has_content(self):
        p = storyboard.build_prompt(POST)
        for s in ["振り返りは", "今年の仕事を振り返りたい", "社名は", "お昼は", "16 字以内"]:
            self.assertIn(s, p)
        self.assertNotIn("{content}", p)


class TestNormalize(unittest.TestCase):
    def test_fills_gaps_and_clamps(self):
        sb = copy.deepcopy(SB)
        sb["duration"] = 40
        sb["telops"] = [sb["telops"][1], sb["telops"][0], sb["telops"][2]]   # 順番がばらばら
        sb["telops"][0]["start"] = 3.5                                       # すき間
        sb["pose"] = "dance"
        n = storyboard.normalize(sb)
        self.assertEqual(n["duration"], 28)
        self.assertEqual([t["start"] for t in n["telops"]][0], 0)
        for a, b in zip(n["telops"], n["telops"][1:]):
            self.assertEqual(a["end"], b["start"])
        self.assertEqual(n["telops"][-1]["end"], 28)
        self.assertEqual(n["pose"], "wave")

    def test_too_long_text(self):
        sb = copy.deepcopy(SB)
        sb["telops"][0]["title"] = "とても長い見出しの一行目ですよ"
        with self.assertRaises(ValueError):
            storyboard.normalize(sb)

    def test_emphasis_not_counted(self):
        sb = copy.deepcopy(SB)
        sb["telops"][0]["title"] = "**一二三四五六七八九十**"
        storyboard.normalize(sb)


class TestMarkdown(unittest.TestCase):
    def test_tables_and_prompts(self):
        md = storyboard.to_markdown(SB, POST)
        self.assertIn("20261206-am", md)
        self.assertIn("| 時間 |", md)
        self.assertIn("テスト", md)
        self.assertIn("test", md)


if __name__ == "__main__":
    unittest.main()
