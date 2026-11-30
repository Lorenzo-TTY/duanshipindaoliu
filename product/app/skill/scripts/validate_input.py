#!/usr/bin/env python
"""validate_input.py — 输入契约检查 + 数据缺口检测 + 拒答/降级决策。

用法示例：
  python scripts/validate_input.py --input assets/examples/example_input_43.json
  python scripts/validate_input.py --input my_video.json --out tmp/validation_report.json --strict
  python scripts/validate_input.py --template --out my_video.json     # 生成输入模板

输出 validation_report.json：
  decision = accept（完整评分）/ degrade（缺一侧模态，降级评分）/ refuse（拒绝评分）
  每个问题带 fix 建议（validation loop 的 fix 阶段直接照做）。

退出码：0 accept；3 degrade（--strict 时 2）；2 refuse；1 内部错误。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402
from _common import SkillError, error_exit  # noqa: E402

MIN_TRANSCRIPT_CHARS = 15
MIN_VISUAL_SEMANTIC_FEATURES = 4
VISUAL_FEATURE_IDS = {
    "first3s_visual", "first3s_face", "first3s_product", "face_presence", "face_frame_ratio",
    "person_demo", "product_visibility", "demo_type", "demo_presence", "before_after", "scene",
    "subtitle_presence", "subtitle_density", "price_offer_sticker", "title_card",
    "countdown_or_urgency", "live_guide_visual", "brand_logo_visual", "visual_pace",
    "visual_quality_score", "v_text_consistency", "proof_moment_visual", "live_room_visual_cue",
    "visual_cta_strength",
}


def _effective_text(segments: List[dict]) -> str:
    parts = []
    for seg in segments:
        if isinstance(seg, dict):
            parts.append(str(seg.get("text", "")))
    text = "".join(parts)
    text = re.sub(r"[\s，。！？、,.!?;；:：\"'“”‘’（）()\[\]【】…—\-]+", "", text)
    return text


def _infer_duration(payload: Dict[str, Any], text_mode: str) -> Optional[float]:
    dur = payload.get("duration_s")
    if isinstance(dur, (int, float)) and dur > 0:
        return float(dur)
    segments = (payload.get("transcript") or {}).get("segments") or []
    ends = []
    for seg in segments:
        if isinstance(seg, dict) and isinstance(seg.get("end"), (int, float)):
            ends.append(float(seg["end"]))
    if ends:
        return max(ends)
    keyframes = payload.get("keyframes") or {}
    if keyframes.get("sampling_interval_s") and keyframes.get("frame_files"):
        return float(keyframes["sampling_interval_s"]) * len(keyframes["frame_files"])
    return None


def detect_modes(payload: Dict[str, Any]) -> Dict[str, Any]:
    transcript = payload.get("transcript") or {}
    segments = transcript.get("segments") or []
    text_chars = _effective_text(segments) if segments else ""
    has_valid_text = len(text_chars) >= MIN_TRANSCRIPT_CHARS
    has_timestamps = bool(segments) and any(
        isinstance(seg.get("start"), (int, float)) for seg in segments if isinstance(seg, dict)
    )
    if not has_valid_text:
        text_mode = "none"
    elif has_timestamps:
        text_mode = "full"
    else:
        text_mode = "estimated"

    keyframes = payload.get("keyframes") or {}
    semantic = keyframes.get("features") or {}
    semantic_ids = [fid for fid in semantic if fid in VISUAL_FEATURE_IDS]
    has_semantic = len(semantic_ids) >= MIN_VISUAL_SEMANTIC_FEATURES
    has_frames = bool(keyframes.get("frames_dir") or keyframes.get("frame_files") or keyframes.get("frame_table_csv"))
    if has_semantic and has_frames:
        visual_mode = "semantic_auto"
    elif has_semantic:
        visual_mode = "semantic_only"
    elif has_frames:
        visual_mode = "auto_only"
    else:
        visual_mode = "none"
    return {
        "text": text_mode,
        "visual": visual_mode,
        "text_chars": len(text_chars),
        "has_timestamps": has_timestamps,
        "semantic_feature_count": len(semantic_ids),
        "frames_source": {
            "frames_dir": keyframes.get("frames_dir"),
            "frame_files": len(keyframes.get("frame_files") or []),
            "frame_table_csv": keyframes.get("frame_table_csv"),
        },
    }


def build_report(payload: Dict[str, Any], pack: Dict[str, Any], meta: Dict[str, Any],
                 resolution: Dict[str, Any], strict: bool = False) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []
    gaps: List[Dict[str, Any]] = []
    errors: List[str] = []
    warnings: List[str] = list(resolution.get("warnings") or [])

    def check(cid: str, status: str, message: str, hint: str = "") -> None:
        checks.append({"id": cid, "status": status, "message": message, "hint": hint})

    # 1) 品类
    requested = str((payload.get("category") or {}).get("category_id", ""))
    mismatch = resolution.get("fallback") is True
    policy = (pack.get("fallback_policy") or {})
    if mismatch:
        on_mismatch = policy.get("on_category_mismatch", "refuse")
        if on_mismatch == "refuse":
            check("category_supported", "fail",
                  f"输入品类 {requested!r} 不在本包适用范围内（适用：{pack.get('applicability', {}).get('required_category_values', [])[:8]}…）",
                  policy.get("refusal_hint", ""))
            errors.append("CATEGORY_NOT_SUPPORTED")
            category_refuse = True
        else:
            check("category_supported", "warn", f"品类未精确匹配，已回退到 {resolution.get('match_method')}", policy.get("refusal_hint", ""))
            warnings.append("category_fallback")
            category_refuse = False
    else:
        check("category_supported", "pass", f"品类命中 {meta.get('category_id')}（{resolution.get('match_method')}）")
        category_refuse = False
    conf = (payload.get("category") or {}).get("claim_confidence")
    if isinstance(conf, (int, float)) and conf < 0.6:
        check("category_confidence", "warn", f"品类判断置信度较低（{conf}）", "建议人工确认品类字段，避免用错品类包")
        warnings.append("low_category_confidence")

    # 2) 模态
    modes = detect_modes(payload)
    if category_refuse:
        check("modality_available", "fail", "品类不支持，未进入模态检查", "先修正品类或新建品类包")
        decision = "refuse"
        mode = {"text": "none", "visual": "none"}
    elif modes["text"] == "none" and modes["visual"] == "none":
        check("modality_available", "fail", "既没有有效口播文案，也没有关键帧/画面特征，无法评分",
              "至少提供 transcript.segments（≥15 字）或 keyframes.features / frames_dir 之一")
        errors.append("MISSING_BOTH_MODALITIES")
        decision = "refuse"
        mode = {"text": "none", "visual": "none"}
    elif modes["text"] == "none":
        check("modality_available", "warn", "缺有效口播文案：降级为 visual_only 评分",
              "补充 transcript.segments 可得到完整评分（钩子/机制/CTA 只能从文本判断）")
        decision = "degrade"
        mode = {"text": "none", "visual": modes["visual"]}
    elif modes["visual"] == "none":
        check("modality_available", "warn", "缺画面特征：降级为 text_only 评分",
              "补充 keyframes.features（按 assets/templates/visual_coding_template.json）或 frames_dir")
        decision = "degrade"
        mode = {"text": modes["text"], "visual": "none"}
    else:
        check("modality_available", "pass", f"模态齐全（text={modes['text']}, visual={modes['visual']}）")
        decision = "accept"
        mode = {"text": modes["text"], "visual": modes["visual"]}

    # 3) 文案质量
    if modes["text"] != "none":
        quality = (payload.get("transcript") or {}).get("quality")
        if modes["text"] == "estimated":
            check("transcript_timestamps", "warn", "文案无时间戳：阶段切分按文本顺序 + 总时长均分估算",
                  "提供 [mm:ss] 时间轴可显著提高阶段定位与建议时间窗准确度")
            warnings.append("transcript_without_timestamps")
        if isinstance(quality, (int, float)) and quality <= 1:
            check("transcript_quality", "warn", "文案质量等级为差（ASR 错漏多），文本特征可能低估",
                  "人工核对关键句（钩子/价格/CTA）或改用精拆台词包")
            warnings.append("low_transcript_quality")
        if modes["text_chars"] < 60:
            gaps.append({"field": "transcript", "severity": "medium",
                         "impact": "文案过短，阶段占比/结构类特征不稳定",
                         "fix": "确认是否漏传台词，或接受较低的结构置信度"})

    # 4) 时长
    duration = _infer_duration(payload, modes["text"])
    if duration is None or duration <= 0:
        check("duration", "fail", "缺少 duration_s，且无法从时间戳/帧序列推断",
              "补充 duration_s（秒）；有 [mm:ss] 时间戳时至少给出最后一段 end")
        errors.append("MISSING_DURATION")
        if decision == "accept":
            decision = "refuse"
    else:
        check("duration", "pass", f"时长 {duration:.1f}s")
        if duration > 180:
            check("duration_range", "warn", f"时长 {duration:.0f}s 超过同类优秀样本上沿（约 113s）",
                  "结构类建议会提示压缩时长；若为直播切片可忽略")
            warnings.append("long_duration")

    # 5) 画面特征完整性
    if modes["visual"] in ("semantic_only", "semantic_auto"):
        semantic = ((payload.get("keyframes") or {}).get("features") or {})
        missing_core = [fid for fid in ("visual_quality_score", "demo_presence", "face_presence") if fid not in semantic]
        if missing_core:
            check("visual_semantic_completeness", "warn", f"画面语义缺少核心字段：{missing_core}",
                  "按 assets/templates/visual_coding_template.json 补填，或交给 extract_visual_features.py 生成模板")
            gaps.append({"field": f"keyframes.features.{missing_core}", "severity": "low",
                         "impact": "画面维度覆盖率下降", "fix": "补齐核心画面特征"})
    if modes["visual"] == "auto_only":
        check("visual_semantic_absent", "warn", "只有帧/帧指标，无画面语义：画面维度用自动代理值（置信度低）",
              "按 visual_coding_template.json 补语义编码后重跑，可显著提高画面维度置信度")

    # 6) 客户基础信息（影响规模预估与报告）
    client = payload.get("client") or {}
    baseline = client.get("baseline") or {}
    if not baseline.get("live_viewers_per_session"):
        gaps.append({"field": "client.baseline.live_viewers_per_session", "severity": "low",
                     "impact": "无法给出“引流规模预估”，报告只保留相对分数",
                     "fix": "提供客户近 7 场平均观看人次（可选）"})
    live_ctx = payload.get("live_context") or {}
    if live_ctx.get("paid_ratio") is None:
        warnings.append("paid_ratio_unknown")
        gaps.append({"field": "live_context.paid_ratio", "severity": "low",
                     "impact": "无法披露投放混杂（本项目已知付费占比与视频占比高度相关）",
                     "fix": "提供场次付费占比（平台流量结构），用于报告披露"})

    # 7) 输出决策与下一步
    required_features = (pack.get("data_contract") or {}).get("required_inputs", [])
    next_steps: List[str] = []
    if decision == "refuse":
        next_steps = [
            "按上面 fail 项修复输入（品类 / 模态 / 时长）",
            "运行 python scripts/validate_input.py --template 获取标准输入模板",
            "若品类确实不在支持范围：按 references/category_extension_guide.md 新建品类包",
        ]
    elif decision == "degrade":
        next_steps = [
            "接受降级结论（报告会标注 confidence 与“仅文本/仅画面”），或补齐缺失模态后重跑",
            "补齐后重新执行：python scripts/pipeline.py --input <修复后输入> --outdir <目录>",
        ]
    else:
        next_steps = ["运行 python scripts/pipeline.py --input <输入> --outdir <目录> 获取评分+建议+报告"]
    if errors and strict:
        # strict 模式下 degrade 也被视为失败（CI/批量评测用）
        pass

    return {
        "schema_version": C.SCHEMA_VERSION,
        "validated_at": C.now_iso(),
        "video_id": payload.get("video_id"),
        "category": {
            "requested": requested,
            "resolved": meta.get("category_id"),
            "resolved_version": meta.get("version"),
            "match_method": resolution.get("match_method"),
            "fallback": resolution.get("fallback", False),
            "pack_path": meta.get("path"),
        },
        "decision": decision,
        "mode": mode,
        "duration_s": round(float(duration), 2) if duration else None,
        "checks": checks,
        "gaps": gaps,
        "warnings": sorted(set(warnings)),
        "errors": errors,
        "required_features_missing": required_features if decision == "refuse" else [],
        "next_steps": next_steps,
        "recommended_command": None if decision == "refuse" else (
            "python scripts/pipeline.py --input <input.json> --outdir <outdir>"),
    }


def _template_payload() -> Dict[str, Any]:
    return {
        "schema_version": "1.0.0",
        "video_id": "demo_video_001",
        "category": {"category_id": "beauty_base", "subcategory": "粉底液", "price_band": "89-119元", "claim_confidence": 1.0},
        "duration_s": 33.7,
        "transcript": {
            "language": "zh",
            "quality": 3,
            "source": "asr",
            "has_timestamps": True,
            "segments": [
                {"start": 0.09, "end": 6.29, "text": "89不是一瓶，89也不是2瓶，为了品牌周年宠粉，老板直接大放假。"},
                {"start": 6.29, "end": 19.19, "text": "今天下单一瓶粉底液，到手送卸妆湿巾、试用装、散粉和粉扑，买一次够用一整年。"},
                {"start": 19.19, "end": 31.0, "text": "粉底液是一秒遮瑕提亮，3s 成膜，24h 水润持妆不暗沉。"},
                {"start": 31.0, "end": 33.7, "text": "粉底液不说了，赶紧去拍吧。"}
            ]
        },
        "keyframes": {
            "mode": "semantic",
            "features": {
                "first3s_visual": "产品特写", "first3s_face": 0, "first3s_product": 1,
                "face_presence": 1, "face_frame_ratio": 0.17, "person_demo": 0,
                "product_visibility": 3, "demo_type": "无演示", "demo_presence": 0,
                "before_after": 0, "scene": "棚拍/纯色背景", "subtitle_presence": 1,
                "subtitle_density": 2, "price_offer_sticker": 1, "title_card": 1,
                "countdown_or_urgency": 0, "live_guide_visual": 1, "brand_logo_visual": 1,
                "visual_pace": 2, "visual_quality_score": 3, "v_text_consistency": 2,
                "proof_moment_visual": 0, "live_room_visual_cue": 1, "visual_cta_strength": 2
            },
            "evidence": {"note": "示例；真实使用时填关键帧路径/时间戳"}
        },
        "client": {
            "account_type": "品牌自播",
            "account_name": "示例账号",
            "baseline": {"live_viewers_per_session": 28000, "conversion_rate": 0.02, "avg_price": 100}
        },
        "live_context": {"platform_penetration": 0.038, "paid_ratio": 0.2755, "live_viewers": 28000, "live_time": "20:00"},
        "assumptions": {"transcript_quality": "示例数据，不用于真实投放决策"},
        "meta": {"note": "由 validate_input.py --template 生成"}
    }


def main(argv: Optional[List[str]] = None) -> int:
    C.setup_io()
    parser = argparse.ArgumentParser(
        description="daoliu-quant 输入校验器：契约检查 + 数据缺口检测 + accept/degrade/refuse 决策",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例:\n  python scripts/validate_input.py --input assets/examples/example_input_43.json\n"
               "  python scripts/validate_input.py --template --out /tmp/my_video.json\n"
               "  python scripts/validate_input.py --input my.json --strict   # degrade 也按失败退出")
    parser.add_argument("--input", "-i", help="输入 JSON 路径（见 assets/schemas/input_video.schema.json）")
    parser.add_argument("--out", "-o", default=None, help="validation_report.json 输出路径")
    parser.add_argument("--template", action="store_true", help="输出输入模板 JSON（不读取 --input）")
    parser.add_argument("--category-pack", default=None, help="指定品类包路径（默认按 category_id 自动匹配）")
    parser.add_argument("--strict", action="store_true", help="严格模式：degrade 退出码 2")
    parser.add_argument("--json", action="store_true", help="把报告打印到 stdout（--out 时默认只打印摘要）")
    parser.add_argument("--quiet", action="store_true", help="不打印摘要")
    args = parser.parse_args(argv)

    try:
        if args.template:
            payload = _template_payload()
            text = json.dumps(payload, ensure_ascii=False, indent=2)
            if args.out:
                C.write_text(text + "\n", args.out)
                print(f"[validate_input] 输入模板已写入 {args.out}")
            else:
                print(text)
            return C.EXIT_OK

        if not args.input:
            raise SkillError("MISSING_ARGUMENT", "缺少 --input（或使用 --template 生成模板）",
                             next_steps=["python scripts/validate_input.py --help"])
        payload = C.load_json(args.input)
        C.validate_schema(payload, "input_video.schema.json", context=f"输入 {args.input}")

        raw_category = (payload.get("category") or {}).get("category_id")
        pack, meta, resolution = C.resolve_category_pack(raw_category)
        if args.category_pack:
            pack, meta = C.load_category_pack(pack_path=args.category_pack)
            resolution = {"requested": raw_category, "match_method": "explicit_pack", "fallback": False, "warnings": []}

        report = build_report(payload, pack, meta, resolution, strict=args.strict)
        report["input_path"] = str(Path(args.input).resolve())
        report["input_sha256"] = C.sha256_file(args.input)

        if args.out:
            C.dump_json(report, args.out)
        if args.json or not args.out:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        if not args.quiet and args.out:
            C.print_summary("输入校验结果", [
                f"video_id = {report['video_id']}",
                f"decision = {report['decision']}（mode: text={report['mode']['text']}, visual={report['mode']['visual']}）",
                f"checks: {sum(1 for c in report['checks'] if c['status'] == 'pass')} pass / "
                f"{sum(1 for c in report['checks'] if c['status'] == 'warn')} warn / "
                f"{sum(1 for c in report['checks'] if c['status'] == 'fail')} fail",
                f"报告: {args.out}",
            ])
            for err in report["errors"]:
                print(f"  [FAIL] {err}")
            for step in report["next_steps"][:3]:
                print(f"  [下一步] {step}")

        if report["decision"] == "refuse":
            err = SkillError("INPUT_REFUSED",
                             "输入不满足评分条件（" + ", ".join(report["errors"]) + "）",
                             hint="按 validation_report.gaps / checks 修复输入后重跑",
                             next_steps=report["next_steps"], exit_code=C.EXIT_REFUSED,
                             details={"validation_report": report})
            return error_exit(err)
        if report["decision"] == "degrade":
            if args.strict:
                return C.EXIT_REFUSED
            return C.EXIT_DEGRADED
        return C.EXIT_OK
    except SkillError as exc:
        return error_exit(exc)
    except Exception as exc:  # pragma: no cover - 兜底
        import traceback
        traceback.print_exc()
        return error_exit(SkillError("INTERNAL_ERROR", f"未预期错误：{exc}",
                                     hint="请把完整 traceback 反馈给维护者"))


if __name__ == "__main__":
    sys.exit(main())
