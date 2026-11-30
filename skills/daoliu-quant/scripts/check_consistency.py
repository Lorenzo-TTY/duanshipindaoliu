#!/usr/bin/env python
"""check_consistency.py — 与 modeler 的 per_video_scores.csv 对拍（必须 |Δ|≤0.5 或 Spearman≥0.99）。

对拍方式（默认 `--source merged`）：
  1) 从 text_features.csv + visual_features_a/b.csv 合并出 54 条的 rubric 编码特征；
     自动画面代理 av_* 取自 modeler 的 feature_matrix.csv（text/visual CSV 不含帧级自动指标）。
  2) 用 score.py 的 model_spec v1 引擎复算每条总分 / 维度分 / 分档。
  3) 与 per_video_scores.csv 比较：max|Δ|、mean|Δ|、Spearman、分档一致率、维度最大差。
`--source matrix`：直接用 feature_matrix.csv 的 t_*/v_*/av_* 列复算（纯公式校验，误差应 <0.01）。

用法：
  python scripts/check_consistency.py \
    --model-spec ../work/model/modeler/model_spec.json \
    --per-video ../work/model/modeler/per_video_scores.csv \
    --feature-matrix ../work/model/modeler/feature_matrix.csv \
    --text-csv ../work/coding/text/text_features.csv \
    --visual-csv ../work/coding/visual/visual_features_a.csv ../work/coding/visual/visual_features_b.csv \
    --out ../work/../deliverables/skills/daoliu-quant/examples/consistency_report.json

退出码：0 达标；1 未达标；2 输入错误。
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402
from _common import SkillError, error_exit, make_feature  # noqa: E402
import score as S  # noqa: E402

DIM_IDS = ["hook", "pain", "proof", "mech", "cta", "struct", "visual", "coupling"]


def read_csv(path: Path) -> List[Dict[str, str]]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def to_value(raw: Any) -> Any:
    if raw is None:
        return None
    s = str(raw).strip()
    if s in ("", "nan", "None", "NaN"):
        return None
    try:
        f = float(s)
        return int(f) if f == int(f) else f
    except ValueError:
        return s


def spearman(xs: List[float], ys: List[float]) -> Optional[float]:
    n = len(xs)
    if n < 3:
        return None

    def rank(vals: List[float]) -> List[float]:
        order = sorted(range(n), key=lambda i: vals[i])
        ranks = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and vals[order[j + 1]] == vals[order[i]]:
                j += 1
            avg = (i + j) / 2.0 + 1.0
            for k in range(i, j + 1):
                ranks[order[k]] = avg
            i = j + 1
        return ranks

    rx, ry = rank(xs), rank(ys)
    mx, my = statistics.fmean(rx), statistics.fmean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return round(num / den, 4) if den else None


def build_features_from_sources(fids: List[str], text_rows: Dict[str, dict], visual_rows: Dict[str, dict],
                                feature_matrix: Dict[str, dict], scorecard: Dict[str, Any],
                                source: str = "merged") -> Dict[str, Dict[str, Any]]:
    """返回 {fid: {skill_feature_id: value}}，覆盖 scorecard 需要 source_feature + av_*。"""
    needed = set()
    for dim in scorecard["dimensions"]:
        for feat in dim["features"]:
            if feat.get("source_feature"):
                needed.add(feat["source_feature"])
            if feat.get("fallback"):
                needed.add(feat["fallback"])
    docs: Dict[str, Dict[str, Any]] = {}
    for fid in fids:
        feats: Dict[str, Any] = {}
        if source == "matrix":
            row = feature_matrix[fid]
            for dim in scorecard["dimensions"]:
                for feat in dim["features"]:
                    src = feat.get("source_feature")
                    val = to_value(row.get(feat["model_feature_id"]))
                    if val is None and feat.get("fallback"):
                        val = to_value(row.get(feat["fallback"]))
                    if src and val is not None:
                        feats[src] = val
        else:
            t = text_rows.get(fid, {})
            v = visual_rows.get(fid, {})
            m = feature_matrix.get(fid, {})
            for key, raw in t.items():
                feats[key] = to_value(raw)
            for key, raw in v.items():
                feats[key] = to_value(raw)
            # av_* 自动代理：来自 modeler feature_matrix（本仓库无独立自动指标宽表）
            for key in ("av_visual_dynamics_0_3", "av_demo_proxy", "av_pace_proxy"):
                if key in m:
                    feats[key] = to_value(m[key])
        docs[fid] = feats
    return docs


def score_one(fid: str, values: Dict[str, Any], scorecard: Dict[str, Any], registry: Dict[str, Any],
              pack: Dict[str, Any], pack_meta: Dict[str, Any]) -> Dict[str, Any]:
    features = {}
    for key, value in values.items():
        if value is None:
            continue
        features[key] = make_feature(value, status="observed", confidence=1.0, source="agent")
    doc = {
        "schema_version": C.SCHEMA_VERSION,
        "video_id": fid,
        "category_id": "beauty_base",
        "mode": {"text": "full", "visual": "full"},
        "features": features,
        "stage_timeline": [],
        "quality": {"coverage": 1.0, "missing": [], "warnings": []},
    }
    return S.run_score(doc, scorecard, pack, pack_meta, registry)


def main(argv: Optional[List[str]] = None) -> int:
    C.setup_io()
    parser = argparse.ArgumentParser(description="与 modeler per_video_scores.csv 对拍（|Δ|≤0.5 或 Spearman≥0.99）")
    parser.add_argument("--model-spec", required=True, help="model_spec.json 路径")
    parser.add_argument("--per-video", required=True, help="per_video_scores.csv 路径")
    parser.add_argument("--feature-matrix", required=True, help="feature_matrix.csv 路径（自动代理 fallback + 纯公式模式）")
    parser.add_argument("--text-csv", default=None, help="text_features.csv（默认 merged 模式必填）")
    parser.add_argument("--visual-csv", nargs="*", default=[], help="visual_features_a/b.csv（默认 merged 模式必填）")
    parser.add_argument("--source", choices=["merged", "matrix"], default="merged")
    parser.add_argument("--out", default=None, help="输出 consistency_report.json")
    parser.add_argument("--max-delta", type=float, default=0.5, help="允许的最大 |Δ|（默认 0.5 分）")
    parser.add_argument("--min-spearman", type=float, default=0.99, help="允许的最小 Spearman（默认 0.99）")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    try:
        scorecard = S.apply_model_spec(C.load_scorecard(), C.load_json(args.model_spec))
        registry = C.load_feature_registry()
        pack, pack_meta = C.load_category_pack(C.DEFAULT_PACK_ID)

        per_video_rows = read_csv(Path(args.per_video))
        per_video = {str(r["fid"]): r for r in per_video_rows}
        matrix_rows = read_csv(Path(args.feature_matrix))
        feature_matrix = {str(r["fid"]): r for r in matrix_rows}
        fids = [str(r["fid"]) for r in per_video_rows]

        text_rows: Dict[str, dict] = {}
        visual_rows: Dict[str, dict] = {}
        if args.source == "merged":
            if not args.text_csv or not args.visual_csv:
                raise SkillError("MISSING_ARGUMENT", "--source merged 需要 --text-csv 与 --visual-csv",
                                 next_steps=["或改用 --source matrix 做纯公式校验"])
            for r in read_csv(Path(args.text_csv)):
                text_rows[str(r["fid"])] = r
            for path in args.visual_csv:
                for r in read_csv(Path(path)):
                    visual_rows[str(r["fid"])] = {**visual_rows.get(str(r["fid"]), {}), **r}

        docs = build_features_from_sources(fids, text_rows, visual_rows, feature_matrix, scorecard, args.source)

        rows = []
        for fid in fids:
            result = score_one(fid, docs[fid], scorecard, registry, pack, pack_meta)
            ref = per_video[fid]
            ref_score = float(ref["score"])
            ref_tier = str(ref["tier"]).strip()
            row = {
                "fid": fid,
                "batch": ref.get("batch"),
                "y_share": float(ref["y_share"]) if ref.get("y_share") not in (None, "") else None,
                "e_group": ref.get("e_group") or None,
                "score_calc": result["overall"]["score"],
                "score_ref": ref_score,
                "delta": round(result["overall"]["score"] - ref_score, 4),
                "tier_calc": result["overall"]["grade"],
                "tier_ref": ref_tier,
                "tier_match": result["overall"]["grade"] == ref_tier,
                "coverage": result["overall"]["coverage"],
                "dims_calc": {d["id"]: d["score"] for d in result["dimensions"]},
                "dims_ref": {d: (float(ref["dim_" + d]) if ref.get("dim_" + d) not in (None, "") else None) for d in DIM_IDS},
            }
            row["dims_delta"] = {d: (round(row["dims_calc"][d] - row["dims_ref"][d], 4)
                                     if row["dims_calc"].get(d) is not None and row["dims_ref"].get(d) is not None else None)
                                 for d in DIM_IDS}
            rows.append(row)

        deltas = [abs(r["delta"]) for r in rows]
        max_delta = max(deltas) if deltas else None
        mean_delta = round(statistics.fmean(deltas), 4) if deltas else None
        calc_scores = [r["score_calc"] for r in rows]
        ref_scores = [r["score_ref"] for r in rows]
        rho = spearman(calc_scores, ref_scores)
        tier_acc = round(sum(1 for r in rows if r["tier_match"]) / len(rows), 4) if rows else None
        dim_max = {}
        for d in DIM_IDS:
            vals = [abs(r["dims_delta"][d]) for r in rows if r["dims_delta"].get(d) is not None]
            dim_max[d] = round(max(vals), 4) if vals else None
        passed = (max_delta is not None and max_delta <= args.max_delta
                  and rho is not None and rho >= args.min_spearman)
        report = {
            "schema_version": C.SCHEMA_VERSION,
            "generated_at": C.now_iso(),
            "source": args.source,
            "n": len(rows),
            "pass": passed,
            "criteria": {"max_abs_delta": args.max_delta, "min_spearman": args.min_spearman},
            "summary": {
                "max_abs_delta": max_delta,
                "mean_abs_delta": mean_delta,
                "spearman": rho,
                "tier_match_rate": tier_acc,
                "dim_max_abs_delta": dim_max,
            },
            "inputs": {
                "model_spec": str(Path(args.model_spec)),
                "per_video": str(Path(args.per_video)),
                "feature_matrix": str(Path(args.feature_matrix)),
                "text_csv": str(args.text_csv) if args.text_csv else None,
                "visual_csv": [str(p) for p in args.visual_csv],
            },
            "rows": rows,
            "conclusion": ("与 modeler per_video_scores.csv 对拍通过：|Δ|≤%.1f 且 Spearman≥%.2f"
                           % (args.max_delta, args.min_spearman)) if passed else "对拍未达标：检查特征映射/缺失策略/阈值",
        }
        if args.out:
            C.dump_json(report, args.out)
        if not args.quiet:
            s = report["summary"]
            C.print_summary("一致性对拍（model_spec v1）", [
                f"样本数 = {report['n']}  source={args.source}",
                f"max|Δ| = {s['max_abs_delta']}  mean|Δ| = {s['mean_abs_delta']}  Spearman = {s['spearman']}",
                f"分档一致率 = {s['tier_match_rate']}  维度 max|Δ| = {s['dim_max_abs_delta']}",
                f"判定: {'PASS' if passed else 'FAIL'}（阈值 max|Δ|≤{args.max_delta}, ρ≥{args.min_spearman}）",
                f"输出: {args.out}" if args.out else "",
            ])
            bad = [r for r in rows if abs(r["delta"]) > 0.5]
            for r in bad[:5]:
                print(f"  [diff] fid={r['fid']} calc={r['score_calc']} ref={r['score_ref']} delta={r['delta']}")
        return C.EXIT_OK if passed else 1
    except SkillError as exc:
        return error_exit(exc)
    except Exception as exc:  # pragma: no cover
        import traceback
        traceback.print_exc()
        return error_exit(SkillError("INTERNAL_ERROR", f"未预期错误：{exc}"))


if __name__ == "__main__":
    sys.exit(main())
