import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import build  # noqa: E402


class MuseFilterTest(unittest.TestCase):
    def test_landscape_is_cropped_to_vertical_and_capped_at_3s(self):
        vf, dur = build.muse_filter(1920, 1080, 5.0)
        self.assertIn("scale=-2:1920,crop=1080:1920", vf)
        self.assertIn("fps=30", vf)
        self.assertEqual(dur, 3.0)

    def test_square_short_clip_is_padded_to_2_5s(self):
        vf, dur = build.muse_filter(1080, 1080, 2.0)
        self.assertEqual(dur, 2.5)
        self.assertIn("tpad=stop_mode=clone:stop_duration=0.5", vf)

    def test_vertical_clip_keeps_its_length(self):
        vf, dur = build.muse_filter(1080, 1920, 2.8)
        self.assertEqual(dur, 2.8)
        self.assertNotIn("tpad", vf)

    def test_narrow_clip_is_scaled_by_width(self):
        vf, _ = build.muse_filter(720, 1600, 3.0)
        self.assertIn("scale=1080:-2,crop=1080:1920", vf)


class ParseArgsTest(unittest.TestCase):
    def test_only_and_muse(self):
        self.assertEqual(build.parse_args(["c.json", "--only", "A", "--muse", "A=x.mp4"]),
                         (["c.json"], {"A"}, {"A": "x.mp4"}))

    def test_plain_paths(self):
        self.assertEqual(build.parse_args(["a.json", "b.json"]), (["a.json", "b.json"], set(), {}))

    def test_muse_without_only_is_error(self):
        with self.assertRaises(ValueError):
            build.parse_args(["c.json", "--only", "A", "--muse", "B=x.mp4"])


if __name__ == "__main__":
    unittest.main()
