#!/usr/bin/env python
"""pipeline.py — 端到端流水线：输入 → 校验 → 特征 → 评分 → 建议 → 报告（含 JSON 日志）。

步骤（每步都有校验门，失败不进入下一步；降级会被显式记录）：
  1) validate_input  输入契约检查 / 数据缺口 / accept-degrade-refuse
  2) extract text    规则法文本特征（无文案则跳过，mode=visual_only）
  3) extract visual  画面自动指标 + agent 语义合并（无画面则跳过，mode=text_only）
  4) merge           合并为 feature_vector.json（统一 schema）
  5) score           维度分 → 总分 → S/A/B/C/待优化（config/scorecard.json）
  6) advice          分阶段建议（P0/P1/P2 + 改写示例 + 时间轴）
  7) report          report.md + report.html + report_manifest.json

用法示例：
  python scripts/pipeline.py --input assets/examples/example_input_43.json --outdir /tmp/run_43
  python scripts/pipeline.py --input x.json --outdir out --model-spec model_spec.json
  python scripts/pipeline.py --help

退出码：0 完整成功；3 降级成功（缺一侧模态，报告已生成并标注）；2 拒绝评分；1 内部错误。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402
from _common import SkillError, error_exit  # noqa: E402
import validate_input as V  # noqa: E402
import extract_text_features as T  # noqa: E402
import extract_visual_features as VI  # noqa: E402
import score as S  # noqa: E402
import advice as A  # noqa: E402
import report as R  # noqa: E402
import classify_video as CLV  # noqa: E402
import score_v2_engine as E2  # noqa: E402
import advice_v2 as A2  # noqa: E402
import report_v2 as R2  # noqa: E402
import decompose_video as DV  # noqa: E402


def _merge_documents(text_doc: Optional[Dict[str, Any]], visual_doc: Optional[Dict[str, Any]],
                     payload: Dict[str, Any], registry: Dict[str, Any]) -> Dict[str, Any]:
    features: Dict[str, Any] = {}
    warnings: List[str] = []
    derived: Dict[str, Any] = {}
    timeline: List[Dict[str, Any]] = []
    text_mode = "none"
    visual_mode = "none"
    if text_doc:
        features.update(text_doc.get("features") or {})
        text_mode = (text_doc.get("mode") or {}).get("text", "full")
        timeline = text_doc.get("stage_timeline") or []
        derived["text"] = text_doc.get("derived", {})
        warnings.extend((text_doc.get("quality") or {}).get("warnings", []))
    if visual_doc:
        for fid, item in (visual_doc.get("features") or {}).items():
            if fid not in features:
                features[fid] = item
            elif features[fid].get("status") in ("missing", "auto_suggested") and item.get("status") == "observed":
                features[fid] = item
        visual_mode = (visual_doc.get("mode") or {}).get("visual", "none")
        derived["visual"] = visual_doc.get("derived", {})
        warnings.extend((visual_doc.get("quality") or {}).get("warnings", []))
    # 覆盖统计：model_spec v1 的 6 个能力维度特征中，有观测值的比例
    enabled_dims = {"hook", "pain", "proof", "mech", "cta", "struct", "visual", "coupling"}
    considered = [spec for spec in registry["features"] if spec.get("dimension") in enabled_dims]
    def has_value(item: Any) -> bool:
        return isinstance(item, dict) and item.get("status") in ("observed", "imputed", "auto_suggested") and item.get("value") is not None
    observed = [spec["id"] for spec in considered if has_value(features.get(spec["id"]))]
    missing = [spec["id"] for spec in considered if not has_value(features.get(spec["id"]))]
    coverage = round(len(observed) / max(1, len(considered)), 3)
    text_coverage = round(len([f for f in observed if (registry["_by_id"].get(f) or {}).get("source", "").startswith(("rubric:text", "derived", "input"))]) / 45.0, 3)
    visual_coverage = round(len([f for f in observed if (registry["_by_id"].get(f) or {}).get("source", "").startswith("rubric:visual")]) / 24.0, 3)
    doc = {
        "schema_version": C.SCHEMA_VERSION,
        "video_id": payload.get("video_id"),
        "category_id": (payload.get("category") or {}).get("category_id"),
        "extracted_at": C.now_iso(),
        "mode": {"text": text_mode, "visual": visual_mode},
        "features": features,
        "stage_timeline": timeline,
        "derived": derived,
        "raw": {},
        "quality": {"coverage": coverage, "missing": missing[:40], "warnings": sorted(set(warnings)),
                    "text_coverage": min(1.0, text_coverage), "visual_coverage": min(1.0, visual_coverage)},
    }
    C.validate_schema(doc, "feature_vector.schema.json", context="merged feature_vector")
    return doc


class RunLog:
    def __init__(self, video_id: str):
        self.video_id = video_id
        self.run_id = C.run_id(video_id)
        self.started_at = C.now_iso()
        self.steps: List[Dict[str, Any]] = []
        self._t0 = time.time()

    def add(self, name: str, status: str, outputs: Optional[List[str]] = None,
            message: str = "", details: Optional[Dict[str, Any]] = None, duration_ms: Optional[int] = None) -> None:
        self.steps.append({
            "name": name, "status": status, "duration_ms": duration_ms, "message": message,
            "outputs": outputs or [], "details": details or {},
        })

    def elapsed_ms(self) -> int:
        return int((time.time() - self._t0) * 1000)

    def finish(self, status: str, error: Optional[str] = None) -> Dict[str, Any]:
        return {
            "schema_version": C.SCHEMA_VERSION,
            "run_id": self.run_id,
            "video_id": self.video_id,
            "started_at": self.started_at,
            "finished_at": C.now_iso(),
            "total_duration_ms": self.elapsed_ms(),
            "status": status,
            "error": error,
            "steps": self.steps,
        }


def run_pipeline(payload: Dict[str, Any], outdir: Path, pack_path: Optional[str] = None,
                 model_spec_path: Optional[str] = None) -> Dict[str, Any]:
    outdir.mkdir(parents=True, exist_ok=True)
    log = RunLog(str(payload.get("video_id")))
    artifacts: List[Dict[str, str]] = []

    # ---- step 1: validate ----
    t0 = time.time()
    raw_category = (payload.get("category") or {}).get("category_id")
    if pack_path:
        pack, meta = C.load_category_pack(pack_path=pack_path)
        resolution = {"requested": raw_category, "match_method": "explicit_pack", "fallback": False, "warnings": []}
    else:
        pack, meta, resolution = C.resolve_category_pack(raw_category)
    validation = V.build_report(payload, pack, meta, resolution)
    val_path = C.dump_json(validation, outdir / "01_validation.json")
    artifacts.append({"path": val_path.name, "description": "输入校验与降级决策"})
    log.add("validate_input", validation["decision"], [val_path.name],
            f"decision={validation['decision']} mode={validation['mode']}",
            {"checks": len(validation["checks"]), "errors": validation["errors"]},
            int((time.time() - t0) * 1000))
    if validation["decision"] == "refuse":
        log_path = C.dump_json(log.finish("refused", "; ".join(validation["errors"])), outdir / "pipeline_log.json")
        err = SkillError("INPUT_REFUSED", "输入不满足评分条件，流水线终止（未生成评分/报告）",
                         hint="按 01_validation.json 的 checks/gaps 修复后重跑",
                         next_steps=validation.get("next_steps", []),
                         exit_code=C.EXIT_REFUSED,
                         details={"validation": validation, "pipeline_log": str(log_path)})
        err.details["outdir"] = str(outdir)
        raise err

    duration = validation.get("duration_s") or payload.get("duration_s")
    keywords = C.load_text_keywords()
    T.apply_pack_lexicon(keywords, pack)
    registry = C.load_feature_registry()

    # ---- step 2: text ----
    text_doc = None
    t0 = time.time()
    if validation["mode"]["text"] != "none":
        try:
            segments = T._segments_from_payload(payload, float(duration))
            if not segments:
                raise SkillError("EMPTY_TRANSCRIPT", "文案为空，跳过文本特征")
            text_doc = T.extract(segments, float(duration), payload, keywords, registry)
            text_path = C.dump_json(text_doc, outdir / "02_text_features.json")
            artifacts.append({"path": text_path.name, "description": "文本特征（规则法）"})
            log.add("extract_text_features", "ok", [text_path.name],
                    f"hook={C.get_value(text_doc['features'], 'hook_type')} 阶段数={C.get_value(text_doc['features'], 'stage_completeness')}",
                    {"coverage": text_doc["quality"]["coverage"]}, int((time.time() - t0) * 1000))
        except SkillError as exc:
            text_doc = None
            log.add("extract_text_features", "skipped", [], f"{exc.code}: {exc.message}", {}, int((time.time() - t0) * 1000))
    else:
        log.add("extract_text_features", "skipped", [], "无有效文案（visual_only 模式）", {}, 0)

    # ---- step 3: visual ----
    visual_doc = None
    t0 = time.time()
    if validation["mode"]["visual"] != "none":
        try:
            keyframes = payload.get("keyframes") or {}
            norms = C.load_visual_norms()
            auto_result = None
            if keyframes.get("frames_dir"):
                auto_result = VI.compute_from_frames(keyframes["frames_dir"], norms,
                                                     keyframes.get("sampling_interval_s"),
                                                     int(norms.get("frames", {}).get("max_frames", 160)))
            elif keyframes.get("frame_table_csv"):
                auto_result = VI.compute_from_table(keyframes["frame_table_csv"], norms,
                                                    payload.get("video_id"), keyframes.get("sampling_interval_s"))
            elif keyframes.get("frame_files"):
                auto_result = VI.compute_from_frames(str(Path(keyframes["frame_files"][0]).parent), norms,
                                                     keyframes.get("sampling_interval_s"),
                                                     int(norms.get("frames", {}).get("max_frames", 160)))
            semantic = VI.load_semantic_from_input(payload)
            visual_doc = VI.merge(auto_result, semantic, registry, payload.get("video_id"),
                                  (payload.get("category") or {}).get("category_id"), norms)
            visual_path = C.dump_json(visual_doc, outdir / "03_visual_features.json")
            artifacts.append({"path": visual_path.name, "description": "画面特征（自动指标+语义）"})
            log.add("extract_visual_features", "ok", [visual_path.name],
                    f"mode={visual_doc['mode']['visual']} 覆盖率={visual_doc['quality']['coverage']}",
                    {}, int((time.time() - t0) * 1000))
        except SkillError as exc:
            visual_doc = None
            log.add("extract_visual_features", "skipped", [], f"{exc.code}: {exc.message}", {}, int((time.time() - t0) * 1000))
    else:
        log.add("extract_visual_features", "skipped", [], "无画面输入（text_only 模式）", {}, 0)

    # ---- step 4: merge ----
    t0 = time.time()
    feature_doc = _merge_documents(text_doc, visual_doc, payload, registry)
    fv_path = C.dump_json(feature_doc, outdir / "04_feature_vector.json")
    artifacts.append({"path": fv_path.name, "description": "合并特征向量"})
    log.add("merge_features", "ok", [fv_path.name],
            f"coverage={feature_doc['quality']['coverage']} mode={feature_doc['mode']}",
            {"missing": len(feature_doc["quality"]["missing"])}, int((time.time() - t0) * 1000))

    # ---- step 5: score ----
    t0 = time.time()
    scorecard = C.load_scorecard()
    if model_spec_path:
        scorecard = S.apply_model_spec(scorecard, C.load_json(model_spec_path))
        log.add("apply_model_spec", "ok", [], f"model_version={scorecard.get('model_version')}", {}, 0)
    score_result = S.run_score(feature_doc, scorecard, pack, meta, registry)
    score_path = C.dump_json(score_result, outdir / "05_score_result.json")
    artifacts.append({"path": score_path.name, "description": "评分结果"})
    log.add("score", "ok", [score_path.name],
            f"{score_result['overall']['score']} 分 → {score_result['overall']['grade']}",
            {"confidence": score_result["confidence"]["value"]}, int((time.time() - t0) * 1000))

    # ---- step 6: advice ----
    t0 = time.time()
    rules_conf = C.load_advice_rules()
    advice_result = A.generate_advice(feature_doc, score_result, rules_conf, pack, payload)
    C.validate_schema(advice_result, "advice_output.schema.json", context="advice_output")
    advice_path = C.dump_json(advice_result, outdir / "06_advice.json")
    artifacts.append({"path": advice_path.name, "description": "分阶段优化建议"})
    log.add("advice", "ok", [advice_path.name],
            f"{len(advice_result['items'])} 条建议（P0={sum(1 for x in advice_result['items'] if x['priority'] == 'P0')}）",
            {}, int((time.time() - t0) * 1000))

    # ---- step 7: report ----
    t0 = time.time()
    title = f"导流短视频量化诊断报告 · {payload.get('video_id')}"
    md_path = outdir / "report.md"
    html_path = outdir / "report.html"
    C.write_text(R.render_markdown(feature_doc, score_result, advice_result, pack, payload), md_path)
    C.write_text(R.render_html(feature_doc, score_result, advice_result, pack, payload, title), html_path)
    artifacts.extend([{"path": md_path.name, "description": "Markdown 报告"},
                      {"path": html_path.name, "description": "自包含 HTML 报告"}])
    manifest = R.build_manifest(outdir, [md_path, html_path], feature_doc, score_result, pack, payload, artifacts)
    manifest["files"] = [f for f in manifest["files"] if f["path"] not in ("report_manifest.json", "pipeline_log.json")]
    manifest_path = C.dump_json(manifest, outdir / "report_manifest.json")
    artifacts.append({"path": manifest_path.name, "description": "报告清单"})
    log.add("report", "ok", [md_path.name, html_path.name, manifest_path.name],
            f"status={manifest['status']}", {"files": len(manifest["files"])}, int((time.time() - t0) * 1000))

    final_status = "degraded" if validation["decision"] == "degrade" else "completed"
    log_doc = log.finish(final_status)
    log_doc["outputs"] = [a["path"] for a in artifacts]
    log_path = C.dump_json(log_doc, outdir / "pipeline_log.json")
    return {"status": final_status, "validation": validation, "feature_vector": feature_doc,
            "score": score_result, "advice": advice_result, "manifest": manifest,
            "outdir": str(outdir), "pipeline_log": str(log_path),
            "artifacts": [str(outdir / a["path"]) for a in artifacts]}


# ---------------------------------------------------------------------------
# v2 流水线：校验→特征→先分类→多因子 DEI→类内建议→v2 报告
# ---------------------------------------------------------------------------
def run_pipeline_v2(payload: Dict[str, Any], outdir: Path,
                    pack_path: Optional[str] = None) -> Dict[str, Any]:
    outdir.mkdir(parents=True, exist_ok=True)
    log = RunLog(str(payload.get("video_id")))
    artifacts: List[Dict[str, str]] = []

    # step 1: validate
    t0 = time.time()
    raw_category = (payload.get("category") or {}).get("category_id")
    if pack_path:
        pack, meta = C.load_category_pack(pack_path=pack_path)
        resolution = {"requested": raw_category, "match_method": "explicit_pack", "fallback": False, "warnings": []}
    else:
        pack, meta, resolution = C.resolve_category_pack(raw_category)
    validation = V.build_report(payload, pack, meta, resolution)
    val_path = C.dump_json(validation, outdir / "01_validation.json")
    artifacts.append({"path": val_path.name, "description": "输入校验与降级决策"})
    log.add("validate_input", validation["decision"], [val_path.name],
            f"decision={validation['decision']} mode={validation['mode']}", {}, int((time.time() - t0) * 1000))
    if validation["decision"] == "refuse":
        log_path = C.dump_json(log.finish("refused", "; ".join(validation["errors"])), outdir / "pipeline_log.json")
        raise SkillError("INPUT_REFUSED", "输入不满足评分条件，流水线终止", hint="按 01_validation.json 修复",
                         next_steps=validation.get("next_steps", []), exit_code=C.EXIT_REFUSED,
                         details={"validation": validation, "pipeline_log": str(log_path)})

    duration = validation.get("duration_s") or payload.get("duration_s")
    keywords = C.load_text_keywords()
    T.apply_pack_lexicon(keywords, pack)
    registry = C.load_feature_registry()

    # step 2-4: text/visual/merge
    text_doc = None
    t0 = time.time()
    if validation["mode"]["text"] != "none":
        try:
            segments = T._segments_from_payload(payload, float(duration))
            text_doc = T.extract(segments, float(duration), payload, keywords, registry)
            p = C.dump_json(text_doc, outdir / "02_text_features.json")
            artifacts.append({"path": p.name, "description": "文本特征"})
            log.add("extract_text_features", "ok", [p.name], "", {}, int((time.time() - t0) * 1000))
        except SkillError as exc:
            log.add("extract_text_features", "skipped", [], f"{exc.code}: {exc.message}", {}, 0)
    else:
        log.add("extract_text_features", "skipped", [], "无有效文案", {}, 0)

    visual_doc = None
    t0 = time.time()
    if validation["mode"]["visual"] != "none":
        try:
            keyframes = payload.get("keyframes") or {}
            norms = C.load_visual_norms()
            auto_result = None
            if keyframes.get("frames_dir"):
                auto_result = VI.compute_from_frames(keyframes["frames_dir"], norms,
                                                     keyframes.get("sampling_interval_s"),
                                                     int(norms.get("frames", {}).get("max_frames", 160)))
            elif keyframes.get("frame_table_csv"):
                auto_result = VI.compute_from_table(keyframes["frame_table_csv"], norms,
                                                    payload.get("video_id"), keyframes.get("sampling_interval_s"))
            semantic = VI.load_semantic_from_input(payload)
            visual_doc = VI.merge(auto_result, semantic, registry, payload.get("video_id"),
                                  (payload.get("category") or {}).get("category_id"), norms)
            p = C.dump_json(visual_doc, outdir / "03_visual_features.json")
            artifacts.append({"path": p.name, "description": "画面特征"})
            log.add("extract_visual_features", "ok", [p.name], "", {}, int((time.time() - t0) * 1000))
        except SkillError as exc:
            log.add("extract_visual_features", "skipped", [], f"{exc.code}: {exc.message}", {}, 0)
    else:
        log.add("extract_visual_features", "skipped", [], "无画面输入", {}, 0)

    feature_doc = _merge_documents(text_doc, visual_doc, payload, registry)
    fv_path = C.dump_json(feature_doc, outdir / "04_feature_vector.json")
    artifacts.append({"path": fv_path.name, "description": "合并特征向量"})
    log.add("merge_features", "ok", [fv_path.name], f"coverage={feature_doc['quality']['coverage']}", {}, 0)

    # step 5: classify
    t0 = time.time()
    arch, classw = CLV.load_configs()
    classification = CLV.classify(feature_doc, arch, classw)
    cls_path = C.dump_json(classification, outdir / "07_classify.json")
    artifacts.append({"path": cls_path.name, "description": "内容分类（K×意图+权重向量）"})
    log.add("classify_video", "ok", [cls_path.name],
            f"{classification['class']['id']}×{classification['intent']['id']}", {}, int((time.time() - t0) * 1000))

    # step 6: multi-factor DEI
    t0 = time.time()
    score_v2 = E2.run_score_v2(feature_doc, classification, payload)
    C.validate_schema(score_v2, "score_result_v2.schema.json", context="score_result_v2")
    score_path = C.dump_json(score_v2, outdir / "08_score_v2.json")
    artifacts.append({"path": score_path.name, "description": "多因子 DEI 评分"})
    log.add("score_v2", "ok", [score_path.name],
            f"DEI={score_v2['dei']['score']} {score_v2['dei']['tier']}", {}, int((time.time() - t0) * 1000))

    # 覆盖不足 → 自动回退 v1（把 v1 结果写 05，并在报告/摘要标注原因）
    fallback_v1 = None
    if score_v2["dei"].get("fallback_to_v1"):
        v1_scorecard = S.load_scorecard()
        pack2, meta2 = C.load_category_pack(C.DEFAULT_PACK_ID)
        v1_result = S.run_score(feature_doc, v1_scorecard, pack2, meta2, registry)
        v1_path = C.dump_json(v1_result, outdir / "05_score_result.json")
        artifacts.append({"path": v1_path.name, "description": "v1 回退评分（DEI 覆盖不足）"})
        fallback_v1 = {"score": v1_result["overall"]["score"], "grade": v1_result["overall"]["grade"],
                       "grade_label": v1_result["overall"]["grade_label"],
                       "model_version": v1_result["model_version"],
                       "reason": score_v2["dei"].get("fallback_reason")}
        log.add("fallback_v1", "ok", [v1_path.name],
                f"DEI 实测维度不足 → 回退 v1：{v1_result['overall']['score']} {v1_result['overall']['grade']}", {}, 0)

    # step 7: advice v2
    t0 = time.time()
    advice_result = A2.generate_advice_v2(feature_doc, score_v2, classification)
    C.validate_schema(advice_result, "advice_output.schema.json", context="advice_v2")
    advice_path = C.dump_json(advice_result, outdir / "09_advice_v2.json")
    artifacts.append({"path": advice_path.name, "description": "类内优化建议"})
    log.add("advice_v2", "ok", [advice_path.name], f"{len(advice_result['items'])} 条", {}, int((time.time() - t0) * 1000))

    # step 8: report v2
    t0 = time.time()
    title = f"导流短视频多因子诊断（v2）· {payload.get('video_id')}"
    md_path = outdir / "report.md"
    html_path = outdir / "report.html"
    C.write_text(R2.render_markdown_v2(feature_doc, score_v2, advice_result, classification), md_path)
    C.write_text(R2.render_html_v2(feature_doc, score_v2, advice_result, classification, None, title), html_path)
    artifacts.extend([{"path": md_path.name, "description": "Markdown 报告（v2）"},
                      {"path": html_path.name, "description": "HTML 报告（v2）"}])
    manifest = R2.build_manifest_v2(outdir, [md_path, html_path], feature_doc, score_v2, classification, payload, artifacts)
    manifest["files"] = [f for f in manifest["files"] if f["path"] not in ("report_manifest.json", "pipeline_log.json")]
    manifest_path = C.dump_json(manifest, outdir / "report_manifest.json")
    artifacts.append({"path": manifest_path.name, "description": "报告清单"})
    log.add("report_v2", "ok", [md_path.name, html_path.name], f"status={manifest['status']}",
            {"files": len(manifest["files"])}, int((time.time() - t0) * 1000))

    status = "degraded" if validation["decision"] == "degrade" else "completed"
    log_doc = log.finish(status)
    log_doc["outputs"] = [a["path"] for a in artifacts]
    log_path = C.dump_json(log_doc, outdir / "pipeline_log.json")
    return {"status": status, "validation": validation, "feature_vector": feature_doc,
            "classification": classification, "score": score_v2, "fallback_v1": fallback_v1,
            "advice": advice_result,
            "manifest": manifest, "outdir": str(outdir), "pipeline_log": str(log_path),
            "artifacts": [str(outdir / a["path"]) for a in artifacts]}



def _payload_from_video(video_path: Path, transcript_path: Optional[Path], semantic_path: Optional[Path],
                        outdir: Path, category_id: str = "beauty_base", fps: Optional[float] = None,
                        scene_threshold: Optional[float] = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """视频一等入口：先 decompose（抽帧/场景/镜头/四阶段），再装配 input payload。

    - 有 --semantic（agent 填好的语义编码）→ keyframes.features 用语义 + frames_dir 自动指标（mixed）；
    - 无 semantic → keyframes.frames_dir 自动指标（auto_only，hook 用 av_* 代理）。
    """
    decomp_dir = outdir / "decomposition"
    decomp_dir.mkdir(parents=True, exist_ok=True)
    decomposition = DV.decompose(video_path, decomp_dir, transcript_path, video_path.stem,
                                 fps=fps, scene_threshold=scene_threshold)
    C.dump_json(decomposition, decomp_dir / "decomposition.json")
    registry = C.load_feature_registry()
    template = DV.build_semantic_template(decomposition, registry)
    C.dump_json(template, decomp_dir / "semantic_coding_template.json")
    segments = [{"start": s["start"], "end": s["end"], "text": s["text"]}
                for s in decomposition.get("segments") or []]
    keyframes: Dict[str, Any] = {"frames_dir": str(decomp_dir / "frames"),
                                 "sampling_interval_s": float(decomposition.get("fps") or 1.0),
                                 "evidence": {"frames": decomposition.get("keyframes") or [],
                                              "notes": "由 decompose_video 自动拆解"}}
    if semantic_path:
        semantic = C.load_json(semantic_path)
        feats = semantic
        if isinstance(semantic, dict) and "keyframes" in semantic:
            feats = semantic["keyframes"].get("features") or {}
        keyframes["features"] = feats or {}
        keyframes["mode"] = "mixed"
    else:
        keyframes["mode"] = "frames_dir"
    payload = {
        "schema_version": "1.0.0",
        "video_id": video_path.stem,
        "category": {"category_id": category_id, "claim_confidence": 1.0},
        "duration_s": float(decomposition.get("duration_s") or 1.0),
        "transcript": {"language": "zh", "quality": 2, "source": "video_decompose",
                       "has_timestamps": True, "segments": segments},
        "keyframes": keyframes,
        "assumptions": {"note": "输入为视频：先 decompose_video 抽帧/场景/四阶段，再抽取特征；"
                                "未提供 --semantic 时画面语义为自动指标（auto_only）。"},
        "meta": {"source_video": str(video_path), "decomposition_dir": str(decomp_dir)},
    }
    return payload, decomposition

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv: Optional[List[str]] = None) -> int:
    C.setup_io()
    parser = argparse.ArgumentParser(
        description="daoliu-quant 端到端流水线：输入→校验→文本/画面特征→评分→建议→报告",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例:\n"
               "  python scripts/pipeline.py --input assets/examples/example_input_43.json --outdir /tmp/run_43\n"
               "  python scripts/pipeline.py --input x.json --outdir out --model-spec model_spec.json\n"
               "输出目录包含：01_validation.json / 02_text_features.json / 03_visual_features.json /\n"
               "  04_feature_vector.json / 05_score_result.json / 06_advice.json / report.md / report.html /\n"
               "  report_manifest.json / pipeline_log.json")
    parser.add_argument("--input", "-i", default=None, help="输入 JSON（与 --video 二选一）")
    parser.add_argument("--video", "-v", default=None, help="视频一等入口：mp4（自动先 decompose 再抽特征）")
    parser.add_argument("--transcript", "-t", default=None, help="[--video] 可选：时间轴文案 txt")
    parser.add_argument("--semantic", default=None, help="[--video] 可选：agent 填好的语义编码 JSON（与自动指标合并）")
    parser.add_argument("--category-id", default="beauty_base", help="[--video] 品类 id（默认 beauty_base）")
    parser.add_argument("--fps", type=float, default=None, help="[--video] 抽帧帧率（默认 config 1.0）")
    parser.add_argument("--scene-threshold", type=float, default=None, help="[--video] 场景检测阈值（默认 config 0.3）")
    parser.add_argument("--outdir", "-o", required=True, help="输出目录（不存在会自动创建）")
    parser.add_argument("--category-pack", default=None, help="品类包路径（默认按输入 category_id 自动匹配）")
    parser.add_argument("--model-spec", default=None, help="阶段2：model_spec.json（覆盖评分卡权重/阈值）")
    parser.add_argument("--engine", choices=["v1", "v2"], default="v1",
                        help="评分引擎：v1（默认，2 维评分卡）/ v2（先分类 + 多因子 DEI）")
    parser.add_argument("--strict", action="store_true", help="严格模式：降级（缺一侧模态）也返回退出码 2")
    parser.add_argument("--quiet", action="store_true", help="只打印最终 JSON 摘要")
    args = parser.parse_args(argv)

    try:
        outdir = Path(args.outdir)
        if not outdir.is_absolute():
            outdir = Path.cwd() / outdir
        decomposition = None
        if args.video:
            video_path = C.resolve_path(args.video)
            if not video_path.exists():
                raise SkillError("FILE_NOT_FOUND", f"视频不存在：{video_path}", next_steps=["确认 --video 路径"])
            transcript_path = C.resolve_path(args.transcript) if args.transcript else None
            semantic_path = C.resolve_path(args.semantic) if args.semantic else None
            outdir.mkdir(parents=True, exist_ok=True)
            payload, decomposition = _payload_from_video(video_path, transcript_path, semantic_path, outdir,
                                                         args.category_id, args.fps, args.scene_threshold)
            if not args.quiet:
                print(f"[pipeline] 视频拆解完成：{decomposition['duration_s']}s / {len(decomposition['shots'])} 镜头 / "
                      f"{len(decomposition['segments'])} 分段（{decomposition['scene_detection']['method']}）")
        else:
            if not args.input:
                raise SkillError("MISSING_ARGUMENT", "需要 --input <json> 或 --video <mp4> 之一",
                                 next_steps=["python scripts/pipeline.py --help"])
            input_path = C.resolve_path(args.input)
            payload = C.load_json(input_path)
            C.validate_schema(payload, "input_video.schema.json", context=f"输入 {input_path}")
            payload.setdefault("meta", {})
            if isinstance(payload["meta"], dict):
                payload["meta"].setdefault("source_path", str(input_path))
        if args.engine == "v2":
            result = run_pipeline_v2(payload, outdir, args.category_pack)
            dei = result["score"]["dei"]
            summary = {
                "ok": True, "engine": "v2", "status": result["status"],
                "video_id": payload.get("video_id"),
                "class": {"id": (result["classification"]["class"] or {}).get("id"),
                          "label": (result["classification"]["class"] or {}).get("label"),
                          "intent": (result["classification"]["intent"] or {}).get("id")},
                "dei": {"score": dei["score"], "tier": dei["tier"], "tier_label": dei["tier_label"],
                        "coverage": dei["coverage"], "class_effect": dei["class_effect"],
                        "sensitivity": {"min": dei["sensitivity"]["min"], "max": dei["sensitivity"]["max"]}},
                "confidence": result["score"]["confidence"],
                "fallback_to_v1": bool(result["score"]["dei"].get("fallback_to_v1")),
                "fallback_v1": result.get("fallback_v1"),
                "advice_count": len(result["advice"]["items"]),
                "outdir": result["outdir"],
                "report_html": str(Path(result["outdir"]) / "report.html"),
                "pipeline_log": result["pipeline_log"],
                "decomposition": (str(outdir / "decomposition" / "decomposition.json") if args.video else None),
                "flags": [f["code"] for f in result["score"]["flags"]],
            }
            if not args.quiet:
                C.print_summary("流水线完成（v2 多因子）", [
                    f"video_id={summary['video_id']}  status={summary['status']}  "
                    f"类别={summary['class']['id']}×{summary['class']['intent']}",
                    f"DEI {summary['dei']['score']}（{summary['dei']['tier_label']}，coverage {summary['dei']['coverage']}）",
                    f"敏感性区间 [{summary['dei']['sensitivity']['min']}, {summary['dei']['sensitivity']['max']}]",
                    f"置信度 {summary['confidence']['value']}({summary['confidence']['label']})  建议 {summary['advice_count']} 条",
                    f"报告：{summary['report_html']}",
                ])
                for flag in result["score"]["flags"][:8]:
                    print(f"  [{flag['severity']}] {flag['code']}")
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            if result["status"] == "degraded":
                return C.EXIT_REFUSED if args.strict else C.EXIT_DEGRADED
            return C.EXIT_OK
        result = run_pipeline(payload, outdir, args.category_pack, args.model_spec)
        score = result["score"]["overall"]
        summary = {
            "ok": True,
            "status": result["status"],
            "video_id": payload.get("video_id"),
            "mode": result["feature_vector"]["mode"],
            "score": score["score"],
            "raw_score": score["raw_score"],
            "grade": score["grade"],
            "grade_label": score["grade_label"],
            "confidence": result["score"]["confidence"],
            "advice_count": len(result["advice"]["items"]),
            "outdir": result["outdir"],
            "report_html": str(Path(result["outdir"]) / "report.html"),
            "pipeline_log": result["pipeline_log"],
            "flags": [f["code"] for f in result["score"]["flags"]],
        }
        if not args.quiet:
            C.print_summary("流水线完成", [
                f"video_id={summary['video_id']}  status={summary['status']}  mode={summary['mode']}",
                f"评分：{summary['score']} 分（原始 {summary['raw_score']}）→ {summary['grade_label']}"
                f"  置信度 {summary['confidence']['value']}({summary['confidence']['label']})",
                f"建议：{summary['advice_count']} 条",
                f"报告：{summary['report_html']}",
                f"日志：{summary['pipeline_log']}",
            ])
            for flag in result["score"]["flags"][:6]:
                print(f"  [{flag['severity']}] {flag['code']}")
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        if result["status"] == "degraded":
            return C.EXIT_REFUSED if args.strict else C.EXIT_DEGRADED
        return C.EXIT_OK
    except SkillError as exc:
        return error_exit(exc)
    except Exception as exc:  # pragma: no cover
        traceback.print_exc()
        return error_exit(SkillError("INTERNAL_ERROR", f"未预期错误：{exc}"))


if __name__ == "__main__":
    sys.exit(main())
