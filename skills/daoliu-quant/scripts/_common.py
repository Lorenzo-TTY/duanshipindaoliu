"""daoliu-quant 公共模块：路径、IO、契约校验、品类包加载、错误协议。

所有脚本共享：统一错误结构 {code, message, hint, next_steps}、统一 JSON 读写、
统一 UTF-8 输出、统一 schema 校验门。任何脚本缺文件/缺字段都应抛 SkillError，
由 main() 转成可自纠的错误提示（validation loop 的 fix 阶段）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# 路径与常量
# ---------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
CONFIG_DIR = SKILL_ROOT / "config"
ASSETS_DIR = SKILL_ROOT / "assets"
SCHEMAS_DIR = ASSETS_DIR / "schemas"
REFERENCES_DIR = SKILL_ROOT / "references"
CATEGORIES_DIR = CONFIG_DIR / "categories"

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_REFUSED = 2
EXIT_DEGRADED = 3

CST = timezone(timedelta(hours=8))

DEFAULT_PACK_ID = "beauty_base"
SCHEMA_VERSION = "1.0.0"


# ---------------------------------------------------------------------------
# 错误协议
# ---------------------------------------------------------------------------
class SkillError(Exception):
    """可自纠的技能错误：code + message + hint + next_steps + exit_code。"""

    def __init__(self, code: str, message: str, hint: str = "",
                 next_steps: Optional[List[str]] = None,
                 exit_code: int = EXIT_ERROR, details: Optional[dict] = None):
        self.code = code
        self.message = message
        self.hint = hint
        self.next_steps = next_steps or []
        self.exit_code = exit_code
        self.details = details or {}
        super().__init__(message)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "hint": self.hint,
                "next_steps": self.next_steps,
                "details": self.details,
            }
        }


def error_exit(err: SkillError) -> int:
    """把 SkillError 打印成可自纠的 JSON/文本，返回退出码。"""
    payload = err.to_dict()
    print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
    print(f"\n[daoliu-quant] {err.code}: {err.message}", file=sys.stderr)
    if err.hint:
        print(f"[修复提示] {err.hint}", file=sys.stderr)
    for i, step in enumerate(err.next_steps, 1):
        print(f"[下一步 {i}] {step}", file=sys.stderr)
    return err.exit_code


def setup_io() -> None:
    """统一 UTF-8 输出，避免 Windows GBK 控制台编码错误。"""
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:  # pragma: no cover - 环境差异兜底
                pass


# ---------------------------------------------------------------------------
# JSON / 文件 IO
# ---------------------------------------------------------------------------
def load_json(path: os.PathLike | str) -> Any:
    p = Path(path)
    if not p.exists():
        raise SkillError("FILE_NOT_FOUND", f"找不到文件：{p}",
                         hint="使用相对技能包根目录的路径，或 --help 查看所需参数",
                         next_steps=[f"确认路径拼写：{p}", "运行 python scripts/validate_input.py --template 生成输入模板"])
    try:
        with open(p, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except json.JSONDecodeError as exc:
        raise SkillError("JSON_PARSE_ERROR", f"JSON 解析失败：{p}（第 {exc.lineno} 行第 {exc.colno} 列）",
                         hint=str(exc),
                         next_steps=["用 JSON 校验器检查逗号/引号", "参考 assets/templates/input_template.json"]) from exc


def dump_json(obj: Any, path: os.PathLike | str, indent: int = 2) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent)
        f.write("\n")
    return p


def write_text(text: str, path: os.PathLike | str) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return p


def read_text(path: os.PathLike | str) -> str:
    p = Path(path)
    if not p.exists():
        raise SkillError("FILE_NOT_FOUND", f"找不到文件：{p}", hint="确认输入路径")
    with open(p, "r", encoding="utf-8-sig", errors="replace") as f:
        return f.read()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: os.PathLike | str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def now_iso() -> str:
    return datetime.now(CST).isoformat(timespec="seconds")


def run_id(video_id: str) -> str:
    return f"{video_id}-{datetime.now(CST).strftime('%Y%m%dT%H%M%S')}"


# ---------------------------------------------------------------------------
# Schema 校验
# ---------------------------------------------------------------------------
def validate_schema(instance: Any, schema_name: str, context: str = "") -> None:
    """按 assets/schemas/<schema_name> 校验；失败抛 SkillError(SCHEMA_VALIDATION_FAILED)。"""
    from _schema import format_errors, load_schema, validate  # 延迟导入，避免模块加载顺序问题

    schema_path = SCHEMAS_DIR / schema_name
    if not schema_path.exists():
        raise SkillError("SCHEMA_NOT_FOUND", f"schema 不存在：{schema_path}",
                         hint="确认 assets/schemas/ 目录完整")
    ok, errors = validate(instance, load_schema(str(schema_path)))
    if not ok:
        raise SkillError(
            "SCHEMA_VALIDATION_FAILED",
            f"{context or schema_name} 校验失败（{len(errors)} 个错误）",
            hint="按下面路径逐项修复后重跑",
            next_steps=[format_errors(errors)],
            details={"errors": errors[:20], "schema": schema_name},
        )


# ---------------------------------------------------------------------------
# 配置加载
# ---------------------------------------------------------------------------
def _load_config_json(name: str) -> Dict[str, Any]:
    return load_json(CONFIG_DIR / name)


def load_feature_registry() -> Dict[str, Any]:
    reg = _load_config_json("feature_registry.json")
    features = reg.get("features")
    if not isinstance(features, list) or not features:
        raise SkillError("CONFIG_INVALID", "feature_registry.json 缺少 features 列表")
    reg["_by_id"] = {f["id"]: f for f in features}
    return reg


def load_scorecard() -> Dict[str, Any]:
    return _load_config_json("scorecard.json")


def load_text_keywords() -> Dict[str, Any]:
    return _load_config_json("text_keywords.json")


def load_advice_rules() -> Dict[str, Any]:
    return _load_config_json("advice_rules.json")


def load_visual_norms() -> Dict[str, Any]:
    return _load_config_json("visual_auto_norms.json")


def _version_key(version: str) -> Tuple[int, ...]:
    parts = []
    for token in version.replace("-", ".").split("."):
        try:
            parts.append(int(token))
        except ValueError:
            parts.append(0)
    return tuple(parts)


def list_category_packs() -> Dict[str, Path]:
    """返回 {category_id: 最新版本 pack 路径}（排除 _template）。"""
    packs: Dict[str, List[Tuple[str, Path]]] = {}
    for path in sorted(CATEGORIES_DIR.glob("*.yaml")):
        if path.name.startswith("_"):
            continue
        # 文件名约定 <category_id>.v<version>.yaml
        stem = path.stem
        if ".v" in stem:
            category_id, _, version = stem.rpartition(".v")
        else:
            category_id, version = stem, "0.0.0"
        packs.setdefault(category_id, []).append((version, path))
    result: Dict[str, Path] = {}
    for category_id, items in packs.items():
        items.sort(key=lambda x: _version_key(x[0]))
        result[category_id] = items[-1][1]
    return result


def load_category_pack(category_id: Optional[str] = None,
                       pack_path: Optional[str] = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """加载品类包并做契约校验，返回 (pack, meta)。"""
    from _yaml import YamlError, load_file

    if pack_path:
        path = Path(pack_path)
        if not path.is_absolute():
            path = SKILL_ROOT / path
        if not path.exists():
            raise SkillError("PACK_NOT_FOUND", f"品类包不存在：{path}",
                             next_steps=["确认 --category-pack 路径", "从 config/categories/_template.yaml 复制新建"])
    else:
        packs = list_category_packs()
        cid = category_id or DEFAULT_PACK_ID
        if cid not in packs:
            raise SkillError("PACK_NOT_FOUND", f"未找到品类包：{cid}",
                             hint=f"可用品类包：{sorted(packs)}",
                             next_steps=["用 --category-pack 指定自定义 pack", "按 references/category_extension_guide.md 新建"])
        path = packs[cid]
    try:
        pack = load_file(str(path))
    except YamlError as exc:
        raise SkillError("PACK_PARSE_ERROR", f"品类包 YAML 解析失败：{path}", hint=str(exc),
                         next_steps=["按错误行号修复缩进/冒号", "用 config/categories/_template.yaml 对照字段"]) from exc
    if not isinstance(pack, dict):
        raise SkillError("PACK_INVALID", f"品类包顶层必须是映射：{path}")
    schema_path = CONFIG_DIR / "category_pack_schema.json"
    from _schema import format_errors, load_schema, validate
    ok, errors = validate(pack, load_schema(str(schema_path)))
    if not ok:
        raise SkillError("PACK_SCHEMA_INVALID", f"品类包不符合 category_pack_schema.json：{path}",
                         next_steps=[format_errors(errors)], details={"errors": errors[:20]})
    _validate_pack_semantics(pack, path)
    meta = {
        "category_id": pack.get("category_id"),
        "version": pack.get("version"),
        "display_name": pack.get("display_name"),
        "status": pack.get("status"),
        "path": str(path),
    }
    return pack, meta


def _validate_pack_semantics(pack: Dict[str, Any], path: Path) -> None:
    """超出 JSON Schema 的业务校验：权重和、品类前缀、引用完整性。"""
    fm = pack.get("feature_mapping", {})
    weights = fm.get("dimension_weights") or {}
    if weights:
        total = sum(float(v) for v in weights.values())
        if abs(total - 1.0) > 1e-6:
            raise SkillError("PACK_INVALID", f"品类包 dimension_weights 之和为 {total:.4f}，必须等于 1.0",
                             hint=f"文件：{path}", next_steps=["调整 dimension_weights 使总和为 1"])
    registry = load_feature_registry()
    by_id = registry["_by_id"]
    prefix = str(pack.get("category_id", "")) + "_"
    for ext in fm.get("feature_extensions") or []:
        fid = str(ext.get("id", ""))
        if not fid.startswith(prefix):
            raise SkillError("PACK_INVALID", f"品类扩展特征 id 必须以 {prefix!r} 开头：{fid}")
        if fid in by_id:
            raise SkillError("PACK_INVALID", f"品类扩展特征 id 与主注册表冲突：{fid}")
    for key in (fm.get("feature_weights_override") or {}):
        if key not in by_id:
            raise SkillError("PACK_INVALID", f"feature_weights_override 引用了未注册特征：{key}")


def match_category(pack: Dict[str, Any], raw_value: Optional[str]) -> bool:
    """判断输入品类值是否匹配该 pack 的适用品类。"""
    if not raw_value:
        return False
    value = str(raw_value).strip()
    if not value:
        return False
    app = pack.get("applicability", {})
    candidates = [str(x) for x in app.get("required_category_values", [])]
    for cand in candidates:
        if not cand:
            continue
        if value == cand or cand in value or value in cand:
            return True
    return False


def resolve_category_pack(raw_category: Optional[str]) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    """按输入品类解析 pack。

    返回 (pack, meta, resolution)，resolution 含 requested / match_method / fallback / warnings。
    逻辑：① 输入值匹配某 active pack 的适用品类 → 用该 pack；
          ② 输入值与某 pack 的 category_id 相同 → 用该 pack；
          ③ 都不匹配 → 用默认 base pack（beauty_base）并标记 fallback；
             是否允许 fallback 由 base pack 的 fallback_policy 决定，validate_input 负责拒绝。
    """
    requested = str(raw_category or "").strip()
    packs = list_category_packs()
    warnings: List[str] = []
    for cid, path in packs.items():
        pack, meta = load_category_pack(cid)
        if pack.get("status") != "active":
            continue
        if match_category(pack, requested):
            return pack, meta, {"requested": requested, "match_method": "applicability", "fallback": False, "warnings": warnings}
    for cid, path in packs.items():
        if cid == requested:
            pack, meta = load_category_pack(cid)
            if pack.get("status") == "active":
                return pack, meta, {"requested": requested, "match_method": "category_id", "fallback": False, "warnings": warnings}
    base, meta = load_category_pack(DEFAULT_PACK_ID)
    warnings.append(f"输入品类 {requested!r} 未匹配到 active 品类包，回退到 {DEFAULT_PACK_ID}（category_fallback=true）")
    return base, meta, {"requested": requested, "match_method": "fallback_base", "fallback": True, "warnings": warnings}


# ---------------------------------------------------------------------------
# 特征工具
# ---------------------------------------------------------------------------
def make_feature(value: Any, status: str = "observed", confidence: float = 1.0,
                 source: str = "script", evidence: Optional[str] = None,
                 ts: Optional[List[float]] = None, note: str = "") -> Dict[str, Any]:
    item: Dict[str, Any] = {
        "value": value,
        "status": status,
        "confidence": round(float(confidence), 3),
        "source": source,
    }
    if evidence is not None:
        item["evidence"] = evidence
    if ts is not None:
        item["ts"] = [round(float(ts[0]), 2), round(float(ts[1]), 2)]
    if note:
        item["note"] = note
    return item


def get_value(features: Dict[str, Any], feature_id: str, default: Any = None) -> Any:
    """取特征值：缺失/status=missing 时返回 default。"""
    item = features.get(feature_id)
    if item is None:
        return default
    if item.get("status") == "missing" or item.get("value") is None:
        return default
    return item.get("value")


def has_value(features: Dict[str, Any], feature_id: str) -> bool:
    return get_value(features, feature_id, default=None) is not None


def bool_value(value: Any) -> int:
    """把 0/1、True/False、"是"/"否" 统一成 0/1。"""
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, (int, float)):
        return 1 if float(value) != 0 else 0
    if isinstance(value, str):
        return 1 if value.strip() in ("1", "true", "True", "是", "有", "yes") else 0
    return 0


# ---------------------------------------------------------------------------
# CLI 通用
# ---------------------------------------------------------------------------
def add_common_output_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--out", type=str, default=None,
                        help="输出 JSON 路径（默认输出到 stdout；写文件时同时打印摘要）")
    parser.add_argument("--quiet", action="store_true", help="只输出 JSON，不打印人类摘要")


def resolve_path(path_str: str, base: Optional[Path] = None) -> Path:
    """相对路径优先按当前工作目录解析，找不到再按技能包根目录解析。"""
    p = Path(path_str)
    if p.is_absolute():
        return p
    cwd_path = Path.cwd() / p
    if cwd_path.exists():
        return cwd_path
    root_path = (base or SKILL_ROOT) / p
    return root_path


def print_summary(title: str, lines: List[str]) -> None:
    print(f"\n=== {title} ===")
    for line in lines:
        print(f"  {line}")
