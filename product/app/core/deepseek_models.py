# -*- coding: utf-8 -*-
"""R8：DeepSeek 模型列表与连通性测试 API。

- GET /api/deepseek/models：有 Key 时请求官方 /models；无 Key 返回内置推荐；
- POST /api/deepseek/test：最小 chat 请求，返回 ok/model/latency_ms/reply/error/next_steps。
Key 仅从请求头 X-DeepSeek-Key 或 body.api_key 读取，仅内存使用，不落盘/不日志。
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from typing import Any, Dict, List, Optional

from . import paths

BUILTIN_MODELS: List[Dict[str, Any]] = [
    {"id": "deepseek-flash", "name": "DeepSeek-V4.1-Flash", "context": "128K",
     "effort": "fast", "default": True, "recommended": True,
     "description": "默认模型：响应快、成本低，适合短视频诊断/建议/对话"},
    {"id": "deepseek-v4-pro", "name": "DeepSeek-V4-Pro", "context": "128K",
     "effort": "pro", "default": False, "recommended": True,
     "description": "更强的推理与写作，适合深度建议/长文改写"},
    {"id": "deepseek-chat", "name": "DeepSeek-Chat（兼容）", "context": "128K",
     "effort": "fast", "default": False, "recommended": False,
     "description": "旧模型名，兼容保留"},
    {"id": "deepseek-reasoner", "name": "DeepSeek-Reasoner（兼容）", "context": "128K",
     "effort": "reasoning", "default": False, "recommended": False,
     "description": "旧推理模型名，兼容保留（返回 reasoning_content）"},
]
DEFAULT_MODEL = "deepseek-flash"
MODEL_NAMES = {item["id"]: item["name"] for item in BUILTIN_MODELS}
MODEL_CONTEXT = {item["id"]: item["context"] for item in BUILTIN_MODELS}
MODEL_EFFORT = {item["id"]: item["effort"] for item in BUILTIN_MODELS}


def _base_url() -> str:
    return str(paths.cfg("deepseek.base_url", "https://api.deepseek.com")
               or "https://api.deepseek.com").rstrip("/")


def _timeout() -> float:
    try:
        return float(paths.cfg("deepseek.timeout_s", 60) or 60)
    except (TypeError, ValueError):
        return 60.0


def _api_key(req: Any, body: Optional[Dict[str, Any]] = None) -> Optional[str]:
    headers = getattr(req, "headers", None) or {}
    key = str(headers.get("X-DeepSeek-Key") or "").strip()
    if not key and isinstance(body, dict):
        key = str(body.get("api_key") or "").strip()
    if not key:
        key = str(paths.cfg("deepseek.api_key", "") or "").strip()
    if not key:
        key = str(os.environ.get("DEEPSEEK_API_KEY") or "").strip()
    return key or None


def _official_models(api_key: str) -> Dict[str, Any]:
    url = _base_url() + "/models"
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {api_key}",
                                                   "Accept": "application/json"})
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=min(20.0, _timeout())) as response:
            payload = json.loads(response.read().decode("utf-8", "replace"))
    except Exception as exc:  # 401/网络/解析 → 回退内置列表并给出提示
        return {"ok": False, "error": str(exc)[:300], "latency_ms": int((time.time() - started) * 1000)}
    rows = payload.get("data") if isinstance(payload, dict) else None
    models: List[Dict[str, Any]] = []
    if isinstance(rows, list):
        for raw in rows:
            if isinstance(raw, dict) and raw.get("id"):
                model_id = str(raw.get("id"))
                models.append({
                    "id": model_id,
                    "name": MODEL_NAMES.get(model_id, model_id),
                    "context": MODEL_CONTEXT.get(model_id) or "128K",
                    "effort": MODEL_EFFORT.get(model_id) or ("reasoning" if "reason" in model_id else "fast"),
                    "default": model_id == DEFAULT_MODEL,
                    "recommended": model_id in ("deepseek-flash", "deepseek-v4-pro"),
                })
    return {"ok": bool(models), "models": models,
            "latency_ms": int((time.time() - started) * 1000)}


def list_models(api_key: Optional[str]) -> Dict[str, Any]:
    if api_key:
        official = _official_models(api_key)
        if official.get("ok"):
            return {"models": official["models"], "source": "official", "has_key": True,
                    "default": DEFAULT_MODEL, "latency_ms": official.get("latency_ms")}
        # 有 Key 但官方失败：返回内置推荐 + 错误提示（前端可展示）
        return {"models": BUILTIN_MODELS, "source": "builtin", "has_key": True,
                "default": DEFAULT_MODEL, "official_error": official.get("error"),
                "next_steps": ["检查 Key 是否有效/额度是否充足", "检查网络或 base_url",
                               "可先用内置推荐模型名继续"]}
    return {"models": BUILTIN_MODELS, "source": "builtin", "has_key": False,
            "default": DEFAULT_MODEL,
            "next_steps": ["在设置中填入 DeepSeek API Key 后点击「测试连接」"]}


def test_connection(api_key: Optional[str], model: Optional[str] = None,
                    base_url: Optional[str] = None) -> Dict[str, Any]:
    model = str(model or "").strip() or DEFAULT_MODEL
    if not api_key:
        return {"ok": False, "code": "MISSING_API_KEY", "model": model,
                "message": "未配置 DeepSeek API Key（仅内存使用，不会落盘）",
                "next_steps": ["在设置中填入 Key 后重试", "或继续使用离线基础评估"]}
    try:
        from . import deepseek  # type: ignore
    except Exception:
        return {"ok": False, "code": "DEEPSEEK_MODULE_MISSING", "model": model,
                "message": "AI 模块未安装", "next_steps": ["确认产品包完整"]}
    started = time.time()
    try:
        result = deepseek.chat([{"role": "user", "content": "只回复两个字母：OK"}],
                               api_key=api_key, model=model, base_url=base_url,
                               max_tool_rounds=0, tools=[])
    except TypeError:
        try:
            result = deepseek.chat([{"role": "user", "content": "只回复两个字母：OK"}],
                                   api_key=api_key, model=model, base_url=base_url)
        except Exception as exc:
            return {"ok": False, "code": "DEEPSEEK_CHAT_FAILED", "model": model,
                    "latency_ms": int((time.time() - started) * 1000),
                    "message": str(exc)[:300], "next_steps": ["检查 Key/网络/模型名后重试"]}
    except Exception as exc:
        return {"ok": False, "code": "DEEPSEEK_CHAT_FAILED", "model": model,
                "latency_ms": int((time.time() - started) * 1000),
                "message": str(exc)[:300], "next_steps": ["检查 Key/网络/模型名后重试"]}
    latency = int((time.time() - started) * 1000)
    if not isinstance(result, dict):
        return {"ok": False, "code": "BAD_RESPONSE", "model": model,
                "latency_ms": latency, "message": "AI 模块返回格式异常"}
    ok = bool(result.get("ok")) and result.get("mode") != "offline"
    reply = str(result.get("reply") or result.get("content") or "").strip()
    if not ok:
        code = str(result.get("code") or "DEEPSEEK_UNAVAILABLE")
        message = str(result.get("message") or "DeepSeek 调用失败")[:400]
        next_steps = list(result.get("next_steps") or [])
        if not next_steps:
            next_steps = ["检查 Key 是否有效（401）", "检查额度（402）", "稍后重试（429/超时）",
                          "确认模型名可用（deepseek-flash / deepseek-v4-pro）"]
        return {"ok": False, "code": code, "model": result.get("model") or model,
                "latency_ms": latency, "message": message, "next_steps": next_steps,
                "mode": result.get("mode"), "mode_scope": result.get("mode_scope")}
    return {"ok": True, "model": result.get("model") or model, "latency_ms": latency,
            "reply": reply[:500], "mode": result.get("mode"),
            "mode_scope": result.get("mode_scope"), "usage": result.get("usage"),
            "next_steps": []}


# ---------------------------------------------------------------------------
# 路由
# ---------------------------------------------------------------------------
def _ok(data: Any, **extra: Any) -> Dict[str, Any]:
    payload = {"ok": True, "data": data}
    payload.update(extra)
    return payload


def _h_models(req: Any) -> Dict[str, Any]:
    key = _api_key(req)
    result = list_models(key)
    return _ok(result, has_key=bool(key))


def _h_test(req: Any) -> Dict[str, Any]:
    body = req.json() if req.method == "POST" else {}
    if not isinstance(body, dict):
        body = {}
    key = _api_key(req, body)
    result = test_connection(key, model=body.get("model"), base_url=body.get("base_url"))
    return _ok(result) if result.get("ok") else {**result, "ok": False, "data": result}


def register_routes(router: Any) -> None:
    if router is None or not hasattr(router, "add"):
        raise RuntimeError("register_routes 需要带 add(method, pattern, handler) 的 router")
    router.add("GET", "/api/deepseek/models", _h_models)
    router.add("POST", "/api/deepseek/test", _h_test)


def capabilities() -> Dict[str, Any]:
    return {"deepseek_models": True, "deepseek_test": True,
            "deepseek_default_model": DEFAULT_MODEL,
            "deepseek_models_builtin": [item["id"] for item in BUILTIN_MODELS]}


def available() -> bool:
    return True
