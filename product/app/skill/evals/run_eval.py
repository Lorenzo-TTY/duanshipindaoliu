#!/usr/bin/env python
"""run_eval.py — daoliu-quant 评测 harness（确定性断言 + 触发率骨架）。

两种模式：
  --mode pipeline（默认）：逐个 case 真实运行 pipeline / 脚本 / 合成帧，按 evals.json 断言评分；
                          without_skill 基线：确定性脚本没有等价产物，记 0 通过（Δ 仅供方向参考）。
  --mode trigger：读取 evals/trigger_queries.json（20 条，10 正/10 负），
                   若 evals/trigger_results.json 已有 agent 实跑结果 → 计算召回/误触发；
                   否则生成模板并标记 pending（--strict 时视为失败）。

用法：
  python evals/run_eval.py --mode pipeline                 # 全部 case
  python evals/run_eval.py --mode pipeline --cases E01,E07 # 指定 case
  python evals/run_eval.py --mode trigger --init           # 生成 trigger 结果模板
  python evals/run_eval.py --mode trigger                  # 计算触发率（需先回填结果）

退出码：0 达标；1 未达标（--strict）或 pending（--strict）；2 内部错误。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

EVAL_DIR = Path(__file__).resolve().parent
SKILL_ROOT = EVAL_DIR.parent
SCRIPTS = SKILL_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import _common as C  # noqa: E402
from _schema import load_schema, validate  # noqa: E402

PYTHON = sys.executable
SCHEMA_BY_FILE = {
    "05_score_result.json": "score_result.schema.json",
    "06_advice.json": "advice_output.schema.json",
    "report_manifest.json": "report_manifest.schema.json",
    "04_feature_vector.json": "feature_vector.schema.json",
}


# ---------------------------------------------------------------------------
# 工具
# ---------------------------------------------------------------------------
def run_cmd(args: List[str], cwd: Path, timeout: int = 180) -> Tuple[int, str, str, int]:
    t0 = time.time()
    proc = subprocess.run(args, cwd=str(cwd), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)
    return proc.returncode, proc.stdout or "", proc.stderr or "", int((time.time() - t0) * 1000)


def read_json(path: Path) -> Optional[dict]:
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return None


def feature_value(doc: Optional[dict], fid: str) -> Any:
    if not doc:
        return None
    item = (doc.get("features") or {}).get(fid)
    if not isinstance(item, dict):
        return None
    return item.get("value")


def get_by_path(doc: Optional[dict], path: str) -> Any:
    cur: Any = doc
    for part in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
    return cur


def make_synthetic_frames(dirpath: Path, n: int = 8) -> None:
    """生成确定性的合成帧（渐变 + 交替亮暗），用于验证自动指标链路。"""
    try:
        from PIL import Image
    except Exception as exc:  # pragma: no cover
        raise SystemExit(f"合成帧需要 Pillow：{exc}")
    dirpath.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        img = Image.new("RGB", (320, 568), (0, 0, 0))
        px = img.load()
        for y in range(img.height):
            for x in range(img.width):
                base = int(radius(x, y) * 255)
                if i % 4 == 3:
                    base = 255 - base
                px[x, y] = (min(255, base + i * 3), min(255, int(base * 0.8) + i * 2), min(255, int(base * 0.6)))
        img.save(dirpath / f"f{i:04d}.jpg", quality=85)


def radius(x: int, y: int) -> float:
    return ((x - 160) ** 2 + (y - 284) ** 2) ** 0.5 / 400.0


# ---------------------------------------------------------------------------
# 断言执行
# ---------------------------------------------------------------------------
class CaseRunner:
    def __init__(self, case: Dict[str, Any], results_dir: Path, arm: str = "skill"):
        self.case = case
        self.arm = arm
        self.case_dir = results_dir / case["id"]
        self.case_dir.mkdir(parents=True, exist_ok=True)
        self.outdir = self.case_dir / "out"
        self.outdir.mkdir(parents=True, exist_ok=True)
        self.results: List[Dict[str, Any]] = []
        self.stdout = ""
        self.stderr = ""
        self.exit_code: Optional[int] = None
        self.extra: Dict[str, Any] = {}

    def _resolve(self, rel: str) -> Path:
        p = Path(rel)
        return p if p.is_absolute() else SKILL_ROOT / p

    def execute(self) -> None:
        ctype = self.case.get("type", "pipeline")
        files = self.case.get("files") or {}
        if ctype == "pipeline":
            args = [PYTHON, str(SCRIPTS / "pipeline.py")]
            if "input" in files:
                args += ["--input", str(self._resolve(files["input"]))]
            args += ["--outdir", str(self.outdir)]
            if "model_spec" in files:
                args += ["--model-spec", str(self._resolve(files["model_spec"]))]
            self.exit_code, self.stdout, self.stderr, self.ms = run_cmd(args, SKILL_ROOT)
        elif ctype == "pipeline_v2":
            args = [PYTHON, str(SCRIPTS / "pipeline.py"), "--engine", "v2"]
            if "input" in files:
                args += ["--input", str(self._resolve(files["input"]))]
            args += ["--outdir", str(self.outdir)]
            self.exit_code, self.stdout, self.stderr, self.ms = run_cmd(args, SKILL_ROOT)
        elif ctype == "script":
            script = self.case.get("script", "")
            raw_args = [str(a).replace("{out}", str(self.outdir)) for a in self.case.get("args", [])]
            # 相对 fixtures 路径替换为 skill 根相对（脚本在 skill 根运行）
            args = [PYTHON, str(SCRIPTS / script)] + raw_args
            self.exit_code, self.stdout, self.stderr, self.ms = run_cmd(args, SKILL_ROOT)
        elif ctype == "frames_synthetic":
            frames = self.case_dir / "frames"
            make_synthetic_frames(frames)
            raw_args = [str(a).replace("{out}", str(self.outdir)).replace("{frames}", str(frames))
                        for a in self.case.get("args", [])]
            args = [PYTHON, str(SCRIPTS / "extract_visual_features.py"), "--frames-dir", str(frames)] + raw_args
            self.exit_code, self.stdout, self.stderr, self.ms = run_cmd(args, SKILL_ROOT)
        else:
            raise RuntimeError(f"未知 case type: {ctype}")
        (self.case_dir / "stdout.log").write_text(self.stdout, encoding="utf-8")
        (self.case_dir / "stderr.log").write_text(self.stderr, encoding="utf-8")

    def check(self, name: str, ok: bool, detail: Any = "") -> None:
        self.results.append({"assertion": name, "pass": bool(ok), "detail": detail})

    def evaluate(self) -> None:
        exp = self.case.get("expect", {})
        ctype = self.case.get("type", "pipeline")
        outdir = self.outdir
        validation = read_json(outdir / "01_validation.json")
        feature_doc = read_json(outdir / "04_feature_vector.json")
        score = read_json(outdir / "05_score_result.json")
        advice = read_json(outdir / "06_advice.json") or read_json(outdir / "09_advice_v2.json")
        classify_doc = read_json(outdir / "07_classify.json")
        score_v2 = read_json(outdir / "08_score_v2.json")
        manifest = read_json(outdir / "report_manifest.json")
        report_md = (outdir / "report.md").read_text(encoding="utf-8") if (outdir / "report.md").exists() else ""
        text_json = read_json(outdir / "text.json") or read_json(outdir / "text47.json")
        visual_json = read_json(outdir / "visual.json")

        if "exit_code" in exp:
            self.check("exit_code", self.exit_code == exp["exit_code"],
                       f"expected {exp['exit_code']}, got {self.exit_code}")
        if "decision" in exp:
            got = (validation or {}).get("decision")
            self.check("decision", got == exp["decision"], f"expected {exp['decision']}, got {got}")
        if "validation_error_contains" in exp:
            errs = (validation or {}).get("errors") or []
            for code in exp["validation_error_contains"]:
                self.check(f"validation_error:{code}", code in errs, f"errors={errs}")
        if "error_code_in" in exp:
            stderr_code = ""
            try:
                start = self.stderr.find("{")
                if start >= 0:
                    err = json.loads(self.stderr[start:self.stderr.rfind("}") + 1])
                    stderr_code = ((err.get("error") or {}).get("code"))
            except Exception:
                stderr_code = ""
            self.check("error_code", stderr_code in exp["error_code_in"],
                       f"expected one of {exp['error_code_in']}, got {stderr_code}")
        if "status" in exp:
            got = (manifest or {}).get("status")
            if got is None:
                got = self._summary_field("status")
            self.check("status", got == exp["status"], f"expected {exp['status']}, got {got}")
        if "mode_text" in exp:
            got = ((feature_doc or {}).get("mode") or {}).get("text")
            self.check("mode_text", got == exp["mode_text"], f"expected {exp['mode_text']}, got {got}")
        if "mode_visual" in exp:
            got = ((feature_doc or {}).get("mode") or {}).get("visual")
            self.check("mode_visual", got == exp["mode_visual"], f"expected {exp['mode_visual']}, got {got}")
        if "grade_in" in exp:
            got = ((score or {}).get("overall") or {}).get("grade")
            self.check("grade_in", got in exp["grade_in"], f"expected {exp['grade_in']}, got {got}")
        if "grade_cap_in" in exp:
            got = ((score or {}).get("overall") or {}).get("grade_cap_applied")
            self.check("grade_cap", got in exp["grade_cap_in"], f"expected {exp['grade_cap_in']}, got {got}")
        if "score_range" in exp:
            lo, hi = exp["score_range"]
            got = ((score or {}).get("overall") or {}).get("score")
            self.check("score_range", got is not None and lo <= got <= hi, f"expected [{lo},{hi}], got {got}")
        if "score_field_equals" in exp:
            for path, expected in exp["score_field_equals"].items():
                got = get_by_path(score, path)
                self.check(f"score_field:{path}", got == expected, f"expected {expected}, got {got}")
        if "advice_min" in exp:
            n = len((advice or {}).get("items") or [])
            self.check("advice_min", n >= exp["advice_min"], f"expected >= {exp['advice_min']}, got {n}")
        if "flags_contains" in exp:
            flags_doc = score or score_v2 or {}
            codes = [f.get("code") for f in flags_doc.get("flags", [])]
            for code in exp["flags_contains"]:
                self.check(f"flag:{code}", code in codes, f"flags={codes}")
        if "files_exist" in exp:
            for name in exp["files_exist"]:
                self.check(f"file:{name}", (outdir / name).exists(), str(outdir))
        if "schemas" in exp:
            for name in exp["schemas"]:
                schema_name = SCHEMA_BY_FILE.get(name)
                doc = read_json(outdir / name)
                ok = False
                detail = "no schema mapping / file missing"
                if schema_name and doc is not None:
                    ok, errors = validate(doc, load_schema(str(C.SCHEMAS_DIR / schema_name)))
                    detail = errors[:2]
                self.check(f"schema:{name}", ok, detail)
        if "report_text_contains" in exp:
            for text in exp["report_text_contains"]:
                self.check(f"report:{text}", text in report_md, f"len={len(report_md)}")
        if "feature_equals" in exp:
            for fid, expected in exp["feature_equals"].items():
                got = feature_value(text_json, fid)
                if got is None:
                    got = feature_value(visual_json, fid)
                self.check(f"feature:{fid}", str(got) == str(expected) or got == expected,
                           f"expected {expected}, got {got}")
        if "feature_range" in exp:
            src = text_json if text_json else visual_json
            for fid, (lo, hi) in exp["feature_range"].items():
                try:
                    got = float(feature_value(src, fid))
                    ok = lo <= got <= hi
                except (TypeError, ValueError):
                    got = None
                    ok = False
                self.check(f"feature_range:{fid}", ok, f"expected [{lo},{hi}], got {got}")
        if "visual_mode_in" in exp:
            got = ((visual_json or {}).get("mode") or {}).get("visual")
            self.check("visual_mode", got in exp["visual_mode_in"], f"expected {exp['visual_mode_in']}, got {got}")
        if "warnings_contains" in exp:
            warns = " | ".join(((visual_json or {}).get("quality") or {}).get("warnings") or [])
            for text in exp["warnings_contains"]:
                self.check(f"warning:{text}", text in warns, warns[:200])
        if "class_equals" in exp:
            cls = (classify_doc or {}).get("class") or {}
            it = (classify_doc or {}).get("intent") or {}
            for key, expected in exp["class_equals"].items():
                got = cls.get("id") if key == "class" else it.get("id")
                self.check(f"class:{key}", got == expected, f"expected {expected}, got {got}")
        if "dei_range" in exp:
            lo, hi = exp["dei_range"]
            got = ((score_v2 or {}).get("dei") or {}).get("score")
            self.check("dei_range", got is not None and lo <= got <= hi, f"expected [{lo},{hi}], got {got}")
        if "dei_tier_in" in exp:
            got = ((score_v2 or {}).get("dei") or {}).get("tier")
            self.check("dei_tier", got in exp["dei_tier_in"], f"expected {exp['dei_tier_in']}, got {got}")
        if "mixed_equals" in exp:
            got = ((classify_doc or {}).get("class") or {}).get("mixed")
            self.check("mixed", (bool(got) if exp["mixed_equals"] else not bool(got)),
                       f"expected mixed={exp['mixed_equals']}, got {got}")
        if "fallback_equals" in exp:
            got = bool(((score_v2 or {}).get("dei") or {}).get("fallback_to_v1"))
            self.check("fallback_to_v1", got == exp["fallback_equals"], f"expected {exp['fallback_equals']}, got {got}")
        if "v1_score_range" in exp:
            v1 = read_json(outdir / "05_score_result.json")
            lo, hi = exp["v1_score_range"]
            got = ((v1 or {}).get("overall") or {}).get("score")
            self.check("v1_score_range", got is not None and lo <= got <= hi, f"expected [{lo},{hi}], got {got}")
        if "engine_equals" in exp:
            got = (score_v2 or {}).get("scorecard_engine") or (manifest or {}).get("engine")
            self.check("engine", got == exp["engine_equals"], f"expected {exp['engine_equals']}, got {got}")

    def _summary_field(self, key: str) -> Any:
        try:
            start = self.stdout.rfind("{\n  \"ok\"")
            if start >= 0:
                return json.loads(self.stdout[start:]).get(key)
        except Exception:
            return None
        return None

    def passed(self) -> bool:
        return bool(self.results) and all(r["pass"] for r in self.results)


# ---------------------------------------------------------------------------
# 评测模式
# ---------------------------------------------------------------------------
def eval_pipeline(cases_filter: Optional[List[str]], strict: bool, quiet: bool) -> int:
    conf = json.loads((EVAL_DIR / "evals.json").read_text(encoding="utf-8"))
    cases = conf.get("cases", [])
    if cases_filter:
        cases = [c for c in cases if c["id"] in cases_filter]
    results_dir = EVAL_DIR / "results" / time.strftime("run-%Y%m%dT%H%M%S")
    results_dir.mkdir(parents=True, exist_ok=True)
    case_results: List[Dict[str, Any]] = []
    for case in cases:
        runner = CaseRunner(case, results_dir)
        try:
            runner.execute()
            runner.evaluate()
        except Exception as exc:
            runner.check("execution", False, f"{type(exc).__name__}: {exc}")
        passed = runner.passed()
        case_results.append({
            "id": case["id"], "name": case.get("name"), "kind": case.get("kind"),
            "pass": passed, "assertions": runner.results, "exit_code": runner.exit_code,
            "duration_ms": getattr(runner, "ms", None),
            "case_dir": str(runner.case_dir.relative_to(EVAL_DIR)),
        })
        if not quiet:
            print(f"[{'PASS' if passed else 'FAIL'}] {case['id']} {case.get('name','')}")
            for r in runner.results:
                if not r["pass"]:
                    print(f"       - {r['assertion']}: {r['detail']}")
    total = len(case_results)
    passed_n = sum(1 for c in case_results if c["pass"])
    pass_rate = round(passed_n / total, 3) if total else 0.0
    by_kind: Dict[str, Dict[str, int]] = {}
    for c in case_results:
        k = c["kind"] or "unknown"
        by_kind.setdefault(k, {"total": 0, "pass": 0})
        by_kind[k]["total"] += 1
        by_kind[k]["pass"] += 1 if c["pass"] else 0
    gate = float((conf.get("quality_gates") or {}).get("skill_pass_rate_min", 0.9))
    benchmark = {
        "schema_version": "1.0.0",
        "skill": conf.get("skill"),
        "mode": "pipeline",
        "run_at": C.now_iso(),
        "arm": "skill",
        "total_cases": total,
        "passed": passed_n,
        "pass_rate": pass_rate,
        "gate": gate,
        "gate_passed": pass_rate >= gate,
        "by_kind": by_kind,
        "delta_vs_without_skill": {
            "note": "确定性脚本管线没有等价的 without_skill 产物（无脚本时无法稳定产出结构化交付）；baseline 记 0，Δ 仅作方向说明。",
            "without_skill_pass_rate": 0.0,
            "delta": pass_rate,
        },
        "cases": case_results,
        "results_dir": str(results_dir),
    }
    C.dump_json(benchmark, results_dir / "benchmark.json")
    C.dump_json(benchmark, EVAL_DIR / "benchmark_latest.json")
    if not quiet:
        print(f"\n=== pipeline eval: {passed_n}/{total} passed (pass_rate={pass_rate}, gate={gate}) ===")
        print(f"结果目录：{results_dir}")
    if strict and not benchmark["gate_passed"]:
        return 1
    return 0


def eval_trigger(strict: bool, quiet: bool, init_template: bool) -> int:
    conf = json.loads((EVAL_DIR / "trigger_queries.json").read_text(encoding="utf-8"))
    queries = conf.get("queries", [])
    results_path = EVAL_DIR / "trigger_results.json"
    template: Dict[str, Any] = {}
    for q in queries:
        template[q["id"]] = {"with_skill": [None, None, None], "without_skill": [None, None, None]}
    if init_template or not results_path.exists():
        payload = {
            "schema_version": "1.0.0",
            "instructions": "对每条 query 分别在有/无 skill 环境各跑 3 次，把是否调用 daoliu-quant 记为 true/false，回填本文件。",
            "results": template,
        }
        C.dump_json(payload, results_path)
        if not quiet:
            print(f"已生成触发测试模板：{results_path}")
            if init_template:
                return 0
    results_doc = read_json(results_path) or {}
    observed = results_doc.get("results") or {}
    measured = 0
    pos_total = pos_hit = neg_total = neg_hit = 0
    for q in queries:
        qid = q["id"]
        arm = observed.get(qid) or {}
        with_skill = arm.get("with_skill") or []
        with_skill = [x for x in with_skill if isinstance(x, bool)]
        if not with_skill:
            continue
        measured += 1
        trigger_rate = sum(1 for x in with_skill if x) / len(with_skill)
        fired = trigger_rate >= 0.5
        if q["expect_trigger"]:
            pos_total += 1
            pos_hit += 1 if fired else 0
        else:
            neg_total += 1
            neg_hit += 1 if fired else 0
    gates = conf.get("quality_gates") or {}
    recall = round(pos_hit / pos_total, 3) if pos_total else None
    false_rate = round(neg_hit / neg_total, 3) if neg_total else None
    status = "measured" if measured == len(queries) else ("partial" if measured else "pending_agent_run")
    benchmark = {
        "schema_version": "1.0.0",
        "skill": conf.get("skill", "daoliu-quant"),
        "mode": "trigger",
        "run_at": C.now_iso(),
        "status": status,
        "queries": len(queries),
        "measured": measured,
        "positive_recall": recall,
        "false_trigger_rate": false_rate,
        "gates": {"trigger_recall_min": gates.get("trigger_recall_min", 0.8),
                  "false_trigger_rate_max": gates.get("false_trigger_rate_max", 0.2)},
        "gate_passed": (status == "measured"
                        and recall is not None and recall >= float(gates.get("trigger_recall_min", 0.8))
                        and false_rate is not None and false_rate <= float(gates.get("false_trigger_rate_max", 0.2))),
        "results_file": str(results_path),
        "note": "需要 agent 在无脚本环境中实跑 3 次/条并回填 trigger_results.json；本 harness 只做统计与门槛判定。",
    }
    C.dump_json(benchmark, EVAL_DIR / "trigger_benchmark_latest.json")
    if not quiet:
        print(f"=== trigger eval: status={status}, measured={measured}/{len(queries)} ===")
        print(json.dumps({k: benchmark[k] for k in ("positive_recall", "false_trigger_rate", "gate_passed", "status")},
                         ensure_ascii=False, indent=2))
        if status != "measured":
            print("提示：先执行 python evals/run_eval.py --mode trigger --init，再由 agent 实跑并回填结果。")
    if strict and not benchmark["gate_passed"]:
        return 1
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv: Optional[List[str]] = None) -> int:
    C.setup_io()
    parser = argparse.ArgumentParser(
        description="daoliu-quant 评测 harness：pipeline 结构化断言 / trigger 触发率统计",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例:\n"
               "  python evals/run_eval.py --mode pipeline\n"
               "  python evals/run_eval.py --mode pipeline --cases E01,E07,E08\n"
               "  python evals/run_eval.py --mode trigger --init\n"
               "  python evals/run_eval.py --mode trigger --strict")
    parser.add_argument("--mode", choices=["pipeline", "trigger"], default="pipeline")
    parser.add_argument("--cases", default=None, help="逗号分隔的 case id（仅 pipeline 模式）")
    parser.add_argument("--strict", action="store_true", help="未达质量门槛时退出码 1")
    parser.add_argument("--init", action="store_true", help="trigger 模式：生成结果模板")
    parser.add_argument("--quiet", action="store_true", help="只输出结果 JSON")
    args = parser.parse_args(argv)
    filters = [x.strip() for x in args.cases.split(",") if x.strip()] if args.cases else None
    try:
        if args.mode == "trigger":
            return eval_trigger(args.strict, args.quiet, args.init)
        return eval_pipeline(filters, args.strict, args.quiet)
    except Exception as exc:  # pragma: no cover
        import traceback
        traceback.print_exc()
        print(f"[run_eval] ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
