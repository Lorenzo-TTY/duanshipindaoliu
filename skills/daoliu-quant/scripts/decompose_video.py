#!/usr/bin/env python
"""decompose_video.py — 视频拆解：mp4 → 抽帧 + 场景检测/镜头列表 → 对齐口播时间轴四阶段。

流程：
  1) ffmpeg 探测时长/抽帧（fps/宽度可配置）
  2) ffmpeg 场景检测（select=gt(scene,TH) + showinfo）→ 镜头列表；无检测结果回退帧差
  3) 解析时间轴文案 → S1 钩子/S2 产品/S3 CTA机制/S4 引导（复用 extract_text_features 的四阶段规则）
  4) 画面统计（亮度/色彩/清晰度/切换率/肤色/近景代理，复用 extract_visual_features 的确定性指标）
  5) 输出 decomposition.json（镜头/分段/阶段/统计/关键帧路径）+ 语义编码模板（供 agent 填表）

用法：
  python scripts/decompose_video.py --video data/43/视频.mp4 --transcript data/43/时间轴文案.txt --outdir /tmp/decomp43
  python scripts/decompose_video.py --video demo.mp4 --outdir /tmp/decomp --fps 0.5 --scene-threshold 0.4

退出码：0 成功；2 输入/ffmpeg 问题；1 内部错误。无网络依赖。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402
from _common import SkillError, error_exit  # noqa: E402
import extract_text_features as T  # noqa: E402
import extract_visual_features as V  # noqa: E402

DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
PTS_RE = re.compile(r"pts_time:\s*([0-9.]+)")


# ---------------------------------------------------------------------------
# ffmpeg
# ---------------------------------------------------------------------------
def load_decompose_conf() -> Dict[str, Any]:
    from _yaml import load_file
    path = C.CONFIG_DIR / "video_decompose.yaml"
    conf = load_file(str(path)) if path.exists() else {}
    return conf if isinstance(conf, dict) else {}


def find_ffmpeg(explicit: Optional[str], conf: Dict[str, Any]) -> str:
    candidates = []
    if explicit:
        candidates.append(explicit)
    env = os.environ.get((conf.get("ffmpeg", {}) or {}).get("env_var", "FFMPEG_PATH"))
    if env:
        candidates.append(env)
    candidates.extend((conf.get("ffmpeg", {}) or {}).get("candidates", []) or [])
    candidates.append("ffmpeg")
    for cand in candidates:
        if not cand:
            continue
        found = shutil.which(cand)
        if found:
            return found
        if Path(cand).exists():
            return cand
    raise SkillError("FFMPEG_NOT_FOUND", "找不到 ffmpeg：视频拆解需要 ffmpeg（抽帧/场景检测）",
                     hint="安装 ffmpeg 或用 --ffmpeg 指定路径；也可配置 config/video_decompose.yaml candidates",
                     next_steps=["Windows 示例：C:\\Program Files\\Tecplot\\Tecplot 360 EX 2024 R1\\bin\\ffmpeg.exe",
                                 "设置环境变量 FFMPEG_PATH", "或跳过拆解，直接提供关键帧目录 + 文案"])


def run_ffmpeg(ffmpeg: str, args: List[str], timeout: int = 300) -> Tuple[int, str, str]:
    cmd = [ffmpeg, "-hide_banner", "-nostdin"] + args
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return proc.returncode, proc.stdout or "", proc.stderr or ""


def probe_duration(ffmpeg: str, video: Path) -> float:
    code, out, err = run_ffmpeg(ffmpeg, ["-i", str(video)])
    m = DURATION_RE.search(err) or DURATION_RE.search(out)
    if not m:
        raise SkillError("VIDEO_PROBE_FAILED", f"无法读取视频时长：{video}",
                         hint=(err or out)[-400:],
                         next_steps=["确认是有效视频文件（mp4/mov）", "用 ffmpeg -i 手工确认文件可读"])
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def extract_frames(ffmpeg: str, video: Path, frames_dir: Path, fps: float, width: int,
                   quality: int, max_frames: int) -> int:
    frames_dir.mkdir(parents=True, exist_ok=True)
    vf = f"fps={fps},scale={width}:-2"
    code, out, err = run_ffmpeg(ffmpeg, ["-y", "-i", str(video), "-vf", vf, "-q:v", str(quality),
                                         "-frames:v", str(max_frames), str(frames_dir / "f%05d.jpg")])
    count = len(list(frames_dir.glob("*.jpg")))
    if code != 0 or count == 0:
        raise SkillError("FFMPEG_EXTRACT_FAILED", "ffmpeg 抽帧失败",
                         hint=(err or out)[-500:],
                         next_steps=["检查视频编码（H.264/H.265 mp4）", "降低 fps/宽度后重试"])
    return count


def detect_scenes(ffmpeg: str, video: Path, threshold: float, duration: float) -> List[float]:
    sel = f"select='gt(scene,{threshold})',showinfo"
    code, out, err = run_ffmpeg(ffmpeg, ["-i", str(video), "-an", "-vf", sel, "-f", "null", "-"])
    times = []
    for line in (err or "").splitlines():
        if "Parsed_showinfo" in line:
            m = PTS_RE.search(line)
            if m:
                t = float(m.group(1))
                if 0.05 < t < duration - 0.05:
                    times.append(round(t, 3))
    return sorted(set(times))


# ---------------------------------------------------------------------------
# 镜头 / 阶段
# ---------------------------------------------------------------------------
def build_shots(boundaries: List[float], duration: float, min_shot_s: float) -> List[Dict[str, Any]]:
    points = [0.0] + [b for b in boundaries if 0 < b < duration] + [duration]
    merged: List[float] = []
    for p in points:
        if not merged or p - merged[-1] >= min_shot_s:
            merged.append(p)
    if merged[-1] < duration:
        merged[-1] = duration
    shots = []
    for i in range(len(merged) - 1):
        start, end = merged[i], merged[i + 1]
        if end <= start:
            continue
        shots.append({"index": i + 1, "start": round(start, 2), "end": round(end, 2),
                      "duration": round(end - start, 2)})
    return shots


def frame_time(index: int, fps: float, start_offset: float = 0.0) -> float:
    return start_offset + (index - 1) / max(fps, 1e-6)


def nearest_frame(time_s: float, fps: float, count: int) -> int:
    idx = int(round(time_s * fps)) + 1
    return max(1, min(count, idx))


def assign_frame_metrics(frames_dir: Path, fps: float, norm: Dict[str, Any], width: int) -> List[Dict[str, Any]]:
    frames = sorted(frames_dir.glob("*.jpg"))
    metrics_list = []
    prev_gray = None
    for i, path in enumerate(frames, start=1):
        try:
            arr = V._load_image(path, width)
            m = V._frame_metrics(arr, norm)
        except Exception:
            continue
        diff = 0.0
        if prev_gray is not None and prev_gray.shape == m["gray"].shape:
            import numpy as np
            diff = float(np.abs(m["gray"] - prev_gray).mean())
        prev_gray = m["gray"]
        metrics_list.append({
            "frame": path.name, "index": i, "t": round(frame_time(i, fps), 3),
            "brightness": round(m["brightness"], 4), "colorfulness": round(m["colorfulness"], 4),
            "lap_var": round(m["lap_var"], 5), "skin_ratio": round(m["skin_ratio"], 4),
            "center_skin": round(m["center_skin"], 4), "diff_prev": round(diff, 4),
        })
    return metrics_list


def aggregate_metrics(rows: List[Dict[str, Any]], norm: Dict[str, Any]) -> Dict[str, Any]:
    if not rows:
        return {}
    n = len(rows)
    avg = lambda key: float(sum(r[key] for r in rows) / n)  # noqa: E731
    close_thr = float((norm.get("closeup") or {}).get("center_skin_threshold", 0.55))
    return {
        "n_frames": n,
        "brightness": round(avg("brightness"), 4),
        "colorfulness": round(avg("colorfulness"), 4),
        "sharpness": V._normalize_sharpness(avg("lap_var"), norm),
        "skin_ratio": round(avg("skin_ratio"), 4),
        "center_skin": round(avg("center_skin"), 4),
        "closeup_ratio": round(sum(1 for r in rows if r["center_skin"] > close_thr) / n, 4),
        "cut_rate": round(sum(1 for r in rows if r["diff_prev"] > float((norm.get("diff") or {}).get("threshold", 0.12)))
                          / max(1e-6, max(r["t"] for r in rows) - min(r["t"] for r in rows) + 1.0), 4),
    }


def parse_stages(transcript_path: Optional[str], duration: float,
                 keywords: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    if not transcript_path:
        return [], []
    text = C.read_text(transcript_path)
    segments = T.parse_timeline(text, duration)
    if not segments:
        return [], []
    timeline = T.split_stages(segments, duration, keywords)
    stage_windows = {s: [] for s in ("S1", "S2", "S3", "S4")}
    for entry in timeline:
        stage_windows.setdefault(entry["stage"], []).append({"start": entry["start"], "end": entry["end"]})
    seg_out = []
    for seg in segments:
        stage = "S2"
        for st in ("S1", "S2", "S3", "S4"):
            for win in stage_windows.get(st, []):
                if win["start"] - 1e-6 <= (seg["start"] + seg["end"]) / 2 <= win["end"] + 1e-6:
                    stage = st
                    break
        seg_out.append({"start": seg["start"], "end": seg["end"], "text": seg["text"],
                        "stage": stage, "estimated": bool(seg.get("estimated"))})
    return seg_out, timeline


def stage_stats(stages: List[Dict[str, Any]], frame_metrics: List[Dict[str, Any]],
                norm: Dict[str, Any]) -> List[Dict[str, Any]]:
    overall = aggregate_metrics(frame_metrics, norm)
    out = []
    for entry in stages:
        rows = [r for r in frame_metrics if entry["start"] <= r["t"] <= entry["end"]]
        stats = aggregate_metrics(rows, norm) if rows else {}
        if not stats:
            stats = {**overall, "estimated_from_overall": True}
        out.append({"stage": entry["stage"], "start": entry["start"], "end": entry["end"],
                    "text": entry.get("text", ""), **stats})
    return out


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def decompose(video: Path, outdir: Path, transcript: Optional[Path], video_id: Optional[str],
              ffmpeg: Optional[str] = None, fps: Optional[float] = None,
              scene_threshold: Optional[float] = None) -> Dict[str, Any]:
    conf = load_decompose_conf()
    ff = find_ffmpeg(ffmpeg, conf)
    frames_conf = conf.get("frames", {}) or {}
    scene_conf = conf.get("scene", {}) or {}
    fps = float(fps if fps is not None else frames_conf.get("fps", 1.0))
    width = int(frames_conf.get("width", 320))
    threshold = float(scene_threshold if scene_threshold is not None else scene_conf.get("threshold", 0.3))
    min_shot = float(scene_conf.get("min_shot_s", 0.8))
    norm = C.load_visual_norms()

    duration = probe_duration(ff, video)
    frames_dir = outdir / (conf.get("output", {}) or {}).get("frames_subdir", "frames")
    n_frames = extract_frames(ff, video, frames_dir, fps, width,
                              int(frames_conf.get("quality", 3)), int(frames_conf.get("max_frames", 300)))
    scene_times = detect_scenes(ff, video, threshold, duration)
    frame_metrics = assign_frame_metrics(frames_dir, fps, norm, width)
    method = "ffmpeg_scene"
    if not scene_times:
        # 回退：帧差切换点
        diff_thr = float((norm.get("diff") or {}).get("threshold", 0.12))
        scene_times = [m["t"] for m in frame_metrics if m["diff_prev"] > diff_thr * 2]
        method = "frame_diff_fallback"
    shots = build_shots(scene_times, duration, min_shot)
    for shot in shots:
        idx = nearest_frame(shot["start"], fps, n_frames)
        shot["keyframe"] = str(frames_dir.name) + f"/f{idx:05d}.jpg"
        rows = [m for m in frame_metrics if shot["start"] <= m["t"] <= shot["end"]]
        shot["stats"] = aggregate_metrics(rows, norm)

    keywords = C.load_text_keywords()
    segments, timeline = parse_stages(str(transcript) if transcript else None, duration, keywords)
    overall = aggregate_metrics(frame_metrics, norm)
    decomposition = {
        "schema_version": "2.0.0",
        "video_id": video_id or video.stem,
        "source": {"video": str(video.resolve()), "transcript": str(transcript.resolve()) if transcript else None},
        "duration_s": round(duration, 2),
        "fps": fps,
        "n_frames": n_frames,
        "frames_dir": str(frames_dir.name),
        "scene_detection": {"method": method, "threshold": threshold,
                            "scene_times": scene_times, "n_shots": len(shots)},
        "shots": shots,
        "segments": segments,
        "stage_timeline": timeline,
        "stage_stats": stage_stats(segments, frame_metrics, norm),
        "visual_stats": {"overall": overall,
                         "per_shot": [{"index": s["index"], **s["stats"]} for s in shots]},
        "keyframes": [s["keyframe"] for s in shots][: int((conf.get("output", {}) or {}).get("max_keyframes", 12))],
        "no_transcript": not bool(segments),
        "notes": [
            "镜头列表由 ffmpeg 场景检测生成；无场景切点样本回退为帧差法。",
            "四阶段由规则法对齐时间轴文案；无文案时 segments/stage_timeline 为空（no_transcript=true）。",
            "画面统计为确定性自动指标；语义特征（演示类型/场景/一致性）需 agent 按 semantic_coding_template.json 填表。",
        ],
        "generated_at": C.now_iso(),
    }
    return decomposition


def build_semantic_template(decomposition: Dict[str, Any], registry: Dict[str, Any]) -> Dict[str, Any]:
    tpl = V.build_template(registry, decomposition.get("video_id"), "beauty_base")
    tpl["_instructions"].append("按 decomposition.json 的 shots/stage_stats 逐段看帧后填写；每段可填多份（segments）。")
    tpl["decomposition_ref"] = "decomposition.json"
    tpl["segments"] = [
        {"segment_index": i + 1, "stage": s.get("stage"), "start": s.get("start"), "end": s.get("end"),
         "text": str(s.get("text", ""))[:120],
         "features": {k: None for k in V.VISUAL_SEMANTIC_IDS}}
        for i, s in enumerate(decomposition.get("segments") or [])
    ]
    if not tpl["segments"]:
        tpl["segments"] = [{"segment_index": 1, "stage": None, "start": 0, "end": decomposition.get("duration_s"),
                            "text": "", "features": {k: None for k in V.VISUAL_SEMANTIC_IDS}}]
    return tpl


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv: Optional[List[str]] = None) -> int:
    C.setup_io()
    parser = argparse.ArgumentParser(
        description="视频拆解：mp4 → 抽帧/场景检测/镜头列表 → 对齐口播四阶段 → decomposition.json + 语义编码模板",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例:\n"
               "  python scripts/decompose_video.py --video data/43/视频.mp4 --transcript data/43/时间轴文案.txt --outdir /tmp/decomp43\n"
               "  python scripts/decompose_video.py --video demo.mp4 --outdir /tmp/decomp --fps 0.5 --scene-threshold 0.4\n"
               "注：需要 ffmpeg（--ffmpeg 或环境变量 FFMPEG_PATH 或 config/video_decompose.yaml candidates）；不联网。")
    parser.add_argument("--video", "-v", required=True, help="输入视频（mp4/mov）")
    parser.add_argument("--transcript", "-t", default=None, help="可选：时间轴文案 txt（对齐四阶段）")
    parser.add_argument("--outdir", "-o", required=True, help="输出目录（frames/ + decomposition.json + template）")
    parser.add_argument("--video-id", default=None, help="video_id（默认视频文件名）")
    parser.add_argument("--ffmpeg", default=None, help="ffmpeg 可执行文件路径（默认自动探测）")
    parser.add_argument("--fps", type=float, default=None, help="抽帧帧率（默认 config 1.0）")
    parser.add_argument("--scene-threshold", type=float, default=None, help="场景检测阈值（默认 config 0.3，越大越不敏感）")
    parser.add_argument("--no-template", action="store_true", help="不输出语义编码模板")
    parser.add_argument("--quiet", action="store_true", help="不打印摘要")
    args = parser.parse_args(argv)

    try:
        video = C.resolve_path(args.video)
        if not video.exists():
            raise SkillError("FILE_NOT_FOUND", f"视频不存在：{video}", next_steps=["确认 --video 路径"])
        transcript = C.resolve_path(args.transcript) if args.transcript else None
        if transcript and not transcript.exists():
            raise SkillError("FILE_NOT_FOUND", f"文案不存在：{transcript}", next_steps=["确认 --transcript 路径或去掉该参数"])
        outdir = C.resolve_path(args.outdir)
        outdir.mkdir(parents=True, exist_ok=True)
        decomposition = decompose(video, outdir, transcript, args.video_id, args.ffmpeg, args.fps, args.scene_threshold)
        decomp_path = C.dump_json(decomposition, outdir / "decomposition.json")
        template_path = None
        if not args.no_template:
            registry = C.load_feature_registry()
            template = build_semantic_template(decomposition, registry)
            template_path = C.dump_json(template, outdir / "semantic_coding_template.json")
        if not args.quiet:
            C.print_summary("视频拆解完成", [
                f"video_id={decomposition['video_id']}  时长={decomposition['duration_s']}s  fps={decomposition['fps']}",
                f"抽帧 {decomposition['n_frames']} 张；镜头 {len(decomposition['shots'])} 个（{decomposition['scene_detection']['method']}）",
                f"四阶段分段 {len(decomposition['segments'])} 条；no_transcript={decomposition['no_transcript']}",
                f"输出: {decomp_path}" + (f" / {template_path}" if template_path else ""),
            ])
        print(json.dumps({"ok": True, "video_id": decomposition["video_id"],
                          "decomposition": str(decomp_path),
                          "template": str(template_path) if template_path else None,
                          "n_shots": len(decomposition["shots"]),
                          "n_segments": len(decomposition["segments"])}, ensure_ascii=False))
        return C.EXIT_OK
    except SkillError as exc:
        return error_exit(exc)
    except subprocess.TimeoutExpired:
        return error_exit(SkillError("FFMPEG_TIMEOUT", "ffmpeg 处理超时",
                                     next_steps=["缩短视频/降低 fps", "确认视频文件完整"]))
    except Exception as exc:  # pragma: no cover
        import traceback
        traceback.print_exc()
        return error_exit(SkillError("INTERNAL_ERROR", f"未预期错误：{exc}"))


if __name__ == "__main__":
    sys.exit(main())
