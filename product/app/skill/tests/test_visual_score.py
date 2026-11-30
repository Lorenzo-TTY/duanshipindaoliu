"""画面自动指标 + 评分引擎测试。"""
import json
import tempfile
import unittest
from pathlib import Path

from . import _util  # noqa: F401
import _common as C
import score as S
import extract_visual_features as VI


def example_features_doc(fid: str = "43") -> dict:
    """从 example_input 构造 observed-only 特征向量（agent 编码特征 + 自动代理缺省）。"""
    payload = C.load_json(_util.SKILL_ROOT / "assets" / "examples" / f"example_input_{fid}.json")
    features = {}
    for k, v in (payload.get("transcript", {}).get("coded_features") or {}).items():
        features[k] = C.make_feature(v, status="observed", confidence=1.0, source="agent")
    for k, v in (payload.get("keyframes", {}).get("features") or {}).items():
        features[k] = C.make_feature(v, status="observed", confidence=1.0, source="agent")
    return {"schema_version": "1.0.0", "video_id": fid, "category_id": "beauty_base",
            "mode": {"text": "full", "visual": "semantic_only"},
            "features": features, "stage_timeline": [],
            "quality": {"coverage": 1.0, "missing": [], "warnings": []}}


class TestVisualAuto(unittest.TestCase):
    def test_synthetic_frames(self):
        try:
            from PIL import Image
        except Exception:
            self.skipTest("Pillow 缺失")
        norms = C.load_visual_norms()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for i in range(6):
                img = Image.new("RGB", (160, 284), (40 + i * 20, 60, 90))
                img.save(root / f"f{i:03d}.jpg")
            result = VI.compute_from_frames(str(root), norms, interval_s=1.0)
            m = result["metrics"]
            self.assertEqual(m["n_frames"], 6)
            for key in ("brightness", "colorfulness", "sharpness", "cut_rate", "closeup_ratio",
                        "av_visual_dynamics_0_3", "av_demo_proxy", "av_pace_proxy"):
                self.assertIn(key, m)
                self.assertGreaterEqual(m[key], 0.0)
            self.assertLessEqual(m["brightness"], 1.0)
            self.assertLessEqual(m["sharpness"], 1.0)

    def test_template_has_all_semantic_ids(self):
        reg = C.load_feature_registry()
        tpl = VI.build_template(reg, "demo", "beauty_base")
        for fid in VI.VISUAL_SEMANTIC_IDS:
            self.assertIn(fid, tpl["keyframes"]["features"])


class TestScoreEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scorecard = C.load_scorecard()
        cls.registry = C.load_feature_registry()
        cls.pack, cls.meta = C.load_category_pack("beauty_base")

    def test_example_43_matches_modeler(self):
        doc = example_features_doc("43")
        result = S.run_score(doc, self.scorecard, self.pack, self.meta, self.registry)
        # modeler per_video_scores.csv: fid43 = 87.05 (S)
        self.assertAlmostEqual(result["overall"]["score"], 87.05, delta=0.2)
        self.assertEqual(result["overall"]["grade"], "S")
        self.assertEqual(result["overall"]["coverage"], 1.0)
        self.assertEqual(result["calibration_status"], "provisional")
        self.assertEqual(len(result["dimensions"]), 8)
        total = [d["id"] for d in result["dimensions"] if d["in_total_score"]]
        self.assertEqual(total, ["hook", "visual"])

    def test_hook_monotonic(self):
        doc = example_features_doc("43")
        base = S.run_score(doc, self.scorecard, self.pack, self.meta, self.registry)["overall"]["score"]
        weaker = json.loads(json.dumps(doc))
        weaker["features"]["hook_strength"] = C.make_feature(1, status="observed", confidence=1.0, source="agent")
        weaker_score = S.run_score(weaker, self.scorecard, self.pack, self.meta, self.registry)["overall"]["score"]
        self.assertLess(weaker_score, base)

    def test_visual_missing_degrades_coverage(self):
        doc = example_features_doc("43")
        for key in ("product_visibility", "face_frame_ratio", "visual_quality_score"):
            doc["features"].pop(key, None)
        doc["mode"]["visual"] = "none"
        result = S.run_score(doc, self.scorecard, self.pack, self.meta, self.registry)
        self.assertLess(result["overall"]["coverage"], 1.0)
        self.assertEqual(result["confidence"]["label"], "low")
        self.assertIn("degraded_text_only", [f["code"] for f in result["flags"]])

    def test_tier_thresholds(self):
        th = self.scorecard["thresholds"]
        self.assertEqual(S.tier_of(85, th), "S")
        self.assertEqual(S.tier_of(75, th), "A")
        self.assertEqual(S.tier_of(70, th), "B")
        self.assertEqual(S.tier_of(65, th), "C")
        self.assertEqual(S.tier_of(60, th), "D")


if __name__ == "__main__":
    unittest.main()
