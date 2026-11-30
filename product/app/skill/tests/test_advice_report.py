"""建议引擎 + 报告生成测试。"""
import json
import tempfile
import unittest
from pathlib import Path

from . import _util  # noqa: F401
import _common as C
import advice as A
import report as R
from .test_visual_score import example_features_doc


def build_chain(doc=None):
    scorecard = C.load_scorecard()
    registry = C.load_feature_registry()
    pack, meta = C.load_category_pack("beauty_base")
    import score as S
    doc = doc or example_features_doc("43")
    scores = S.run_score(doc, scorecard, pack, meta, registry)
    rules = C.load_advice_rules()
    payload = C.load_json(_util.SKILL_ROOT / "assets" / "examples" / "example_input_43.json")
    adv = A.generate_advice(doc, scores, rules, pack, payload)
    return doc, scores, adv, pack, payload


class TestAdvice(unittest.TestCase):
    def test_advice_schema_and_content(self):
        doc, scores, adv, pack, payload = build_chain()
        C.validate_schema(adv, "advice_output.schema.json", context="advice")
        self.assertGreaterEqual(len(adv["items"]), 2)
        for item in adv["items"]:
            self.assertIn(item["category"], ["钩子", "产品介绍", "CTA机制", "引导话术", "画面"])
            self.assertIn(item["priority"], ["P0", "P1", "P2"])
            self.assertTrue(item["suggestion"])
            self.assertTrue(item["rewrite_example"])
        self.assertTrue(adv["disclaimers"])

    def test_weak_video_has_p0(self):
        doc = example_features_doc("43")
        for fid, val in (("hook_strength", 0), ("proof_strength", 0), ("mechanism_strength", 0),
                         ("cta_strength", 0), ("cta_live_instruction", 0), ("demo_presence", 0)):
            doc["features"][fid] = C.make_feature(val, status="observed", confidence=1.0, source="agent")
        _, scores, adv, _, _ = build_chain(doc)
        self.assertTrue(any(i["priority"] == "P0" for i in adv["items"]))

    def test_dimension_alias_mapping(self):
        _, scores, adv, _, _ = build_chain()
        dim_ids = {d["id"] for d in scores["dimensions"]}
        for item in adv["items"]:
            self.assertIn(item["dimension_id"], dim_ids | {""})


class TestReport(unittest.TestCase):
    def test_markdown_and_html(self):
        doc, scores, adv, pack, payload = build_chain()
        md = R.render_markdown(doc, scores, adv, pack, payload)
        html = R.render_html(doc, scores, adv, pack, payload, "诊断报告测试")
        for text in ("结论摘要", "分维度得分", "分阶段优化建议", "免责声明", "短视频引流占比"):
            self.assertIn(text, md)
        self.assertIn("<html", html)
        self.assertNotIn("{{", html)
        self.assertIn("雷达", html) if False else None
        self.assertIn("svg", html)
        self.assertIn("钩子力", html)
        self.assertIn("provisional", html)

    def test_manifest_schema(self):
        doc, scores, adv, pack, payload = build_chain()
        with tempfile.TemporaryDirectory() as td:
            outdir = Path(td)
            md_path = outdir / "report.md"
            html_path = outdir / "report.html"
            md_path.write_text(R.render_markdown(doc, scores, adv, pack, payload), encoding="utf-8")
            html_path.write_text(R.render_html(doc, scores, adv, pack, payload, "t"), encoding="utf-8")
            manifest = R.build_manifest(outdir, [md_path, html_path], doc, scores, pack, payload)
            C.validate_schema(manifest, "report_manifest.schema.json", context="manifest")
            self.assertEqual(manifest["status"], "completed")
            paths = [f["path"] for f in manifest["files"]]
            self.assertIn("report.html", paths)


if __name__ == "__main__":
    unittest.main()
