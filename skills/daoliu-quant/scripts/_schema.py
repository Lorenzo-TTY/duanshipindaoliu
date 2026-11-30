"""极简 JSON Schema 校验器（零依赖，标准库实现）。

支持 draft-07 子集：type / required / properties / additionalProperties /
items / enum / const / minimum / maximum / exclusiveMinimum / exclusiveMaximum /
minLength / maxLength / pattern / minItems / maxItems / uniqueItems /
anyOf / oneOf / allOf / not。$ref / $defs / 条件 if-then 等未实现（技能包的
schema 均未使用；如使用会在加载时报 SchemaError 而不是静默放过）。

用途：输入契约、特征向量、评分结果、建议、报告清单的校验门（validation loop）。
错误输出为可自纠的列表：{"path": "$.transcript.segments[0].text", "message": "...", "hint": "..."}。
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

_SUPPORTED_KEYWORDS = {
    "$schema", "$id", "title", "description", "default", "examples", "format",
    "type", "required", "properties", "additionalProperties", "items", "enum", "const",
    "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "minLength", "maxLength",
    "pattern", "minItems", "maxItems", "uniqueItems", "anyOf", "oneOf", "allOf", "not",
    "propertyNames", "deprecated", "readOnly", "writeOnly",
}


class SchemaError(Exception):
    """schema 本身不合法（不是被校验数据的问题）。"""


def _type_ok(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return (isinstance(value, (int, float)) and not isinstance(value, bool))
    return True


def _json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _err(path: str, message: str, hint: str = "") -> Dict[str, str]:
    return {"path": path, "message": message, "hint": hint}


def _check(instance: Any, schema: Any, path: str, errors: List[Dict[str, str]], root: dict) -> None:
    if not isinstance(schema, dict):
        raise SchemaError(f"schema 节点必须是 object：{path}")
    for key in schema:
        if key not in _SUPPORTED_KEYWORDS:
            raise SchemaError(f"不支持的 JSON Schema 关键字 {key!r}（path={path}）。请改用受支持子集。")

    # anyOf / oneOf / allOf / not
    if "anyOf" in schema:
        branch_errors = []
        for branch in schema["anyOf"]:
            sub: List[Dict[str, str]] = []
            _check(instance, branch, path, sub, root)
            if not sub:
                branch_errors = []
                break
            branch_errors.append(sub)
        if branch_errors:
            errors.append(_err(path, "不满足 anyOf 中任一分支",
                               "；".join(b[0]["message"] for b in branch_errors if b)))
            return

    if "oneOf" in schema:
        matched = 0
        for branch in schema["oneOf"]:
            sub = []
            _check(instance, branch, path, sub, root)
            if not sub:
                matched += 1
        if matched != 1:
            errors.append(_err(path, f"oneOf 要求恰好命中 1 个分支，实际命中 {matched} 个"))
            return

    for branch in schema.get("allOf", []):
        _check(instance, branch, path, errors, root)

    if "not" in schema:
        sub = []
        _check(instance, schema["not"], path, sub, root)
        if not sub:
            errors.append(_err(path, "不满足 not 约束"))

    if "type" in schema:
        expected = schema["type"]
        types = expected if isinstance(expected, list) else [expected]
        if not any(_type_ok(instance, t) for t in types):
            errors.append(_err(path, f"类型应为 {expected}，实际为 {_json_type(instance)}",
                               "检查字段值类型（数字不要加引号、布尔不要写字符串）"))
            return

    if "const" in schema and instance != schema["const"]:
        errors.append(_err(path, f"值应为常量 {schema['const']!r}，实际 {instance!r}"))
        return
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(_err(path, f"值 {instance!r} 不在允许枚举 {schema['enum']} 中",
                           "检查拼写或改用允许值"))
        return

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(_err(path, f"字符串长度 {len(instance)} < minLength {schema['minLength']}"))
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            errors.append(_err(path, f"字符串长度 {len(instance)} > maxLength {schema['maxLength']}"))
        if "pattern" in schema and not re.search(schema["pattern"], instance):
            errors.append(_err(path, f"字符串不匹配 pattern {schema['pattern']!r}"))

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(_err(path, f"数值 {instance} < minimum {schema['minimum']}"))
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(_err(path, f"数值 {instance} > maximum {schema['maximum']}"))
        if "exclusiveMinimum" in schema and instance <= schema["exclusiveMinimum"]:
            errors.append(_err(path, f"数值 {instance} <= exclusiveMinimum {schema['exclusiveMinimum']}"))
        if "exclusiveMaximum" in schema and instance >= schema["exclusiveMaximum"]:
            errors.append(_err(path, f"数值 {instance} >= exclusiveMaximum {schema['exclusiveMaximum']}"))

    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(_err(path, f"数组长度 {len(instance)} < minItems {schema['minItems']}"))
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append(_err(path, f"数组长度 {len(instance)} > maxItems {schema['maxItems']}"))
        if schema.get("uniqueItems"):
            seen = set()
            for idx, item in enumerate(instance):
                key = json.dumps(item, ensure_ascii=False, sort_keys=True)
                if key in seen:
                    errors.append(_err(f"{path}[{idx}]", "数组元素重复（uniqueItems）"))
                seen.add(key)
        if "items" in schema:
            for idx, item in enumerate(instance):
                _check(item, schema["items"], f"{path}[{idx}]", errors, root)

    if isinstance(instance, dict):
        for req in schema.get("required", []):
            if req not in instance:
                errors.append(_err(path, f"缺少必填字段 {req!r}",
                                   f"在输入中补充 {req}（见 assets/documents/data_contract.md）"))
        props = schema.get("properties", {})
        for key, value in instance.items():
            if key in props:
                _check(value, props[key], f"{path}.{key}", errors, root)
            else:
                add = schema.get("additionalProperties", True)
                if add is False:
                    errors.append(_err(f"{path}.{key}", f"不允许的额外字段 {key!r}",
                                       "删除该字段或改用 schema 中定义的字段名"))
                elif isinstance(add, dict):
                    _check(value, add, f"{path}.{key}", errors, root)


def validate(instance: Any, schema: dict) -> Tuple[bool, List[Dict[str, str]]]:
    """校验实例，返回 (是否合法, 错误列表)。"""
    errors: List[Dict[str, str]] = []
    _check(instance, schema, "$", errors, schema)
    return (not errors), errors


def load_schema(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        schema = json.load(f)
    if not isinstance(schema, dict):
        raise SchemaError(f"schema 文件必须是 JSON object：{path}")
    return schema


def validate_file(instance_path: str, schema_path: str) -> Tuple[bool, List[Dict[str, str]]]:
    with open(instance_path, "r", encoding="utf-8-sig") as f:
        instance = json.load(f)
    return validate(instance, load_schema(schema_path))


def format_errors(errors: List[Dict[str, str]], max_show: int = 12) -> str:
    lines = []
    for e in errors[:max_show]:
        line = f"- {e['path']}: {e['message']}"
        if e.get("hint"):
            line += f"\n    修复提示: {e['hint']}"
        lines.append(line)
    if len(errors) > max_show:
        lines.append(f"- ... 共 {len(errors)} 个错误，仅显示前 {max_show} 个")
    return "\n".join(lines)
