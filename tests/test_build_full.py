import json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import build  # noqa: E402

SB = json.load(open(os.path.join(os.path.dirname(__file__), "fixtures", "storyboard_sample.json"), encoding="utf-8"))


class TestScaleTelops(unittest.TestCase):
    def test_same_length(self):
        t = build.scale_telops(SB["telops"], 20, 20)
        self.assertEqual([(x["start"], x["end"]) for x in t], [(0, 3), (3, 11), (11, 20)])

    def test_longer_video(self):
        t = build.scale_telops(SB["telops"], 20, 25)
        self.assertEqual([(x["start"], x["end"]) for x in t], [(0, 3.75), (3.75, 13.75), (13.75, 25)])

    def test_last_end_is_video_length(self):
        t = build.scale_telops(SB["telops"], 20, 17.3)
        self.assertEqual(t[-1]["end"], 17.3)


class TestTelopInner(unittest.TestCase):
    def test_em_and_br(self):
        h = build.telop_inner(SB["telops"][0])
        self.assertIn("<em>質問</em>", h)
        self.assertIn("<br>", h)
        self.assertIn("年末の振り返り", h)

    def test_escape_and_empty(self):
        h = build.telop_inner({"kicker": "a<b", "title": "", "body": "x"})
        self.assertIn("a&lt;b", h)
        self.assertNotIn('class="title"', h)


class TestLoadStoryboard(unittest.TestCase):
    def test_missing(self):
        self.assertIsNone(build.load_storyboard("no-such-id-xyz"))


if __name__ == "__main__":
    unittest.main()
