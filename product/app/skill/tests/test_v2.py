"""v2.0-rc 测试：taxonomy v2（54 replay）、多因子 DEI（model_spec_v2）、视频拆解/视频入口、v1 兼容。"""
import copy
import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from . import _util  # noqa: F401
import _common as C
import classify_video as CL
import score as S
import score_v2_engine as E2
import decompose_video as DV

SKILL = _util.SKILL_ROOT
EXAMPLES = SKILL / "assets" / "examples"
GOLDEN = json.loads((SKILL / "evals" / "classify_golden.json").read_text(encoding="utf-8"))
GOLD = {r["fid"]: r for r in GOLDEN["replay"]}


def feature_doc_from_example(fid: str) -> dict:
    payload = C.load_json(EXAMPLES / f"example_input_{fid}.json")
    features = {}
    for k, v in (payload.get("transcript", {}).get("coded_features") or {}).items():
        features[k] = C.make_feature(v, status="observed", confidence=1.0, source="agent")
    for k, v in (payload.get("keyframes", {}).get("features") or {}).items():
        features[k] = C.make_feature(v, status="observed", confidence=1.0, source="agent")
    return {"schema_version": "1.0.0", "video_id": fid, "category_id": "beauty_base",
            "mode": {"text": "full", "visual": "semantic_only"},
            "features": features, "stage_timeline": [],
            "quality": {"coverage": 1.0, "missing": [], "warnings": []}}


def _ffmpeg_available() -> bool:
    try:
        DV.find_ffmpeg(None, DV.load_decompose_conf())
        return True
    except Exception:
        return False


class TestTaxonomyV2Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.arch, cls.cw = CL.load_configs()

    def _classify_row(self, row):
        feats = {}
        for k, v in row.items():
            if k == "fid" or v in ("", "None", "nan"):
                continue
            try:
                f = float(v)
                val = int(f) if f == int(f) else f
            except ValueError:
                val = v
            feats[k] = C.make_feature(val, status="observed", confidence=1.0, source="agent")
        doc = {"schema_version": "1.0.0", "video_id": row["fid"], "category_id": "beauty_base",
               "mode": {"text": "full", "visual": "semantic_only"}, "features": feats,
               "stage_timeline": [], "quality": {"coverage": 1.0, "missing": [], "warnings": []}}
        return CL.classify(doc, self.arch, self.cw)

    def test_54_replay_primary_and_family(self):
        rows = list(csv.DictReader(open(SKILL / "evals" / "files" / "classify_features_54.csv", encoding="utf-8")))
        primary_bad, family_bad = [], []
        for row in rows:
            out = self._classify_row(row)
            exp = GOLD[row["fid"]]
            if out["archetype"]["primary"] != exp["expected_primary"]:
                primary_bad.append((row["fid"], exp["expected_primary"], out["archetype"]["primary"]))
            if out["intent"]["family"] != exp["expected_family"]:
                family_bad.append((row["fid"], exp["expected_family"], out["intent"]["family"]))
        self.assertEqual(primary_bad, [], f"primary mismatches: {primary_bad[:6]}")
        self.assertGreaterEqual(len(family_bad), 0)
        self.assertLessEqual(len(family_bad), 1, f"family mismatches: {family_bad[:6]}")

    def test_19_21_intent_unknown(self):
        rows = {r["fid"]: r for r in csv.DictReader(open(SKILL / "evals" / "files" / "classify_features_54.csv", encoding="utf-8"))}
        for fid in ("19", "21"):
            out = self._classify_row(rows[fid])
            self.assertEqual(out["archetype"]["primary"], "K6")
            self.assertEqual(out["intent"]["primary"], "UNKNOWN")

    def test_dual_label_mixed(self):
        out = self._classify_row({r["fid"]: r for r in csv.DictReader(open(SKILL / "evals" / "files" / "classify_features_54.csv", encoding="utf-8"))}["43"])
        self.assertEqual(out["archetype"]["primary"], "K1")
        self.assertEqual(out["archetype"]["mixed"], 1)
        self.assertEqual(out["archetype"]["secondary"], "K2")
        self.assertIn("label_weights", out["archetype"])

    def test_schema_and_quality(self):
        out = self._classify_row({r["fid"]: r for r in csv.DictReader(open(SKILL / "evals" / "files" / "classify_features_54.csv", encoding="utf-8"))}["1"])
        C.validate_schema(out, "classify_result.schema.json", context="classify_v2")
        self.assertIn("config_hash", out["quality"])
        self.assertEqual(out["quality"]["classification_version"], "2.0")


class TestScoreV2Spec(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = feature_doc_from_example("43")
        cls.payload = C.load_json(EXAMPLES / "example_input_43.json")
        cls.arch, cls.cw = CL.load_configs()
        cls.cls = CL.classify(cls.doc, cls.arch, cls.cw)
        cls.scorecard = C.load_json(C.CONFIG_DIR / "scorecard_v2.json")
        cls.weights = E2.load_weight_files()

    def test_dei_structure_and_weights(self):
        out = E2.run_score_v2(self.doc, self.cls, self.payload, self.scorecard, self.weights)
        C.validate_schema(out, "score_result_v2.schema.json", context="score_v2")
        self.assertEqual(len(out["dimensions"]), 4)
        self.assertEqual(len(out["indicators"]), 9)
        self.assertAlmostEqual(sum(out["dei"]["weights"].values()), 1.0, places=3)
        self.assertIn("reference_distribution", self.scorecard["dei"])
        self.assertIn("CALIBRATION_FROZEN", [f["code"] for f in out["flags"]])

    def test_sensitivity(self):
        out = E2.run_score_v2(self.doc, self.cls, self.payload, self.scorecard, self.weights)
        sens = out["dei"]["sensitivity"]
        if sens["min"] is not None:
            self.assertLessEqual(sens["min"], sens["max"])

    def test_k6_insufficient(self):
        doc = copy.deepcopy(self.doc)
        for k, v in {"has_transcript": 0, "word_count": 0, "hook_type": "无文案", "demo_type": "无演示",
                     "cta_strength": 0, "cta_live_instruction": 0, "cta_urgency": 0,
                     "cta_time_info": 0, "cta_exclusive": 0}.items():
            doc["features"][k] = C.make_feature(v, status="observed", confidence=1.0, source="agent")
        cls = CL.classify(doc, self.arch, self.cw)
        self.assertEqual(cls["archetype"]["primary"], "K6")
        out = E2.run_score_v2(doc, cls, {"category": {"category_id": "beauty_base"}}, self.scorecard, self.weights)
        self.assertIn("DEI_INSUFFICIENT_CLASS", [f["code"] for f in out["flags"]])

    def test_v1_engine_compat(self):
        registry = C.load_feature_registry()
        scorecard = S.load_scorecard()
        pack, meta = C.load_category_pack("beauty_base")
        out = S.run_score(self.doc, scorecard, pack, meta, registry)
        self.assertAlmostEqual(out["overall"]["score"], 87.05, delta=0.3)
        self.assertEqual(out["overall"]["grade"], "S")


@unittest.skipUnless(_ffmpeg_available(), "ffmpeg 不可用")
class TestDecomposeAndVideoEntry(unittest.TestCase):
    def test_decompose_and_pipeline_video(self):
        ff = DV.find_ffmpeg(None, DV.load_decompose_conf())
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            video = root / "demo.mp4"
            subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                            "-i", "testsrc=duration=4:size=160x284:rate=10", "-pix_fmt", "yuv420p", str(video)],
                           check=True, timeout=120)
            transcript = root / "t.txt"
            transcript.write_text("00:00\n黄黑皮姐妹底妆总卡粉斑驳，这条一定要看完\n00:02\n接下来我用半边脸实测持妆效果给你看\n",
                                  encoding="utf-8")
            decomp = DV.decompose(video, root / "decomp", transcript, "demo", ff, fps=1.0)
            C.validate_schema(decomp, "decomposition.schema.json", context="decomposition")
            outdir = root / "out"
            proc = subprocess.run([sys.executable, str(SKILL / "scripts" / "pipeline.py"),
                                   "--video", str(video), "--transcript", str(transcript),
                                   "--outdir", str(outdir), "--quiet"],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
            self.assertEqual(proc.returncode, 0, proc.stderr[-1200:])
            self.assertTrue((outdir / "decomposition" / "decomposition.json").exists())
            self.assertTrue((outdir / "report.html").exists())


if __name__ == "__main__":
    unittest.main()
