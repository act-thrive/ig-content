import json, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "server"))
import igpost  # noqa: E402


class PickAudioTest(unittest.TestCase):
    def test_skips_used(self):
        self.assertEqual(igpost.pick_audio([{"audio_id": "1"}, {"audio_id": "2"}], {"1"}), "2")

    def test_empty_is_none(self):
        self.assertIsNone(igpost.pick_audio([], set()))

    def test_all_used_falls_back_to_first(self):
        self.assertEqual(igpost.pick_audio([{"audio_id": "1"}], {"1"}), "1")

    def test_ids_are_strings(self):
        self.assertEqual(igpost.pick_audio([{"audio_id": 587784541076604}], set()), "587784541076604")


class ReelParamsTest(unittest.TestCase):
    def test_with_audio(self):
        p = igpost.reel_params("https://x/v.mp4", "https://x/c.jpg", "cap", "9")
        self.assertEqual(p["media_type"], "REELS")
        self.assertEqual(p["cover_url"], "https://x/c.jpg")
        self.assertEqual(json.loads(p["audio_configuration"]),
                         {"audio_id": "9", "audio_volume": 100, "video_volume": 1})

    def test_without_audio_or_cover(self):
        p = igpost.reel_params("https://x/v.mp4", None, "cap", None)
        self.assertNotIn("audio_configuration", p)
        self.assertNotIn("cover_url", p)
        self.assertEqual(p["share_to_feed"], "true")


if __name__ == "__main__":
    unittest.main()
