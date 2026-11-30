# -*- coding: utf-8 -*-
"""LIVEFLOW Quant Studio 本地全栈服务（Python 标准库 ThreadingHTTPServer）。

启动：
    python app/server.py --port 8787            # 前台运行，Ctrl+C 退出
    python app/server.py --port 8787 --open     # 自动打开浏览器

岗位约束：
- 零第三方依赖、零 CDN；静态资源仅来自 app/web（全部本地文件）与 data/assets；
- 模型/skill 内置：所有分析都通过 core.skill_bridge 调 app/skill 内冻结脚本；
- API Key 只透传给 deepseek 模块做 Authorization 头，不落盘、不打印、不写日志；
- 统一错误格式 {ok:false, code, message, next_steps[]}。
"""
from __future__ import annotations

import sys

# 保持产品目录干净：不在 app/ 下生成 __pycache__
sys.dont_write_bytecode = True

import argparse
import importlib
import json
import mimetypes
import os
import re
import signal
import socket
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlparse

from core import data_store, paths, skill_bridge
from core.skill_bridge import SkillBridgeError

APP_TITLE = "LIVEFLOW Quant Studio"
SERVER_VERSION = "1.0.0"
JSON_MIME = "application/json; charset=utf-8"
HTML_MIME = "text/html; charset=utf-8"
STATIC_MIME = {
    ".html": HTML_MIME,
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".ttf": "font/ttf",
    ".mp4": "video/mp4",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/plain; charset=utf-8",
    ".map": "application/json; charset=utf-8",
}

FALLBACK_INDEX = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>LIVEFLOW Quant Studio</title>
<style>body{background:#0B1220;color:#E6F1FF;font-family:"Microsoft YaHei",system-ui,sans-serif;
margin:0;display:flex;align-items:center;justify-content:center;min-height:100vh}
.card{background:#101A2E;border:1px solid #1E2C47;border-radius:16px;padding:40px 48px;max-width:720px}
h1{color:#35E0D0;font-size:24px}code{background:#0B1220;padding:2px 6px;border-radius:6px;color:#FF7A45}</style></head>
<body><div class="card"><h1>LIVEFLOW Quant Studio 后端已就绪</h1>
<p>前端静态资源（app/web/index.html）尚未安装。API 已可用：</p>
<ul><li><code>/api/health</code> · <code>/api/model</code> · <code>/api/samples</code></li>
<li><code>/api/analyze</code> · <code>/api/decompose</code> · <code>/api/indicators</code> · <code>/api/skill</code> · <code>/api/chat</code></li></ul>
<p>把前端构建产物放到 <code>app/web/</code> 后刷新本页即可。</p></div></body></html>"""


# ---------------------------------------------------------------------------
# 统一异常与响应工具
# ---------------------------------------------------------------------------
class ApiError(Exception):
    def __init__(self, code: str, message: str, next_steps: Optional[List[str]] = None,
                 http_status: int = 400, details: Optional[Dict[str, Any]] = None):
        self.code = code
        self.message = message
        self.next_steps = next_steps or []
        self.http_status = http_status
        self.details = details or {}
        super().__init__(message)


def _error_payload(code: str, message: str, next_steps: Optional[List[str]] = None,
                   details: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"ok": False, "code": code, "message": message,
                               "next_steps": list(next_steps or [])}
    if details:
        payload["details"] = details
    return payload


def _ok_payload(data: Any, **extra: Any) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"ok": True, "data": data}
    payload.update(extra)
    return payload


def _json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def _now_iso() -> str:
    from datetime import datetime, timezone, timedelta
    return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# multipart/form-data 解析（单文件；仅用于小文件上传兼容）
# ---------------------------------------------------------------------------
def _parse_multipart(content_type: str, body: bytes) -> Tuple[Optional[str], bytes, Dict[str, str]]:
    """解析 multipart/form-data（单文件 + 文本字段），返回 (filename, 文件内容, 文本字段)。"""
    match = re.search(r'boundary="?([^";]+)"?', content_type or "")
    if not match:
        raise ApiError("BAD_MULTIPART", "multipart 缺少 boundary", next_steps=["改用 octet-stream 上传"], http_status=400)
    boundary = match.group(1).encode("utf-8")
    delimiter = b"--" + boundary
    parts = body.split(delimiter)
    filename: Optional[str] = None
    file_content = b""
    fields: Dict[str, str] = {}
    for part in parts:
        if b"\r\n\r\n" not in part:
            continue
        raw_headers, content = part.split(b"\r\n\r\n", 1)
        headers = raw_headers.decode("utf-8", errors="replace")
        if content.endswith(b"\r\n"):
            content = content[:-2]
        name_match = re.search(r'name="([^"]*)"', headers)
        field_name = name_match.group(1) if name_match else ""
        if "filename=" in headers:
            if filename is not None:   # 只取第一个文件
                continue
            name_match_file = re.search(r'filename="([^"]*)"', headers)
            filename = name_match_file.group(1) if name_match_file else "upload.mp4"
            file_content = content
        elif field_name:
            fields[field_name] = content.decode("utf-8", errors="replace")
    if filename is None and not file_content:
        raise ApiError("BAD_MULTIPART", "multipart 中未找到文件字段",
                       next_steps=["改用 octet-stream 上传（Content-Type: application/octet-stream）"],
                       http_status=400)
    return filename, file_content, fields


def _offline_placeholder_chat(messages: List[Dict[str, Any]]) -> Dict[str, Any]:
    """AI 模块（core/deepseek.py）尚未安装时的最小离线兜底，保证 /api/chat 永远可用。"""
    text = ""
    for message in reversed(messages or []):
        if str(message.get("role")) == "user":
            text = str(message.get("content") or "")
            break
    tool_trace: List[Dict[str, Any]] = []
    reply = ""
    sample_match = re.search(r"(43|47|53|31|15)", text)
    model_match = re.search(r"DEI|模型|口径|阈值|权重|指标", text)
    if sample_match and re.search(r"分析|样例|案例|看看|诊断|打分", text):
        fid = sample_match.group(1)
        result = skill_bridge.tool_dispatch("analyze_copy", {"sample_id": fid})
        tool_trace.append({"round": 1, "tool": "analyze_copy", "ok": bool(result.get("ok")),
                           "args": {"sample_id": fid},
                           "summary": "样例 %s 分析" % fid})
        if result.get("ok"):
            data = result.get("data") or {}
            primary = data.get("primary") or {}
            cls = data.get("class") or {}
            reply = (f"（离线模式：未配置 DeepSeek API Key 或 AI 模块未安装，使用内置规则助手）\n\n"
                     f"样例 {fid} 分析完成：{cls.get('dual_label') or ''}；"
                     f"v1 内容分 {data.get('v1', {}).get('score')}（{data.get('v1', {}).get('grade_label')}）；"
                     f"v2 DEI {data.get('v2', {}).get('dei')}（{data.get('v2', {}).get('tier_label')}）；"
                     f"建议 {len((data.get('advice') or {}).get('items') or [])} 条。"
                     f"主口径：{primary.get('metric')}。可在「视频分析」页查看完整报告。")
        else:
            reply = f"（离线模式）样例 {fid} 分析失败：{result.get('message')}。可稍后重试或查看 /api/samples。"
    elif model_match:
        tool_trace.append({"round": 1, "tool": "explain_model", "ok": True,
                           "args": {}, "summary": "模型口径摘要"})
        model = data_store.model_summary()
        thresholds = model.get("thresholds") or {}
        reply = ("（离线模式）LIVEFLOW 量化模型 v2.0.0-frozen：DEI 由 4 个效果维度"
                 "（导流份额/引流效率/规模承接/流量能力）按「类别×意图」条件化权重加权；"
                 f"分档阈值：S≥{thresholds.get('S')}、A≥{thresholds.get('A')}、"
                 f"B≥{thresholds.get('B')}、C≥{thresholds.get('C')}、D<{thresholds.get('C')}。"
                 "无实测 I1-I9 时仅回退 v1 内容评分（FALLBACK_TO_V1），不宣称成交预测。"
                 "配置 DeepSeek API Key 后可获得完整对话式诊断。")
    else:
        reply = ("（离线模式：未配置 DeepSeek API Key 或 AI 模块未安装）我可以帮你：\n"
                 "1) 分析内置样例（例如「分析样例 43」）；\n"
                 "2) 解释 DEI / 权重 / 阈值口径（例如「解释 DEI」）；\n"
                 "3) 在「视频分析」页上传 mp4 或粘贴文案+画面特征做完整诊断。\n"
                 "在右上角设置中填入 DeepSeek API Key 可获得在线对话能力。")
    return {
        "ok": True,
        "mode": "offline",
        "reply": reply,
        "tool_trace": tool_trace,
        "model": "offline-placeholder",
        "usage": {},
        "fallback_reason": "AI_MODULE_NOT_INSTALLED",
        "suggestions": ["分析样例 43", "解释 DEI", "我该改哪里"],
    }


# ---------------------------------------------------------------------------
# 可选功能模块（product-workspace 的 core/projects.py / core/jobs.py）插件路由
# ---------------------------------------------------------------------------
class Response:
    """插件路由自定义响应（二进制/自定义 content-type）。"""

    def __init__(self, body: bytes, content_type: str = "application/octet-stream",
                 status: int = 200, headers: Optional[Dict[str, str]] = None):
        self.body = body
        self.content_type = content_type
        self.status = status
        self.headers = headers or {}


class Request:
    """插件 handler 的请求对象（不直接暴露 socket 细节，便于模块解耦）。"""

    def __init__(self, handler: "Handler", method: str, path: str,
                 params: Dict[str, str], query: Dict[str, List[str]]):
        self.handler = handler
        self.method = method
        self.path = path
        self.params = params
        self.query = query

    @property
    def headers(self):
        return self.handler.headers

    def body_bytes(self, limit: Optional[int] = None) -> bytes:
        if limit is None:
            limit = int(float(paths.cfg("userdata.max_upload_mb", 300)) * 1024 * 1024)
        return self.handler._read_body(limit)

    def json(self, limit: Optional[int] = None) -> Dict[str, Any]:
        raw = self.body_bytes(limit if limit is not None
                              else int(float(paths.cfg("server.max_json_mb", 4)) * 1024 * 1024))
        if not raw:
            return {}
        try:
            parsed = json.loads(raw.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ApiError("INVALID_JSON", f"请求 JSON 解析失败：{exc}", http_status=400)
        if not isinstance(parsed, dict):
            raise ApiError("INVALID_JSON", "请求 JSON 顶层必须是对象", http_status=400)
        return parsed


class Router:
    """最小路由表：router.add(method, "/api/x/{id}", handler)。"""

    def __init__(self) -> None:
        self._routes: List[Tuple[str, "re.Pattern[str]", Any, str]] = []

    def add(self, method: str, pattern: str, handler: Any) -> None:
        method = str(method or "GET").upper()
        parts = re.split(r"(\{[A-Za-z_][A-Za-z0-9_]*\})", str(pattern or ""))
        regex_parts: List[str] = []
        for part in parts:
            match = re.fullmatch(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", part)
            if match:
                regex_parts.append(f"(?P<{match.group(1)}>[^/]+)")
            else:
                regex_parts.append(re.escape(part))
        self._routes.append((method, re.compile("^" + "".join(regex_parts) + "$"), handler, str(pattern)))

    def match(self, method: str, path: str):
        for route_method, regex, handler, pattern in self._routes:
            if route_method != method:
                continue
            matched = regex.match(path)
            if matched:
                params = {key: unquote(value) for key, value in matched.groupdict().items()}
                return params, handler, pattern
        return None

    @property
    def count(self) -> int:
        return len(self._routes)


PLUGIN_ROUTER = Router()
PLUGIN_MODULES: Dict[str, Any] = {}
LEGACY_HANDLERS: List[Any] = []


def load_plugins() -> None:
    """动态加载可选功能模块（缺失不阻塞主服务）。"""
    for module_name in ("projects", "jobs", "customer_api", "material_index", "deepseek_models", "diagnosis"):
        try:
            module = importlib.import_module(f"core.{module_name}")
        except ModuleNotFoundError:
            continue
        except Exception:  # pragma: no cover - 模块自身语法/依赖错误
            traceback.print_exc()
            continue
        PLUGIN_MODULES[module_name] = module
        register = getattr(module, "register_routes", None)
        if callable(register):
            try:
                register(PLUGIN_ROUTER)
                print(f"[LIVEFLOW] 已挂载可选模块 core.{module_name}（路由表共 {PLUGIN_ROUTER.count} 条）", flush=True)
            except Exception:  # pragma: no cover
                traceback.print_exc()
        elif callable(getattr(module, "handle_request", None)):
            LEGACY_HANDLERS.append(module.handle_request)


def plugin_capabilities() -> Dict[str, Any]:
    return {
        "projects": "projects" in PLUGIN_MODULES,
        "jobs": "jobs" in PLUGIN_MODULES,
        "customer_api": "customer_api" in PLUGIN_MODULES,
        "diagnosis": "diagnosis" in PLUGIN_MODULES,
        "material_index": "material_index" in PLUGIN_MODULES,
        "deepseek_models": "deepseek_models" in PLUGIN_MODULES,
        "plugin_routes": PLUGIN_ROUTER.count,
    }


INTERNAL_ROUTE_PREFIXES = ("/api/samples", "/api/model", "/api/skill", "/api/internal")


def _cfg_mode() -> str:
    return str(paths.cfg("mode", "customer") or "customer").lower()


def provider_allowed(handler: Any, query: Dict[str, List[str]]) -> bool:
    """内部（服务商）模式判定：?provider=1 / X-Provider / X-Provider-Token / config mode。"""
    if _cfg_mode() in ("provider", "internal", "dev"):
        return True
    if bool(paths.cfg("provider.allow_internal_for_all", False)):
        return True
    flag = str(paths.cfg("provider.query_flag", "provider") or "provider")
    if str((query.get(flag) or [""])[0]).lower() in ("1", "true", "yes"):
        return True
    headers = getattr(handler, "headers", None)
    if headers is not None:
        if str(headers.get("X-Provider") or "").lower() in ("1", "true", "yes"):
            return True
        token = str(paths.cfg("provider.token", "") or "")
        provided = str(headers.get("X-Provider-Token") or "")
        if token and provided and provided == token:
            return True
    return False


# 客户模式黑箱：以下内部权重/模型字段不对客户返回（provider=1/Token 才返回）
CUSTOMER_HIDDEN_KEYS = {
    "weights", "weights_global_prior", "prior_weight", "prior_weights",
    "class_weights_by_class", "class_matrix", "class_matrix_rows",
    "weight_ahp", "weight", "sub_weight", "factor_weights",
}


def sanitize_for_customer(obj: Any, depth: int = 0) -> Any:
    """递归裁剪客户模式不应看到的内部权重/模型细节（保留通俗结果/建议/口径说明）。"""
    if depth > 12:
        return obj
    if isinstance(obj, dict):
        return {key: sanitize_for_customer(value, depth + 1)
                for key, value in obj.items()
                if key not in CUSTOMER_HIDDEN_KEYS and "weight" not in str(key).lower()}
    if isinstance(obj, list):
        return [sanitize_for_customer(item, depth + 1) for item in obj[:500]]
    if isinstance(obj, str):
        return (obj.replace("model_spec_v2", "内置模型").replace("model_spec", "内置模型")
                   .replace("indicator_scores.csv", "内置指标表"))
    return obj


def _narrate_callable() -> Optional[Any]:
    for module_name in ("core.narrate", "core.deepseek"):
        try:
            module = importlib.import_module(module_name)
        except Exception:
            continue
        fn = getattr(module, "narrate", None)
        if callable(fn):
            return fn
    return None


def _plain_tier(tier: Any) -> str:
    return {"S": "标杆样板", "A": "值得投放", "B": "及格线", "C": "需要优化", "D": "建议重做"}.get(
        str(tier or ""), str(tier or "未分档"))


def _template_narrate(analysis: Dict[str, Any], language: str = "zh", style: str = "seller") -> Dict[str, Any]:
    """无 DeepSeek / AI 模块不可用时的确定性模板叙述（保证接口永不 500 且内容可用）。"""
    analysis = analysis if isinstance(analysis, dict) else {}
    plain = analysis.get("plain") or {}
    primary = analysis.get("primary") or {}
    v1 = analysis.get("v1") or {}
    v2 = analysis.get("v2") or {}
    class_data = analysis.get("class") or {}
    archetype = class_data.get("archetype") or {}
    intent = class_data.get("intent") or {}
    reasons = analysis.get("key_reasons") or []
    advice = analysis.get("advice") or {}
    groups = advice.get("groups") or {}
    benchmark = analysis.get("benchmark") or {}
    tier_plain = primary.get("tier_plain") or _plain_tier(primary.get("tier"))
    score = primary.get("score")
    headline = (
        f"这条视频的导流力属于【{tier_plain}】"
        + (f"（{[r.get('title') for r in reasons[:1]][0]}是最大漏点）" if reasons and reasons[0].get("title") else "。")
    )
    summary_parts = []
    if score is not None:
        summary_parts.append(f"主口径 {primary.get('metric')} = {score}（{tier_plain}）")
    if v1.get("score") is not None:
        summary_parts.append(f"v1 内容导流力 {v1.get('score')} 分（{v1.get('grade_plain') or v1.get('grade_label') or v1.get('grade')}）")
    if v2.get("dei") is not None:
        summary_parts.append(f"内容评估 DEI {v2.get('dei')}（{_plain_tier(v2.get('tier'))}，口径 B，provisional）")
    if analysis.get("dei_measured") is not None:
        summary_parts.append(f"实测 DEI {analysis.get('dei_measured')}（{_plain_tier(analysis.get('dei_measured_tier'))}，口径 A）")
    summary = "；".join(summary_parts) + "。" if summary_parts else "已完成内容分析，详见结构化诊断。"
    if archetype.get("id"):
        summary += f" 内容形态判定为「{archetype.get('id')} {archetype.get('label') or ''}」"
        if intent.get("id"):
            summary += f" × 导流意图「{intent.get('id')} {intent.get('label') or ''}」"
        summary += "。"
    cohort = benchmark.get("cohort") or {}
    if cohort.get("n") and (benchmark.get("v1_score") or {}).get("median") is not None:
        summary += (f" 同类基准（{cohort.get('label')}，n={cohort.get('n')}）："
                    f"v1 中位数 {benchmark['v1_score'].get('median')}、"
                    f"实测 DEI 中位数 {(benchmark.get('dei_measured') or {}).get('median')}。")
    why_lines = []
    for index, reason in enumerate(reasons[:3], 1):
        detail = reason.get("detail") or reason.get("title")
        windows = (reason.get("evidence") or {}).get("time_windows") or []
        window_text = ""
        if windows:
            start = windows[0].get("start")
            end = windows[0].get("end")
            if isinstance(start, (int, float)) and isinstance(end, (int, float)):
                window_text = f"（{start:.1f}s–{end:.1f}s）"
        why_lines.append(f"{index}. {detail}{window_text}")
    p0 = [item for item in (groups.get("P0") or []) if isinstance(item, dict)]
    p1 = [item for item in (groups.get("P1") or []) if isinstance(item, dict)]
    how_lines = []
    for item in (p0 + p1)[:5]:
        issue = item.get("issue") or ""
        suggestion = item.get("suggestion") or ""
        after = item.get("after") or ""
        line = f"【{item.get('priority_plain') or item.get('priority')}】{issue} → {suggestion}"
        if after and after != suggestion:
            line += f"；可改成：「{after}」"
        how_lines.append(line)
    suggestion_texts = [
        {"advice_id": item.get("id"), "priority": item.get("priority"),
         "text": f"{item.get('issue')} → {item.get('suggestion')}"}
        for item in (p0 + p1 + [i for i in (groups.get("P2") or []) if isinstance(i, dict)])[:8]
    ]
    rewrite_draft: Dict[str, Any] = {}
    if p0:
        first = p0[0]
        rewrite_draft = {"before": first.get("before"), "after": first.get("after"),
                         "advice_id": first.get("id"), "issue": first.get("issue")}
    sections = [
        {"id": "verdict", "title": "一句话结论", "text": headline},
        {"id": "why", "title": "为什么（关键原因）", "text": "\n".join(why_lines) or "数据不足，暂无关键原因。"},
        {"id": "how", "title": "怎么改（优先动作）", "text": "\n".join(how_lines) or "暂无建议，请补充文案/画面特征后重试。"},
    ]
    return {
        "ok": True,
        "mode": "offline",
        "data": {
            "headline": headline,
            "summary": summary,
            "sections": sections,
            "suggestion_texts": suggestion_texts,
            "rewrite_draft": rewrite_draft,
            "disclaimer": "本段由本地模板生成（未调用 DeepSeek），供参考；配置 DeepSeek API Key 可获得更自然的个性化叙述。",
            "generated_by": "template",
            "language": language,
            "style": style,
        },
    }


# ---------------------------------------------------------------------------
# HTTP 处理器
# ---------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = "LiveflowQuantStudio/" + SERVER_VERSION
    protocol_version = "HTTP/1.1"
    # 上传/长连接超时（秒）：大视频上传或慢客户端不至于无限占用线程
    timeout = int(paths.cfg("server.socket_timeout_s", 300))

    # ---- 基础响应 ----
    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        # 只打方法/路径/状态，不打印请求体、查询参数中的密钥、请求头
        sys.stderr.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), fmt % args))

    def _cors_headers(self) -> Dict[str, str]:
        headers: Dict[str, str] = {}
        origin = self.headers.get("Origin") or ""
        allowed = bool(re.match(r"^https?://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$", origin))
        if allowed:
            headers["Access-Control-Allow-Origin"] = origin
            headers["Vary"] = "Origin"
            headers["Access-Control-Allow-Headers"] = "Content-Type, X-DeepSeek-Key"
            headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        return headers

    def _send(self, status: int, body: bytes, content_type: str, extra_headers: Optional[Dict[str, str]] = None,
              cache: str = "no-store") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for key, value in self._cors_headers().items():
            self.send_header(key, value)
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _send_json(self, status: int, payload: Any) -> None:
        self._send(status, _json_bytes(payload), JSON_MIME)

    def _send_error_json(self, status: int, code: str, message: str,
                         next_steps: Optional[List[str]] = None,
                         details: Optional[Dict[str, Any]] = None) -> None:
        # 错误信息统一脱敏：不向前端泄漏本机/临时绝对路径
        safe_message = skill_bridge._sanitize_paths(message)
        safe_steps = [skill_bridge._sanitize_paths(step) for step in (next_steps or [])]
        safe_details = skill_bridge._sanitize_obj(details) if details else None
        self._send_json(status, _error_payload(code, safe_message, safe_steps, safe_details))

    # ---- 请求体 ----
    def _read_body(self, limit: int) -> bytes:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ApiError("BAD_LENGTH", "Content-Length 非法", http_status=400)
        if length < 0:
            raise ApiError("BAD_LENGTH", "Content-Length 非法", http_status=400)
        if length > limit:
            raise ApiError("PAYLOAD_TOO_LARGE", f"请求体过大（{length} 字节 > 上限 {limit} 字节）",
                           next_steps=[f"控制在 {limit // (1024 * 1024)}MB 以内", "视频请压缩后重试"],
                           http_status=413)
        chunks = []
        remaining = length
        while remaining > 0:
            chunk = self.rfile.read(min(1024 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def _read_json_body(self) -> Dict[str, Any]:
        limit = int(float(paths.cfg("server.max_json_mb", 4)) * 1024 * 1024)
        raw = self._read_body(limit)
        if not raw:
            return {}
        try:
            parsed = json.loads(raw.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ApiError("INVALID_JSON", f"请求 JSON 解析失败：{exc}",
                           next_steps=["确认 Content-Type: application/json", "检查逗号/引号"],
                           http_status=400)
        if not isinstance(parsed, dict):
            raise ApiError("INVALID_JSON", "请求 JSON 顶层必须是对象", http_status=400)
        return parsed

    # ---- 路由 ----
    def do_OPTIONS(self) -> None:  # noqa: N802
        headers = self._cors_headers()
        self.send_response(204)
        for key, value in headers.items():
            self.send_header(key, value)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_HEAD(self) -> None:  # noqa: N802
        self.do_GET()

    def do_GET(self) -> None:  # noqa: N802
        try:
            self._handle_get()
        except ApiError as exc:
            self._send_error_json(exc.http_status, exc.code, exc.message, exc.next_steps, exc.details)
        except SkillBridgeError as exc:
            self._send_error_json(exc.http_status, exc.code, exc.message, exc.next_steps, exc.details)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:  # pragma: no cover - 兜底
            traceback.print_exc()
            self._send_error_json(500, "INTERNAL_ERROR", f"服务器内部错误：{exc}",
                                  ["查看服务端终端日志", "稍后重试"])

    def do_POST(self) -> None:  # noqa: N802
        try:
            self._handle_post()
        except ApiError as exc:
            self._send_error_json(exc.http_status, exc.code, exc.message, exc.next_steps, exc.details)
        except SkillBridgeError as exc:
            self._send_error_json(exc.http_status, exc.code, exc.message, exc.next_steps, exc.details)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:  # pragma: no cover - 兜底
            traceback.print_exc()
            self._send_error_json(500, "INTERNAL_ERROR", f"服务器内部错误：{exc}",
                                  ["查看服务端终端日志", "稍后重试"])

    def do_DELETE(self) -> None:  # noqa: N802
        try:
            parsed = urlparse(self.path)
            if self._dispatch_plugin("DELETE", parsed.path, parse_qs(parsed.query)):
                return
            if parsed.path.startswith("/api/"):
                raise ApiError("NOT_FOUND", f"未知接口：{parsed.path}",
                               next_steps=["GET /api/health 查看服务状态"], http_status=404)
            raise ApiError("METHOD_NOT_ALLOWED", "静态资源不支持 DELETE", http_status=405)
        except ApiError as exc:
            self._send_error_json(exc.http_status, exc.code, exc.message, exc.next_steps, exc.details)
        except SkillBridgeError as exc:
            self._send_error_json(exc.http_status, exc.code, exc.message, exc.next_steps, exc.details)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:  # pragma: no cover
            traceback.print_exc()
            self._send_error_json(500, "INTERNAL_ERROR", f"服务器内部错误：{exc}", ["稍后重试"])

    def do_PUT(self) -> None:  # noqa: N802
        self._method_not_allowed("PUT")

    def do_PATCH(self) -> None:  # noqa: N802
        self._method_not_allowed("PATCH")

    def _method_not_allowed(self, method: str) -> None:
        self._send_error_json(405, "METHOD_NOT_ALLOWED", f"不支持 {method} 方法",
                              ["本项目只支持 GET / POST / DELETE",
                               "POST /api/projects/{id}/rename 可替代 PATCH 做重命名"],
                              details={"method": method})

    def _dispatch_plugin(self, method: str, route: str, query: Dict[str, List[str]]) -> bool:
        """分发到可选功能模块（core.projects / core.jobs）注册的路由。"""
        matched = PLUGIN_ROUTER.match(method, route)
        if matched is not None:
            params, handler_fn, _pattern = matched
            request = Request(self, method, route, params, query)
            try:
                result = handler_fn(request)
            except (ApiError, SkillBridgeError):
                raise
            except (BrokenPipeError, ConnectionResetError):
                return True
            except Exception as exc:  # 工作区模块内部异常 → 统一错误
                traceback.print_exc()
                raise ApiError("WORKSPACE_ERROR", f"项目工作区接口执行失败：{exc}",
                               ["查看服务端终端日志", "检查 userdata 目录权限", "稍后重试"],
                               http_status=500)
            if result is None:
                return True
            if isinstance(result, Response):
                self._send(result.status, result.body, result.content_type,
                           extra_headers=result.headers, cache="no-cache")
                return True
            if isinstance(result, tuple) and len(result) == 2:
                status, payload = result
                try:
                    self._send_json(int(status), payload)
                except (TypeError, ValueError):
                    self._send_json(500, _error_payload("BAD_PLUGIN_RESPONSE", "工作区接口返回格式错误"))
                return True
            self._send_json(200, result)
            return True
        # 兼容旧契约：模块级 handle_request(handler, route, query) -> bool
        for legacy in LEGACY_HANDLERS:
            try:
                if legacy(self, route, query):
                    return True
            except (ApiError, SkillBridgeError):
                raise
            except Exception as exc:  # pragma: no cover
                traceback.print_exc()
                raise ApiError("WORKSPACE_ERROR", f"项目工作区接口执行失败：{exc}", http_status=500)
        return False

    def _handle_get(self) -> None:
        parsed = urlparse(self.path)
        route = parsed.path
        query = parse_qs(parsed.query)
        # 可选功能模块（projects/jobs/customer_api）优先匹配自己的 /api 路由
        if route.startswith("/api/") and self._dispatch_plugin("GET", route, query):
            return
        # 双模式：客户模式不返回内部案例库/模型/skill 元数据（provider=1 或 token 才可）
        if route.startswith(INTERNAL_ROUTE_PREFIXES) and not provider_allowed(self, query):
            raise ApiError("PROVIDER_ONLY", "该功能仅服务商模式可用（客户版不展示内部案例库/模型/skill）",
                           next_steps=["服务商模式使用 ?provider=1", "或携带 X-Provider-Token（本地配置）"],
                           http_status=403)
        if route == "/api/health":
            info = data_store.health()
            narrate_fn = _narrate_callable()
            caps = plugin_capabilities()
            caps.update({
                "analyze": True,
                "indicators": True,
                "chat": True,
                "narrate": True,                       # 总有模板兜底
                "narrate_module": narrate_fn is not None,
                "deepseek": (paths.CORE_DIR / "deepseek.py").is_file(),
                "decompose": paths.ffmpeg_available(),
                "video_range": True,
                "userdata": True,
            })
            customer_module = PLUGIN_MODULES.get("customer_api")
            if customer_module is not None:
                try:
                    customer_caps = customer_module.capabilities()
                    for key in ("survey", "survey_schema_delivered", "survey_source", "script",
                                "script_engine", "products", "products_count", "brief", "brief_bridge"):
                        if key in customer_caps:
                            caps[key] = customer_caps[key]
                except Exception:
                    pass
            else:
                caps.update({"survey": False, "script": False, "products": False, "brief": False})
            diagnosis_module = PLUGIN_MODULES.get("diagnosis")
            if diagnosis_module is not None:
                try:
                    caps.update(diagnosis_module.capabilities())
                except Exception:
                    pass
            else:
                caps.update({"diagnosis": False, "compare": False, "chat_context": False})
            index_module = PLUGIN_MODULES.get("material_index")
            if index_module is not None:
                try:
                    caps.update(index_module.capabilities())
                except Exception:
                    pass
            else:
                caps.update({"material_index": False, "diagnosis_overview": False, "asr": {"available": False}})
            deepseek_module = PLUGIN_MODULES.get("deepseek_models")
            if deepseek_module is not None:
                try:
                    caps.update(deepseek_module.capabilities())
                except Exception:
                    pass
            else:
                caps.update({"deepseek_models": False, "deepseek_test": False,
                             "deepseek_default_model": "deepseek-flash"})
            caps["videos"] = caps.get("projects", False)
            caps["mode"] = _cfg_mode()
            caps["provider_enabled"] = bool(paths.cfg("provider.enabled", True))
            info["capabilities"] = caps
            info["mode"] = _cfg_mode()
            info["provider_enabled"] = bool(paths.cfg("provider.enabled", True))
            info["workspace_ready"] = caps["projects"]
            info["narrate_ready"] = True
            payload = _ok_payload(info)
            payload.update(info)  # 顶层兼容：status/version/skill_version/deepseek_enabled
            return self._send_json(200, payload)
        if route == "/api/model":
            model = data_store.model_summary()
            payload = _ok_payload(model)
            for key in ("version", "model_id", "status", "dimensions", "weights", "thresholds",
                        "tiers", "class_matrix", "class_matrix_rows", "class_framework",
                        "caveats", "metric_scope", "validation", "valid_n", "sensitivity",
                        "caliber_notes"):
                if key in model:
                    payload[key] = model[key]
            return self._send_json(200, payload)
        if route == "/api/samples":
            listed = data_store.list_samples()
            rows = listed.get("samples") if isinstance(listed, dict) else listed
            diagnosis_module = PLUGIN_MODULES.get("diagnosis")
            if isinstance(rows, list) and diagnosis_module is not None:
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    media_url = diagnosis_module.sample_video_url(row.get("id") or row.get("fid"))
                    if media_url:
                        row["sample_video_url"] = media_url
            return self._send_json(200, _ok_payload(listed, total=listed.get("total")
                                                    if isinstance(listed, dict) else len(rows or [])))
        if route == "/api/skill":
            meta = data_store.skill_meta()
            return self._send_json(200, _ok_payload(meta, version=meta.get("version"),
                                                    skill_version=paths.skill_version()))
        if route.startswith("/api/samples/"):
            rest = route[len("/api/samples/"):].strip("/")
            if rest.endswith("/report"):
                fid = unquote(rest[: -len("/report")]).strip("/")
                report = data_store.sample_report(fid)
                if report is None:
                    raise ApiError("SAMPLE_NOT_FOUND", f"案例报告不存在：{fid}",
                                   next_steps=["GET /api/samples 查看可用案例"], http_status=404)
                return self._send(200, (report.get("html") or "").encode("utf-8"), HTML_MIME)
            fid = unquote(rest)
            detail = data_store.get_sample_detail(fid)
            if detail is None:
                raise ApiError("SAMPLE_NOT_FOUND", f"案例不存在：{fid}",
                               next_steps=["GET /api/samples 查看 54 条案例 id"], http_status=404)
            return self._send_json(200, _ok_payload(detail))
        if route.startswith("/api/decompose/"):
            rest = route[len("/api/decompose/"):].strip("/")
            parts = [unquote(part) for part in rest.split("/") if part]
            if len(parts) == 3 and parts[1] == "frames":
                frames_dir = skill_bridge.decompose_frames_dir(parts[0])
                if frames_dir is None:
                    raise ApiError("JOB_NOT_FOUND", "拆解任务不存在或已过期（默认保留 2 小时）",
                                   next_steps=["重新上传视频拆解"], http_status=404)
                frame_path = paths.safe_join(frames_dir, parts[2])
                if frame_path is None or not frame_path.is_file():
                    raise ApiError("FRAME_NOT_FOUND", "关键帧不存在", http_status=404)
                return self._send_file(frame_path)
            if len(parts) == 1:
                cached = skill_bridge.get_decompose_job(parts[0])
                if cached is None:
                    raise ApiError("JOB_NOT_FOUND", "拆解任务不存在或已过期（默认保留 2 小时）",
                                   next_steps=["重新上传视频拆解"], http_status=404)
                return self._send_json(200, cached)
            raise ApiError("NOT_FOUND", f"未知接口：{route}", http_status=404)
        if route.startswith("/api/"):
            raise ApiError("NOT_FOUND", f"未知接口：{route}",
                           next_steps=["GET /api/health 查看服务状态", "见 README API 契约"], http_status=404)
        # 静态资源：/data/assets → product/data/assets；其余 → app/web
        if route.startswith("/data/assets/"):
            rel = route[len("/data/assets/"):]
            target = paths.safe_join(paths.DATA_ASSETS_DIR, rel)
            if target is not None and target.is_file():
                return self._send_file(target)
            raise ApiError("NOT_FOUND", "静态资源不存在", http_status=404)
        if route in ("", "/"):
            return self._serve_index()
        target = paths.safe_join(paths.WEB_DIR, route.lstrip("/"))
        if target is not None and target.is_file():
            return self._send_file(target)
        if "." not in Path(route).name and not route.startswith("/api"):
            # SPA 路由回退到 index.html
            return self._serve_index()
        raise ApiError("NOT_FOUND", "静态资源不存在", http_status=404)

    def _serve_index(self) -> None:
        index = paths.WEB_DIR / "index.html"
        if index.is_file():
            return self._send_file(index)
        return self._send(200, FALLBACK_INDEX.encode("utf-8"), HTML_MIME)

    def _send_file(self, path: Path) -> None:
        """静态文件服务：支持 HEAD 与 HTTP Range（视频 seek 需要 206 分片响应）。"""
        suffix = path.suffix.lower()
        content_type = STATIC_MIME.get(suffix) or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        try:
            size = path.stat().st_size
        except OSError:
            raise ApiError("READ_FAILED", f"文件读取失败：{path.name}", http_status=500)
        range_header = (self.headers.get("Range") or "").strip()
        if range_header:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header)
            if not match or (not match.group(1) and not match.group(2)):
                return self._send_range_unsatisfiable(size)
            if match.group(1):
                start = int(match.group(1))
                end = int(match.group(2)) if match.group(2) else size - 1
            else:  # suffix range: bytes=-N（最后 N 字节）
                length_suffix = int(match.group(2))
                start = max(0, size - length_suffix)
                end = size - 1
            if start >= size or start > end:
                return self._send_range_unsatisfiable(size)
            end = min(end, size - 1)
            length = end - start + 1
            self.send_response(206)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            for key, value in self._cors_headers().items():
                self.send_header(key, value)
            self.end_headers()
            if self.command == "HEAD":
                return
            try:
                with open(path, "rb") as handle:
                    handle.seek(start)
                    remaining = length
                    while remaining > 0:
                        chunk = handle.read(min(1024 * 1024, remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return
        # 无 Range：整文件 200（HEAD 只发头）
        try:
            body = path.read_bytes()
        except OSError:
            raise ApiError("READ_FAILED", f"文件读取失败：{path.name}", http_status=500)
        self._send(200, body, content_type, cache="no-cache",
                   extra_headers={"Accept-Ranges": "bytes"})

    def _send_range_unsatisfiable(self, size: int) -> None:
        self._send(416, b"", "text/plain; charset=utf-8", cache="no-store",
                   extra_headers={"Content-Range": f"bytes */{size}", "Accept-Ranges": "bytes"})

    def _handle_post(self) -> None:
        parsed = urlparse(self.path)
        route = parsed.path
        query = parse_qs(parsed.query)
        if route.startswith("/api/") and self._dispatch_plugin("POST", route, query):
            return
        if route == "/api/analyze":
            body = self._read_json_body()
            request = body.get("input") if isinstance(body.get("input"), dict) else body
            if not isinstance(request, dict):
                raise ApiError("INVALID_INPUT", "analyze 请求体必须是对象", http_status=400)
            merged = dict(body.get("input") or {})
            merged.update({k: v for k, v in body.items() if k != "input"})
            if not merged:
                # 客户模式空态不视为错误：返回 200 + 明确引导，避免前端首屏加载报错噪音
                if not provider_allowed(self, query):
                    return self._send_json(200, {
                        "ok": True, "data": None, "code": "EMPTY_INPUT",
                        "message": "暂无待分析内容：上传视频、粘贴带时间轴文案，或选择内置样例",
                        "next_steps": ["在「我的视频」上传视频后诊断",
                                       "或 POST {\"sample_id\": \"43\"} 分析内置样例"],
                        "customer_empty": True,
                    })
                raise ApiError("EMPTY_INPUT", "analyze 请求为空：至少提供 transcript 或 visual",
                               next_steps=["POST {\"transcript\": \"[00:00] 文案…\", \"visual\": {...}}",
                                           "或 {\"sample_id\": \"43\"} 分析内置样例"],
                               http_status=400)
            analysis = skill_bridge.analyze(merged)
            if not provider_allowed(self, query):
                return self._send_json(200, {"ok": True, "data": sanitize_for_customer(analysis.get("data")),
                                             "customer_filtered": True})
            return self._send_json(200, analysis)
        if route == "/api/indicators":
            body = self._read_json_body()
            request = body.get("input") if isinstance(body.get("input"), dict) else body
            indicators_result = skill_bridge.indicators(request)
            if not provider_allowed(self, query):
                return self._send_json(200, {"ok": True,
                                             "data": sanitize_for_customer(indicators_result.get("data")),
                                             "customer_filtered": True})
            return self._send_json(200, indicators_result)
        if route == "/api/decompose":
            return self._handle_decompose(query)
        if route == "/api/chat":
            return self._handle_chat()
        if route == "/api/narrate":
            return self._handle_narrate()
        if route.startswith("/api/"):
            raise ApiError("NOT_FOUND", f"未知接口：{route}", http_status=404)
        raise ApiError("METHOD_NOT_ALLOWED", f"不支持 POST 静态路径：{route}", http_status=405)

    def _handle_narrate(self) -> None:
        """/api/narrate：结构化分析 → 通俗诊断叙述/建议文案/改写草稿。

        调用顺序：core.narrate.narrate → core.deepseek.narrate → 本地模板（永远可用）。
        API Key 仅透传（X-DeepSeek-Key 头或 body.api_key），不落盘不打印。
        """
        body = self._read_json_body()
        analysis = body.get("analysis")
        if not isinstance(analysis, dict) or not analysis:
            if not provider_allowed(self, parse_qs(urlparse(self.path).query)):
                return self._send_json(200, {
                    "ok": True, "data": None, "code": "MISSING_ANALYSIS",
                    "message": "还没有可叙述的分析结果：先完成一次视频诊断",
                    "next_steps": ["POST /api/analyze 或 POST /api/diagnosis 后再调用 narrate"],
                    "customer_empty": True,
                })
            raise ApiError("MISSING_ANALYSIS", "narrate 需要 analysis 对象（/api/analyze 返回的 data）",
                           next_steps=["POST {\"analysis\": <data>, \"language\": \"zh\", \"style\": \"seller\"}",
                                       "先调用 POST /api/analyze 拿到结构化结果"],
                           http_status=400)
        language = str(body.get("language") or "zh")
        style = str(body.get("style") or "seller")
        api_key = self.headers.get("X-DeepSeek-Key") or body.get("api_key") or os.environ.get("DEEPSEEK_API_KEY")
        model = body.get("model") or os.environ.get("DEEPSEEK_MODEL") or None
        base_url = body.get("base_url") or None
        narrate_fn = _narrate_callable()
        result: Optional[Dict[str, Any]] = None
        failure: Optional[Dict[str, Any]] = None
        if narrate_fn is not None:
            attempts = [
                {"analysis": analysis, "language": language, "style": style,
                 "api_key": api_key, "model": model, "base_url": base_url},
                {"analysis": analysis, "language": language, "style": style},
                {"analysis": analysis},
            ]
            for kwargs in attempts:
                try:
                    result = narrate_fn(**kwargs)
                    break
                except TypeError:
                    continue
                except Exception as exc:  # AI 模块异常 → 模板兜底
                    failure = {"code": "NARRATE_ERROR", "message": str(exc)}
                    break
        if isinstance(result, dict) and result.get("ok") is False:
            failure = {"code": result.get("code") or "NARRATE_FAILED",
                       "message": result.get("message") or "narrate 调用失败"}
            result = None
        if result is None:
            result = _template_narrate(analysis, language, style)
            if failure:
                result["degraded_from"] = failure.get("code")
                result["degraded_reason"] = failure.get("message")
                result["data"]["disclaimer"] = (
                    "DeepSeek 叙述暂不可用，已降级为本地模板；" + str(result["data"]["disclaimer"])
                )
        elif isinstance(result, dict) and "data" not in result:
            mode = str(result.get("mode") or "offline")
            result = {"ok": bool(result.get("ok", True)), "mode": mode, "data": result}
        result.setdefault("mode", "offline")
        result.setdefault("generated_by", "template" if result.get("mode") == "offline" else "deepseek")
        self._send_json(200, result)

    def _handle_chat(self) -> None:
        body = self._read_json_body()
        messages = body.get("messages")
        raw_messages: List[Dict[str, Any]] = []
        if isinstance(messages, list):
            for message in messages[-30:]:
                if not isinstance(message, dict):
                    continue
                role = str(message.get("role") or "user")
                content = message.get("content")
                if content is None:
                    continue
                raw_messages.append({"role": role, "content": str(content)[:20000]})
        message = str(body.get("message") or "").strip()
        if not message and raw_messages:
            for item in reversed(raw_messages):
                if item["role"] == "user":
                    message = item["content"]
                    break
        if not message:
            raise ApiError("MISSING_MESSAGES", "chat 需要 message 或 messages 数组（[{role,content}]）",
                           next_steps=["示例：{\"message\":\"这条视频为什么没把人带进直播间？\","
                                       "\"video_id\":\"v...\"}"],
                           http_status=400)
        api_key = self.headers.get("X-DeepSeek-Key") or body.get("api_key") or os.environ.get("DEEPSEEK_API_KEY")
        model = body.get("model") or os.environ.get("DEEPSEEK_MODEL") or None
        base_url = body.get("base_url") or None
        provider_mode = provider_allowed(self, parse_qs(urlparse(self.path).query)) or bool(body.get("provider"))
        chat_mode = "provider" if provider_mode else "customer"
        diagnosis_module = PLUGIN_MODULES.get("diagnosis")
        video_id = body.get("video_id")
        diagnosis_id = body.get("diagnosis_id")
        context: Dict[str, Any] = {}
        if isinstance(body.get("context"), dict):
            context.update(body["context"])
        if diagnosis_module is not None and (video_id or diagnosis_id):
            try:
                built = diagnosis_module.build_context(video_id=video_id, diagnosis_id=diagnosis_id)
                context = {**built, **context}
                video_id = video_id or (built.get("video") or {}).get("video_id")
            except ApiError:
                raise
            except Exception:
                traceback.print_exc()
        elif diagnosis_module is not None and isinstance(body.get("context"), dict):
            context = body["context"]
        preset = body.get("preset") or (context.get("preset") if isinstance(context, dict) else None)
        history = body.get("history") if isinstance(body.get("history"), list) else None
        if history is None and raw_messages:
            history = raw_messages[:-1] if raw_messages[-1]["content"] == message else raw_messages
        if diagnosis_module is not None:
            result = diagnosis_module.chat_reply(
                message, context=context, preset=preset, mode=chat_mode,
                api_key=api_key, model=model, base_url=base_url,
                history=history if isinstance(history, list) else None)
            if isinstance(result, dict):
                result.setdefault("ok", True)
                result.setdefault("chat_mode", chat_mode)
                if chat_mode != "provider":
                    try:
                        cleaner = getattr(diagnosis_module, "sanitize_chat_customer", None)
                        if callable(cleaner):
                            result = cleaner(result)
                    except Exception:
                        pass
                try:
                    diagnosis_module.save_chat(video_id, [{"role": "user", "content": message}], diagnosis_id)
                except Exception:
                    pass
                return self._send_json(200, result)
        cleaned = raw_messages or [{"role": "user", "content": message}]
        try:
            from core import deepseek  # type: ignore
        except Exception:
            return self._send_json(200, _offline_placeholder_chat(cleaned))
        try:
            result = deepseek.chat(cleaned, api_key=api_key, model=model, base_url=base_url, mode=chat_mode)
        except TypeError:
            try:
                result = deepseek.chat(cleaned, api_key=api_key, model=model, base_url=base_url)
            except TypeError:
                # 兼容早期三参数接口 chat(messages, api_key, model)
                result = deepseek.chat(cleaned, api_key, model)
        except Exception as exc:  # deepseek 模块自身应不抛异常，这里只做兜底
            result = {"ok": False, "mode": "deepseek", "code": "CHAT_ERROR",
                      "message": f"DeepSeek 调用失败：{exc}",
                      "next_steps": ["检查 API Key / Base URL / 网络", "或清空 Key 使用离线模式"]}
        if isinstance(result, dict):
            result.setdefault("chat_mode", chat_mode)
        if not isinstance(result, dict):
            result = {"ok": False, "mode": "offline", "code": "BAD_RESPONSE",
                      "message": "AI 模块返回格式异常", "next_steps": ["使用离线模式或重启服务"]}
        result.setdefault("mode", "offline")
        if chat_mode != "provider":
            try:
                diagnosis_module = PLUGIN_MODULES.get("diagnosis")
                cleaner = getattr(diagnosis_module, "sanitize_chat_customer", None) if diagnosis_module else None
                if callable(cleaner):
                    result = cleaner(result)
            except Exception:
                pass
        self._send_json(200, result)

    def _handle_decompose(self, query: Dict[str, List[str]]) -> None:
        if not paths.ffmpeg_available():
            raise SkillBridgeError(
                "FFMPEG_NOT_FOUND", "未检测到 ffmpeg，无法拆解视频",
                next_steps=["安装 ffmpeg 并加入 PATH，或在 config/product.json 填 \"ffmpeg\": \"<path>\"",
                            "设置环境变量 FFMPEG_PATH",
                            "或跳过拆解：直接粘贴带时间轴的口播文案 + 画面特征分析"],
                http_status=503,
            )
        content_type = (self.headers.get("Content-Type") or "").lower()
        max_upload = int(float(paths.cfg("server.max_upload_mb", 300)) * 1024 * 1024)
        filename: Optional[str] = None
        upload_dir: Optional[Path] = None
        fields: Dict[str, str] = {}
        # 时间轴文案来源优先级：query transcript → multipart 文本字段 transcript → 请求头（少见）
        transcript_text: Optional[str] = (query.get("transcript") or [None])[0] or None
        try:
            if "multipart/form-data" in content_type:
                limit = min(max_upload, 100 * 1024 * 1024)
                body = self._read_body(limit)
                filename, content, fields = _parse_multipart(content_type, body)
                if not transcript_text:
                    transcript_text = fields.get("transcript") or fields.get("transcript_text")
                upload_dir = paths.new_job_dir("uploads")
                video_path = upload_dir / paths.safe_filename(filename or "upload.mp4")
                video_path.write_bytes(content)
            else:
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    raise ApiError("BAD_LENGTH", "Content-Length 非法", http_status=400)
                if length <= 0:
                    raise ApiError("EMPTY_UPLOAD", "未收到视频数据",
                                   next_steps=["POST 二进制 body（Content-Type: application/octet-stream）",
                                               "带 ?filename=视频名.mp4",
                                               "如需四阶段对齐，再带 &transcript=<urlencoded 时间轴文案>"],
                                   http_status=400)
                if length > max_upload:
                    raise ApiError("PAYLOAD_TOO_LARGE", f"视频过大（>{max_upload // (1024 * 1024)}MB）",
                                   next_steps=["压缩视频后重试", "或只上传关键帧目录"],
                                   http_status=413)
                filename = (query.get("filename") or [None])[0] or self.headers.get("X-Filename")
                upload_dir = paths.new_job_dir("uploads")
                video_path = upload_dir / paths.safe_filename(filename or "upload.mp4")
                remaining = length
                with open(video_path, "wb") as handle:
                    while remaining > 0:
                        chunk = self.rfile.read(min(1024 * 1024, remaining))
                        if not chunk:
                            break
                        handle.write(chunk)
                        remaining -= len(chunk)
                if video_path.stat().st_size == 0:
                    raise ApiError("EMPTY_UPLOAD", "上传文件为空", http_status=400)
            result = skill_bridge.decompose(str(video_path), transcript_text=transcript_text,
                                            video_id=query.get("video_id", [None])[0],
                                            filename=filename)
            return self._send_json(200, result)
        finally:
            # 原始 mp4 处理完即清理（关键帧/job 结果保留在缓存目录）
            if upload_dir is not None:
                paths.remove_tree(upload_dir)


# ---------------------------------------------------------------------------
# 服务器启动
# ---------------------------------------------------------------------------
class StudioServer(ThreadingHTTPServer):
    daemon_threads = True
    # Windows 上 SO_REUSEADDR 会让两个进程同时监听同一端口（幽灵服务/旧代码响应），
    # 这里 Windows 用独占绑定，非 Windows 保持 reuse 以便优雅重启。
    allow_reuse_address = os.name != "nt"

    def server_bind(self) -> None:
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            try:
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            except OSError:  # pragma: no cover - 个别系统不支持时退回默认
                pass
        super().server_bind()


def _port_available(host: str, port: int) -> bool:
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        probe.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        probe.close()


def create_server(host: str, port: int, retries: int = 10) -> Tuple[StudioServer, int]:
    errors = []
    for offset in range(max(1, retries + 1)):
        candidate = port + offset
        try:
            return StudioServer((host, candidate), Handler), candidate
        except OSError as exc:
            errors.append(f"{candidate}: {exc}")
            continue
    raise SystemExit("无法绑定端口（已尝试 %s）：%s" % (", ".join(str(port + i) for i in range(retries + 1)),
                                                     "; ".join(errors)))


def _print_banner(port: int) -> None:
    frozen = data_store.frozen_metrics()
    samples = data_store.list_samples()
    skill_py = paths.resolve_skill_python()
    lines = [
        "",
        "  ┌──────────────────────────────────────────────────────────────┐",
        "  │  LIVEFLOW Quant Studio · 导流短视频量化工作台（本地全栈）     │",
        "  └──────────────────────────────────────────────────────────────┘",
        f"  服务地址   http://127.0.0.1:{port}",
        f"  版本       v{paths.app_version()}  |  skill {paths.skill_version()}（内置 app/skill）",
        f"  内置数据   {samples.get('total')} 条案例（{samples.get('data_source')}）",
        f"  模型       DEI v{frozen.get('model_version')}  ·  valid {frozen.get('dei_valid')}  ·  E pairwise {frozen.get('e_pairwise')}",
        f"  ffmpeg     {paths.resolve_ffmpeg() or '未检测到（视频拆解不可用，其余功能不受影响）'}",
        f"  skill Py   {skill_py.get('python')}（numpy/Pillow: {'有' if skill_py.get('numpy_pillow') else '无'}）",
        f"  DeepSeek   {'适配模块已安装（未配置 Key 时自动离线规则模式）' if (paths.CORE_DIR / 'deepseek.py').is_file() else '适配模块未安装（/api/chat 使用内置离线兜底）'}",
        f"  项目工作区 {'已就绪（userdata/projects）' if 'projects' in PLUGIN_MODULES else '未安装（/api/projects 返回 FEATURE_NOT_AVAILABLE）'}"
        f"  |  批量任务 {'已就绪' if 'jobs' in PLUGIN_MODULES else '未安装'}",
        "",
        "  Ctrl+C 停止服务",
        "",
    ]
    print("\n".join(lines), flush=True)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="LIVEFLOW Quant Studio 本地全栈服务（stdlib）")
    parser.add_argument("--host", default=paths.cfg("server.host", "127.0.0.1"), help="监听地址（默认 127.0.0.1）")
    parser.add_argument("--port", type=int, default=int(paths.cfg("server.port", 8787)), help="端口（默认 8787，占用自动 +1）")
    parser.add_argument("--open", action="store_true", default=bool(paths.cfg("server.open_browser", True)),
                        help="启动后自动打开浏览器")
    parser.add_argument("--no-open", dest="open", action="store_false", help="不自动打开浏览器")
    parser.add_argument("--check", action="store_true", help="只检查内置资源/数据/依赖并退出（供 CI/QA）")
    parser.add_argument("--clean-userdata", action="store_true", help="清空 userdata/（项目工作区数据），供交付前清理")
    parser.add_argument("--version", action="store_true", help="打印版本并退出")
    args = parser.parse_args(argv)

    load_plugins()
    try:
        paths.ensure_userdata()
    except OSError:
        pass

    if args.version:
        print(f"LIVEFLOW Quant Studio v{paths.app_version()} (skill {paths.skill_version()})")
        return 0
    if args.clean_userdata:
        removed = 0
        for base in (paths.userdata_projects_dir(), paths.userdata_jobs_dir()):
            if base.is_dir():
                for child in base.iterdir():
                    paths.remove_tree(child)
                    removed += 1
        print(f"[LIVEFLOW] 已清理 userdata 条目 {removed} 个（{paths.userdata_stats()}）")
        return 0
    if args.check:
        problems = []
        if not paths.skill_available():
            problems.append("app/skill/scripts/pipeline.py 缺失")
        if not (paths.SKILL_DIR / "VERSION").is_file():
            problems.append("app/skill/VERSION 缺失")
        samples = data_store.list_samples()
        if not samples.get("samples"):
            problems.append("案例数据为空")
        skill_py = paths.resolve_skill_python()
        print(json.dumps({
            "ok": not problems,
            "app_version": paths.app_version(),
            "skill_version": paths.skill_version(),
            "skill_available": paths.skill_available(),
            "samples_total": samples.get("total"),
            "data_source": samples.get("data_source"),
            "ffmpeg": bool(paths.resolve_ffmpeg()),
            "skill_python": {"name": os.path.basename(str(skill_py.get("python")) or ""),
                             "numpy_pillow": bool(skill_py.get("numpy_pillow"))},
            "capabilities": {**plugin_capabilities(),
                             "narrate": True, "narrate_module": _narrate_callable() is not None,
                             "deepseek": (paths.CORE_DIR / "deepseek.py").is_file()},
            "userdata": paths.userdata_stats(),
            "problems": problems,
        }, ensure_ascii=False, indent=2, default=str))
        return 1 if problems else 0

    retries = int(paths.cfg("server.port_retries", 10))
    server, port = create_server(args.host, args.port, retries=retries)
    if port != args.port:
        print(f"[LIVEFLOW] 端口 {args.port} 被占用，已自动切换为 {port}", flush=True)
    _print_banner(port)
    url = f"http://{'127.0.0.1' if args.host in ('0.0.0.0', '', None) else args.host}:{port}"
    if args.open:
        def _open() -> None:
            time.sleep(0.6)
            try:
                webbrowser.open(url)
            except Exception:
                pass
        threading.Thread(target=_open, daemon=True).start()
    stop_event = threading.Event()

    def _shutdown(signum: int, frame: Any) -> None:  # noqa: ARG001
        if stop_event.is_set():
            return
        stop_event.set()
        print("\n[LIVEFLOW] 正在停止服务…", flush=True)
        threading.Thread(target=server.shutdown, daemon=True).start()

    for sig_name in ("SIGINT", "SIGTERM"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                signal.signal(sig, _shutdown)
            except (OSError, ValueError):
                pass
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            server.server_close()
        except OSError:
            pass
        removed = paths.cleanup_runtime(max_age_s=0)
        print(f"[LIVEFLOW] 已退出（清理临时任务 {removed} 个）", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

