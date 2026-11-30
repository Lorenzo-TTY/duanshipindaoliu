"""极简 YAML 子集解析器（零依赖，标准库实现）。

用途：读取 config/categories/*.yaml 品类包。只支持技能包用到的 YAML 子集：
  - 嵌套映射（空格缩进，禁止 Tab）
  - 块状列表（``- item``、``- key: value`` + 后续同缩进键）
  - 内联流式列表 ``[a, b, c]`` 与流式映射 ``{a: 1, b: 2}``
  - 标量：字符串（可加引号）、整数、浮点、true/false、null/~
  - 注释：# 开头整行；行尾 `` #`` 注释（引号内不算）
  - 块标量：``key: |``（字面）与 ``key: >``（折叠），仅支持映射值位置
  - 文档分隔符 ``---`` / ``...`` 忽略
不支持：锚点/别名、多文档、复杂键、Tab 缩进、合并键、标签。

设计目的：避免引入 PyYAML 依赖（技能包要求零额外依赖），同时保证品类包
可被人类直接编辑。解析失败会抛 YamlError，错误信息包含行号与修复提示。
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple


class YamlError(ValueError):
    """YAML 子集解析错误（含行号/修复提示）。"""

    def __init__(self, message: str, line_no: Optional[int] = None, hint: str = ""):
        self.line_no = line_no
        self.hint = hint
        prefix = f"[YAML 第 {line_no} 行] " if line_no else "[YAML] "
        msg = prefix + message
        if hint:
            msg += f"\n修复提示: {hint}"
        super().__init__(msg)


_TRUE = {"true", "True", "TRUE", "yes", "Yes", "YES", "on", "On", "ON"}
_FALSE = {"false", "False", "FALSE", "no", "No", "NO", "off", "Off", "OFF"}
_NULL = {"null", "Null", "NULL", "~", ""}


def _strip_inline_comment(text: str) -> str:
    out: List[str] = []
    quote: Optional[str] = None
    i = 0
    while i < len(text):
        ch = text[i]
        if quote:
            out.append(ch)
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
            out.append(ch)
        elif ch == "#" and (i == 0 or text[i - 1] in " \t"):
            break
        else:
            out.append(ch)
        i += 1
    return "".join(out).rstrip()


def _split_key(content: str) -> Optional[Tuple[str, str]]:
    """把 ``key: rest`` 拆成 (key, rest)；不是映射行返回 None。"""
    quote: Optional[str] = None
    depth = 0
    for i, ch in enumerate(content):
        if quote:
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        elif ch == ":" and depth == 0:
            if i + 1 == len(content) or content[i + 1] in " \t":
                return content[:i].strip(), content[i + 1:].strip()
    return None


def _split_flow(text: str) -> List[str]:
    """按顶层逗号切分流式集合（忽略引号/嵌套括号内的逗号）。"""
    parts: List[str] = []
    buf: List[str] = []
    quote: Optional[str] = None
    depth = 0
    for ch in text:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
        elif ch in "[{":
            depth += 1
            buf.append(ch)
        elif ch in "]}":
            depth -= 1
            buf.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _unquote(text: str) -> str:
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        body = text[1:-1]
        if text[0] == '"':
            body = body.replace('\\"', '"').replace("\\n", "\n").replace("\\t", "\t").replace("\\\\", "\\")
        else:
            body = body.replace("''", "'")
        return body
    return text


def _parse_scalar(text: str) -> Any:
    text = text.strip()
    if text == "":
        return None
    if text[0] in ("'", '"'):
        return _unquote(text)
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        return [] if not inner else [_parse_scalar(p) for p in _split_flow(inner)]
    if text.startswith("{") and text.endswith("}"):
        inner = text[1:-1].strip()
        result: Dict[str, Any] = {}
        if not inner:
            return result
        for part in _split_flow(inner):
            kv = _split_key(part)
            if kv is None:
                raise YamlError(f"流式映射项缺少冒号: {part!r}", hint="写成 {key: value, key2: value2}")
            result[kv[0]] = _parse_scalar(kv[1])
        return result
    low = text.lower()
    if text in _NULL or low == "null":
        return None
    if text in _TRUE:
        return True
    if text in _FALSE:
        return False
    if re.fullmatch(r"[-+]?\d+", text):
        return int(text)
    if re.fullmatch(r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?", text):
        try:
            return float(text)
        except ValueError:
            pass
    return text


class _Token:
    __slots__ = ("indent", "content", "line_no", "block")

    def __init__(self, indent: int, content: str, line_no: int, block: Optional[str] = None):
        self.indent = indent
        self.content = content
        self.line_no = line_no
        self.block = block


def _tokenize(text: str) -> List[_Token]:
    raw = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    tokens: List[_Token] = []
    i = 0
    n = len(raw)
    while i < n:
        line = raw[i]
        line_no = i + 1
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped in ("---", "..."):
            i += 1
            continue
        indent = len(line) - len(line.lstrip(" "))
        if "\t" in line[:indent + 1]:
            raise YamlError("缩进中出现 Tab", line_no, "YAML 只允许空格缩进，请把 Tab 替换为空格")
        content = _strip_inline_comment(line[indent:].rstrip())
        if not content:
            i += 1
            continue
        block: Optional[str] = None
        m = re.search(r"(?::\s*|\-\s+)([|>])([+-]?)\s*$", content)
        if m:
            indicator = m.group(1)
            header = content[: m.start(1)].rstrip()
            block_indent: Optional[int] = None
            block_lines: List[str] = []
            j = i + 1
            while j < n:
                nxt = raw[j]
                if nxt.strip() == "":
                    block_lines.append("")
                    j += 1
                    continue
                nxt_indent = len(nxt) - len(nxt.lstrip(" "))
                if nxt_indent <= indent:
                    break
                if block_indent is None:
                    block_indent = nxt_indent
                block_lines.append(nxt[block_indent:] if nxt_indent >= block_indent else nxt.lstrip())
                j += 1
            while block_lines and block_lines[-1] == "":
                block_lines.pop()
            if indicator == "|":
                block = "\n".join(block_lines)
            else:
                folded: List[str] = []
                prev_blank = True
                for ln in block_lines:
                    if ln == "":
                        folded.append("\n")
                        prev_blank = True
                    else:
                        if folded and not prev_blank:
                            folded.append(" ")
                        folded.append(ln)
                        prev_blank = False
                block = "".join(folded).strip()
            content = header
            tokens.append(_Token(indent, content, line_no, block))
            i = j
            continue
        tokens.append(_Token(indent, content, line_no))
        i += 1
    return tokens


def _parse_block(tokens: List[_Token], idx: int) -> Tuple[Any, int]:
    if idx >= len(tokens):
        return None, idx
    tok = tokens[idx]
    content = tok.content
    if content == "-" or content.startswith("- "):
        return _parse_list(tokens, idx)
    return _parse_map(tokens, idx, tok.indent)


def _parse_map(tokens: List[_Token], idx: int, indent: int) -> Tuple[Dict[str, Any], int]:
    result: Dict[str, Any] = {}
    while idx < len(tokens):
        tok = tokens[idx]
        if tok.indent < indent:
            break
        if tok.indent > indent:
            raise YamlError(f"意外的缩进（期望 {indent} 空格）: {tok.content!r}", tok.line_no,
                            "检查上一行是否缺少冒号或缩进不一致")
        content = tok.content
        if content == "-" or content.startswith("- "):
            break
        kv = _split_key(content)
        if kv is None:
            raise YamlError(f"无法解析的映射行: {content!r}", tok.line_no, "映射行必须形如 key: value")
        key = _unquote(kv[0])
        if key in result:
            raise YamlError(f"重复的键: {key!r}", tok.line_no, "YAML 中同一层级键必须唯一")
        idx = _assign_pair(tokens, result, key, kv[1], tok.line_no, idx, indent)
    return result, idx


def _assign_pair(tokens: List[_Token], result: Dict[str, Any], key: str, rest: str, line_no: int,
                 idx: int, indent: int) -> int:
    """解析 key 的值，返回下一个待处理 token 下标。"""
    tok = tokens[idx]
    if rest == "":
        if tok.block is not None:
            result[key] = tok.block
            return idx + 1
        if idx + 1 < len(tokens) and tokens[idx + 1].indent > indent:
            value, nxt = _parse_block(tokens, idx + 1)
            result[key] = value
            return nxt
        result[key] = None
        return idx + 1
    result[key] = _parse_scalar(rest)
    return idx + 1


def _parse_list(tokens: List[_Token], idx: int) -> Tuple[List[Any], int]:
    base = tokens[idx].indent
    items: List[Any] = []
    while idx < len(tokens):
        tok = tokens[idx]
        if tok.indent < base:
            break
        if tok.indent > base:
            raise YamlError(f"列表项缩进不一致（期望 {base} 空格）: {tok.content!r}", tok.line_no,
                            "同一列表的 '-' 必须对齐")
        content = tok.content
        if not (content == "-" or content.startswith("- ")):
            break
        rest = content[1:].lstrip()
        if rest == "":
            if idx + 1 < len(tokens) and tokens[idx + 1].indent > base:
                value, idx = _parse_block(tokens, idx + 1)
            else:
                value, idx = None, idx + 1
            items.append(value)
            continue
        stripped = content[1:]
        offset = base + 1 + (len(stripped) - len(stripped.lstrip()))
        kv = _split_key(rest)
        if kv is not None:
            child_indent = offset
            child: Dict[str, Any] = {}
            first_key = _unquote(kv[0])
            first_rest = kv[1]
            if first_rest == "" and tok.block is not None:
                child[first_key] = tok.block
            elif first_rest == "":
                if idx + 1 < len(tokens) and tokens[idx + 1].indent > child_indent:
                    value, new_idx = _parse_block(tokens, idx + 1)
                    child[first_key] = value
                    idx = new_idx
                else:
                    child[first_key] = None
                    idx += 1
            else:
                child[first_key] = _parse_scalar(first_rest)
                idx += 1
            # 同一列表项的后续键，缩进与 key 起始列一致
            if idx < len(tokens) and tokens[idx].indent == child_indent:
                child_rest, idx2 = _parse_map(tokens, idx, child_indent)
                for k, v in child_rest.items():
                    if k in child:
                        raise YamlError(f"列表项内重复键: {k!r}", tokens[idx].line_no)
                    child[k] = v
                idx = idx2
            items.append(child)
            continue
        # 纯标量列表项
        items.append(_parse_scalar(rest))
        idx += 1
    return items, idx


def load(text: str) -> Any:
    """解析 YAML 文本，返回 Python 对象（dict/list/标量）。"""
    tokens = _tokenize(text)
    if not tokens:
        return None
    value, idx = _parse_block(tokens, 0)
    if idx < len(tokens):
        tok = tokens[idx]
        raise YamlError(f"解析后仍有未消费内容: {tok.content!r}", tok.line_no,
                        "检查缩进层级是否与父级一致")
    return value


def load_file(path: str) -> Any:
    """读取并解析 YAML 文件（UTF-8）。"""
    with open(path, "r", encoding="utf-8") as f:
        return load(f.read())
