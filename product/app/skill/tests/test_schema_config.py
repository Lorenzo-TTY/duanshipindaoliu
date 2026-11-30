"""契约/配置/schema 校验测试。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from . import _util  # noqa: F401
SKILL_ROOT = _util.SKILL_ROOT
SCRIPTS = _util.SCRIPTS

import _common as C
import _schema
import _yaml


class TestYamlParser(unittest.TestCase):
    def test_nested_map_list_and_scalars(self):
        doc = _yaml.load(
            "a: 1\n"
            "b:\n  - x: 1\n    y: true\n  - plain\n"
            "c: [1, 2.5, 'q', null]\n"
            "d: {k: 0.5, z: str}\n"
            "e: 'it''s ok'\n"
        )
        self.assertEqual(doc["a"], 1)
        self.assertEqual(doc["b"][0]["y"], True)
        self.assertEqual(doc["b"][1], "plain")
        self.assertEqual(doc["c"], [1, 2.5, "q", None])
        self.assertEqual(doc["d"]["k"], 0.5)
        self.assertIn("it", doc["e"])

    def test_comments_and_block_scalar(self):
        doc = _yaml.load(
            "# top\n"
            "a: 1  # inline\n"
            "text: |\n"
            "  line one\n"
            "  line two\n"
            "b: 2\n"
        )
        self.assertEqual(doc["a"], 1)
        self.assertEqual(doc["b"], 2)
        self.assertIn("line one", doc["text"])

    def test_tabs_rejected(self):
        with self.assertRaises(_yaml.YamlError):
            _yaml.load("a:\n\tb: 1\n")


class TestSchemaValidator(unittest.TestCase):
    def test_accepts_valid_input(self):
        payload = C.load_json(SKILL_ROOT / "assets" / "examples" / "example_input_43.json")
        ok, errors = _schema.validate(payload, _schema.load_schema(str(C.SCHEMAS_DIR / "input_video.schema.json")))
        self.assertTrue(ok, errors)

    def test_rejects_missing_required(self):
        ok, errors = _schema.validate({"schema_version": "1.0.0"},
                                      _schema.load_schema(str(C.SCHEMAS_DIR / "input_video.schema.json")))
        self.assertFalse(ok)
        self.assertTrue(errors)
        self.assertTrue(any(("video_id" in e["message"]) or ("anyOf" in e["message"]) for e in errors))

    def test_rejects_wrong_type(self):
        bad = {"schema_version": "1.0.0", "video_id": 1, "category": {"category_id": "beauty_base"},
               "transcript": {"segments": [{"text": "x"}]}}
        ok, errors = _schema.validate(bad, _schema.load_schema(str(C.SCHEMAS_DIR / "input_video.schema.json")))
        self.assertFalse(ok)


class TestCategoryPacks(unittest.TestCase):
    def test_beauty_pack_loads_and_validates(self):
        pack, meta = C.load_category_pack("beauty_base")
        self.assertEqual(pack["category_id"], "beauty_base")
        self.assertEqual(meta["version"], "1.0.0")
        weights = pack["feature_mapping"]["dimension_weights"]
        self.assertAlmostEqual(sum(weights.values()), 1.0, places=6)

    def test_template_pack_schema(self):
        pack, meta = C.load_category_pack(pack_path=str(SKILL_ROOT / "config" / "categories" / "_template.yaml"))
        self.assertEqual(pack["status"], "draft")

    def test_match_category(self):
        pack, _ = C.load_category_pack("beauty_base")
        self.assertTrue(C.match_category(pack, "粉底液"))
        self.assertTrue(C.match_category(pack, "底妆-气垫"))
        self.assertFalse(C.match_category(pack, "唇釉"))
        self.assertFalse(C.match_category(pack, ""))

    def test_invalid_pack_rejected(self):
        pack, _ = C.load_category_pack("beauty_base")
        bad = json.loads(json.dumps(pack))
        bad["feature_mapping"]["dimension_weights"] = {"D1_hook": 0.5}
        with self.assertRaises(C.SkillError) as ctx:
            C._validate_pack_semantics(bad, Path("bad.yaml"))
        self.assertIn("dimension_weights", str(ctx.exception))


class TestConfigsAndRegistry(unittest.TestCase):
    def test_scorecard_engine_and_weights(self):
        sc = C.load_scorecard()
        self.assertEqual(sc["scorecard_engine"], "model_spec_v1")
        self.assertTrue(str(sc["model_version"]).startswith("1.0"))
        total_dims = [d for d in sc["dimensions"] if d["in_total_score"]]
        self.assertEqual([d["id"] for d in total_dims], ["hook", "visual"])
        self.assertAlmostEqual(sum(d["weight"] for d in total_dims), 1.0, places=6)
        self.assertAlmostEqual(sc["thresholds"]["t_SA"], 80.3, places=4)

    def test_all_scorecard_features_registered(self):
        sc = C.load_scorecard()
        reg = C.load_feature_registry()
        ids = set(reg["_by_id"])
        model_ids = set()
        for dim in sc["dimensions"]:
            for feat in dim["features"]:
                model_ids.add(feat["model_feature_id"])
                src = feat.get("source_feature")
                if src:
                    self.assertIn(src, ids, f"source_feature {src} 未注册（dim {dim['id']}）")
                fb = feat.get("fallback")
                if fb:
                    self.assertTrue(fb in ids or feat.get("fallback_source_feature") in ids,
                                    f"fallback {fb} 无法解析到已注册特征")

    def test_registry_dimensions(self):
        reg = C.load_feature_registry()
        dims = {d["id"] for d in reg["dimensions"]}
        self.assertTrue({"hook", "pain", "proof", "mech", "cta", "struct", "visual", "coupling", "context"} <= dims)
        for feat in reg["features"]:
            self.assertIn(feat["dimension"], dims)

    def test_advice_rules_templates(self):
        conf = C.load_advice_rules()
        self.assertGreaterEqual(len(conf["rules"]), 30)
        for rule in conf["rules"]:
            for key in ("id", "stage", "category", "priority", "when", "issue", "suggestion", "rewrite_template"):
                self.assertIn(key, rule)


if __name__ == "__main__":
    unittest.main()
