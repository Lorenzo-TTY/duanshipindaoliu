"""端到端流水线测试（真实样例 + 反例拒答）。"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from . import _util  # noqa: F401
import _common as C

PY = sys.executable
PIPELINE = _util.SKILL_ROOT / "scripts" / "pipeline.py"


def run_pipeline(input_path: Path, outdir: Path, extra=None):
    args = [PY, str(PIPELINE), "--input", str(input_path), "--outdir", str(outdir), "--quiet"]
    if extra:
        args += extra
    proc = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
    summary = None
    if proc.stdout:
        pos = proc.stdout.rfind('{\n  "ok"')
        if pos >= 0:
            try:
                summary = json.loads(proc.stdout[pos:])
            except json.JSONDecodeError:
                summary = None
    return proc.returncode, summary, proc.stdout, proc.stderr


class TestPipeline(unittest.TestCase):
    def test_example_43_end_to_end(self):
        inp = _util.SKILL_ROOT / "assets" / "examples" / "example_input_43.json"
        with tempfile.TemporaryDirectory() as td:
            outdir = Path(td) / "run43"
            code, summary, stdout, stderr = run_pipeline(inp, outdir)
            self.assertEqual(code, 0, stderr[-1500:])
            self.assertIsNotNone(summary)
            self.assertEqual(summary["status"], "completed")
            self.assertAlmostEqual(summary["score"], 87.05, delta=0.2)
            self.assertEqual(summary["grade"], "S")
            for name in ("report.md", "report.html", "01_validation.json", "05_score_result.json",
                         "06_advice.json", "report_manifest.json", "pipeline_log.json"):
                self.assertTrue((outdir / name).exists(), name)
            manifest = json.loads((outdir / "report_manifest.json").read_text(encoding="utf-8"))
            C.validate_schema(manifest, "report_manifest.schema.json", context="manifest")
            score = json.loads((outdir / "05_score_result.json").read_text(encoding="utf-8"))
            C.validate_schema(score, "score_result.schema.json", context="score_result")
            self.assertEqual(score["overall"]["grade"], "S")
            self.assertEqual(score["overall"]["coverage"], 1.0)
            self.assertIn("CALIBRATION_PROVISIONAL", [f["code"] for f in score["flags"]])
            html = (outdir / "report.html").read_text(encoding="utf-8")
            self.assertIn("钩子力", html)
            self.assertIn("provisional", html)
            md = (outdir / "report.md").read_text(encoding="utf-8")
            self.assertIn("分阶段优化建议", md)

    def test_wrong_category_refused(self):
        inp = _util.SKILL_ROOT / "evals" / "files" / "case_wrong_category.json"
        with tempfile.TemporaryDirectory() as td:
            outdir = Path(td) / "run_bad"
            code, summary, stdout, stderr = run_pipeline(inp, outdir)
            self.assertEqual(code, 2)
            validation = json.loads((outdir / "01_validation.json").read_text(encoding="utf-8"))
            self.assertEqual(validation["decision"], "refuse")
            self.assertIn("CATEGORY_NOT_SUPPORTED", validation["errors"])

    def test_text_only_degrades(self):
        inp = _util.SKILL_ROOT / "evals" / "files" / "case_text_only_43.json"
        with tempfile.TemporaryDirectory() as td:
            outdir = Path(td) / "run_text"
            code, summary, stdout, stderr = run_pipeline(inp, outdir)
            self.assertEqual(code, 3, stderr[-1200:])
            self.assertEqual(summary["status"], "degraded")
            self.assertEqual(summary["mode"]["visual"], "none")
            self.assertTrue(0 < summary["score"] <= 100)
            self.assertTrue((outdir / "report.html").exists())
            report = (outdir / "report.md").read_text(encoding="utf-8")
            self.assertIn("降级", report)


if __name__ == "__main__":
    unittest.main()
