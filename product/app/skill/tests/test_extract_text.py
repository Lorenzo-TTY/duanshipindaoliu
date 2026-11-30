"""文本特征抽取 golden 测试（3 条真实文案）。"""
import unittest

from . import _util  # noqa: F401
import _common as C
import extract_text_features as T


def run_extract(fixture: str, duration: float) -> dict:
    path = _util.SKILL_ROOT / "tests" / "fixtures" / fixture
    text = path.read_text(encoding="utf-8-sig")
    segments = T.parse_timeline(text, duration)
    payload = {"schema_version": "1.0.0", "video_id": fixture, "duration_s": duration,
               "category": {"category_id": "beauty_base"},
               "transcript": {"segments": [{"start": s["start"], "end": s["end"], "text": s["text"]} for s in segments]}}
    kw = C.load_text_keywords()
    reg = C.load_feature_registry()
    return T.extract(segments, duration, payload, kw, reg)


def fv(doc: dict, fid: str):
    return C.get_value(doc["features"], fid)


class TestGolden43(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = run_extract("transcript_43.txt", 33.7)

    def test_hook(self):
        self.assertEqual(fv(self.doc, "hook_type"), "优惠稀缺前置")
        self.assertEqual(fv(self.doc, "hook_strength"), 3)

    def test_structure(self):
        self.assertEqual(fv(self.doc, "stage_completeness"), 4)
        self.assertEqual(len(self.doc["stage_timeline"]), 4)
        self.assertGreater(fv(self.doc, "intro_share") or 0, 0.1)

    def test_mechanism_and_cta(self):
        self.assertEqual(fv(self.doc, "has_gift_bundle"), 1)
        self.assertEqual(fv(self.doc, "has_price_anchor"), 1)
        self.assertEqual(fv(self.doc, "cta_strength"), 1)
        self.assertEqual(fv(self.doc, "cta_live_instruction"), 0)

    def test_first_product_time(self):
        self.assertAlmostEqual(fv(self.doc, "first_product_time_s") or -1, 6.29, places=2)

    def test_schema_contract(self):
        self.assertIn("features", self.doc)
        self.assertIn("quality", self.doc)
        self.assertEqual(self.doc["mode"]["text"], "full")
        self.assertGreaterEqual(self.doc["quality"]["coverage"], 0.9)


class TestGolden47(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = run_extract("transcript_47.txt", 54.2)

    def test_proof_and_mechanism(self):
        self.assertEqual(fv(self.doc, "has_comparison"), 1)
        self.assertEqual(fv(self.doc, "has_gift_bundle"), 1)
        self.assertEqual(fv(self.doc, "has_urgency"), 1)
        self.assertIn(fv(self.doc, "proof_strength"), (2, 3))
        self.assertIn(fv(self.doc, "mechanism_strength"), (2, 3))


class TestGolden53(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = run_extract("transcript_53.txt", 107.2)

    def test_self_use_and_audience(self):
        self.assertEqual(fv(self.doc, "self_use_evidence"), 1)
        self.assertEqual(fv(self.doc, "audience_callout"), 1)
        self.assertEqual(fv(self.doc, "cta_live_instruction"), 1)

    def test_timeline_full(self):
        self.assertEqual(self.doc["mode"]["text"], "full")
        self.assertGreaterEqual(fv(self.doc, "stage_completeness") or 0, 3)
        self.assertEqual(fv(self.doc, "transcript_quality"), 2)


class TestParsers(unittest.TestCase):
    def test_no_timestamp_estimated(self):
        text = "今天给大家推荐一款粉底液。它很服帖。持妆八小时。"
        segments = T.parse_timeline(text, 30.0)
        self.assertEqual(len(segments), 3)
        self.assertTrue(all(s["estimated"] for s in segments))
        self.assertAlmostEqual(segments[-1]["end"], 30.0, places=1)

    def test_line_timestamps(self):
        text = "00:01\n第一句\n00:08\n第二句\n"
        segments = T.parse_timeline(text, 20.0)
        self.assertEqual(segments[0]["start"], 1.0)
        self.assertEqual(segments[0]["end"], 8.0)

    def test_empty_text_raises(self):
        with self.assertRaises(C.SkillError):
            T.parse_timeline("   ", 30.0)


if __name__ == "__main__":
    unittest.main()
