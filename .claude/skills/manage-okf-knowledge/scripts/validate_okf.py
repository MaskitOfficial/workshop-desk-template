#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Validate structural Open Knowledge Format (OKF) v0.1 conformance."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any


FRONTMATTER_BOUNDARY = "---"
BLOCK_SCALAR_HEADER_RE = re.compile(r"^([|>])([+-])?(\d+)?$")
LINK_RE = re.compile(r"(?<!!)\[[^\]]+\]\(([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)")
FENCED_CODE_RE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE_RE = re.compile(r"`[^`]+`")
DATE_HEADING_RE = re.compile(r"^##\s+(\d{4}-\d{2}-\d{2})\s*$")
LOG_ENTRY_RE = re.compile(
    r"^\s*[-*]\s+\*\*(Creation|Update|Deprecation|Refactoring)\*\*:"
)
HOST_ABS_PATH_PATTERNS = [
    re.compile(r"file:///(?:Users|home|[A-Za-z]:)[^\s)\"'\`<>]*"),
    re.compile(r"(?<![A-Za-z0-9_.:/-])/(?:Users|home)/[^\s)\"'\`<>]+"),
    re.compile(r"(?<![A-Za-z0-9_.-])[A-Za-z]:(?:\\|/(?!/))[^\s)\"'\`<>]+"),
]


class FrontmatterParseError(ValueError):
    """Raised when YAML frontmatter cannot be parsed."""


@dataclass(frozen=True)
class Finding:
    severity: str
    code: str
    path: str
    message: str


def _leading_spaces(line: str, line_no: int) -> int:
    count = 0
    for ch in line:
        if ch == " ":
            count += 1
        elif ch == "\t":
            raise FrontmatterParseError(f" (line {line_no}): tab indentation is not allowed in YAML frontmatter")
        else:
            break
    return count


def _strip_inline_comment(s: str) -> str:
    in_quote: str | None = None
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if in_quote == '"':
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_quote = None
            i += 1
        elif in_quote == "'":
            if ch == "'" and i + 1 < n and s[i + 1] == "'":
                i += 2
                continue
            if ch == "'":
                in_quote = None
            i += 1
        else:
            if ch in {'"', "'"}:
                in_quote = ch
                i += 1
            elif ch == "#" and (i == 0 or s[i - 1] in {" ", "\t"}):
                return s[:i].rstrip()
            else:
                i += 1
    return s.rstrip()


def _is_balanced_flow(s: str) -> bool:
    in_quote: str | None = None
    bracket_depth = 0
    brace_depth = 0
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if in_quote == '"':
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_quote = None
            i += 1
        elif in_quote == "'":
            if ch == "'" and i + 1 < n and s[i + 1] == "'":
                i += 2
                continue
            if ch == "'":
                in_quote = None
            i += 1
        else:
            if ch in {'"', "'"}:
                in_quote = ch
            elif ch == "[":
                bracket_depth += 1
            elif ch == "]":
                bracket_depth -= 1
            elif ch == "{":
                brace_depth += 1
            elif ch == "}":
                brace_depth -= 1
            i += 1
    return in_quote is None and bracket_depth == 0 and brace_depth == 0


def _split_inline_items(inner: str, line_no: int) -> list[str]:
    items: list[str] = []
    start = 0
    in_quote: str | None = None
    bracket_depth = 0
    brace_depth = 0
    i = 0
    n = len(inner)
    while i < n:
        ch = inner[i]
        if in_quote == '"':
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_quote = None
            i += 1
        elif in_quote == "'":
            if ch == "'" and i + 1 < n and inner[i + 1] == "'":
                i += 2
                continue
            if ch == "'":
                in_quote = None
            i += 1
        else:
            if ch in {'"', "'"}:
                in_quote = ch
            elif ch == "[":
                bracket_depth += 1
            elif ch == "]":
                bracket_depth -= 1
                if bracket_depth < 0:
                    raise FrontmatterParseError(f" (line {line_no}): unmatched ']' in inline sequence")
            elif ch == "{":
                brace_depth += 1
            elif ch == "}":
                brace_depth -= 1
                if brace_depth < 0:
                    raise FrontmatterParseError(f" (line {line_no}): unmatched '}}' in inline mapping")
            elif ch == "," and bracket_depth == 0 and brace_depth == 0:
                items.append(inner[start:i].strip())
                start = i + 1
            i += 1
    if in_quote is not None or bracket_depth != 0 or brace_depth != 0:
        raise FrontmatterParseError(f" (line {line_no}): malformed inline sequence or mapping")
    tail = inner[start:].strip()
    if tail:
        items.append(tail)
    for part in items:
        if not part:
            raise FrontmatterParseError(f" (line {line_no}): empty item in inline sequence or mapping")
    return items


def _split_key_value_line(stripped: str, line_no: int) -> tuple[str, str] | None:
    if not stripped:
        return None
    if stripped[0] in {'"', "'"}:
        quote = stripped[0]
        i = 1
        n = len(stripped)
        while i < n:
            ch = stripped[i]
            if quote == '"' and ch == "\\" and i + 1 < n:
                i += 2
                continue
            if quote == "'" and ch == "'" and i + 1 < n and stripped[i + 1] == "'":
                i += 2
                continue
            if ch == quote:
                after = stripped[i + 1 :]
                if after.startswith(":") and (len(after) == 1 or after[1] in {" ", "\t"}):
                    key = str(_parse_scalar(stripped[: i + 1], line_no))
                    if not key:
                        raise FrontmatterParseError(f" (line {line_no}): empty mapping key")
                    return key, after[1:]
                return None
            i += 1
        return None

    colon_idx = stripped.find(":")
    if colon_idx == -1:
        return None
    rest = stripped[colon_idx + 1 :]
    if rest and rest[0] not in {" ", "\t"}:
        return None
    key = stripped[:colon_idx].strip()
    if not key or any(c.isspace() for c in key):
        raise FrontmatterParseError(f" (line {line_no}): invalid mapping key '{key}'")
    return key, rest


def _fold_lines(lines: list[str]) -> str:
    parts: list[str] = []
    prev_kind: str | None = None
    empty_run = 0
    for line in lines:
        if line == "":
            empty_run += 1
            continue
        kind = "more" if line[0] in {" ", "\t"} else "normal"
        if prev_kind is None:
            if empty_run > 0:
                parts.append("\n" * empty_run)
            parts.append(line)
        else:
            if prev_kind == "normal" and kind == "normal":
                parts.append(" " if empty_run == 0 else "\n" * empty_run)
            else:
                parts.append("\n" * (empty_run + 1))
            parts.append(line)
        prev_kind = kind
        empty_run = 0
    return "".join(parts)


def _parse_scalar(raw: str, line_no: int) -> Any:
    val = _strip_inline_comment(raw).strip()
    if not val:
        return ""
    if val[0] == '"':
        chars: list[str] = []
        i = 1
        n = len(val)
        closed = False
        while i < n:
            ch = val[i]
            if ch == "\\":
                if i + 1 >= n:
                    break
                nxt = val[i + 1]
                esc_map = {'"': '"', "\\": "\\", "n": "\n", "t": "\t", "r": "\r", "/": "/"}
                chars.append(esc_map.get(nxt, nxt))
                i += 2
                continue
            if ch == '"':
                closed = True
                i += 1
                break
            chars.append(ch)
            i += 1
        if not closed:
            raise FrontmatterParseError(f" (line {line_no}): unterminated double-quoted string")
        if val[i:].strip():
            raise FrontmatterParseError(f" (line {line_no}): unexpected trailing characters after quoted string")
        return "".join(chars)
    if val[0] == "'":
        chars = []
        i = 1
        n = len(val)
        closed = False
        while i < n:
            ch = val[i]
            if ch == "'":
                if i + 1 < n and val[i + 1] == "'":
                    chars.append("'")
                    i += 2
                    continue
                closed = True
                i += 1
                break
            chars.append(ch)
            i += 1
        if not closed:
            raise FrontmatterParseError(f" (line {line_no}): unterminated single-quoted string")
        if val[i:].strip():
            raise FrontmatterParseError(f" (line {line_no}): unexpected trailing characters after quoted string")
        return "".join(chars)
    if val[0] == "[":
        if not val.endswith("]"):
            raise FrontmatterParseError(f" (line {line_no}): unterminated inline sequence")
        inner = val[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(part, line_no) for part in _split_inline_items(inner, line_no)]
    if val[0] == "{":
        if not val.endswith("}"):
            raise FrontmatterParseError(f" (line {line_no}): unterminated inline mapping")
        inner = val[1:-1].strip()
        if not inner:
            return {}
        out_map: dict[str, Any] = {}
        for part in _split_inline_items(inner, line_no):
            kv = _split_key_value_line(part, line_no)
            if kv is None:
                raise FrontmatterParseError(f" (line {line_no}): invalid inline mapping entry '{part}'")
            k, v = kv
            out_map[k] = _parse_scalar(v, line_no)
        return out_map
    if ": " in val or val.endswith(":"):
        raise FrontmatterParseError(f" (line {line_no}): mapping values are not allowed here")
    if val in {"null", "Null", "NULL", "~"}:
        return None
    if val in {"true", "True", "TRUE"}:
        return True
    if val in {"false", "False", "FALSE"}:
        return False
    return val


def _consume_block_scalar(
    raw_lines: list[str],
    start_idx: int,
    base_indent: int,
    style: str,
    chomp: str,
    explicit_indent: int | None,
    header_line_no: int,
) -> tuple[str, int]:
    n = len(raw_lines)
    k = start_idx
    while k < n and raw_lines[k].strip() == "":
        k += 1

    if k >= n or _leading_spaces(raw_lines[k], k + 2) <= base_indent:
        trailing_empty = k - start_idx
        return ("\n" * trailing_empty if chomp == "+" else ""), k

    first_content_indent = _leading_spaces(raw_lines[k], k + 2)
    if explicit_indent is not None:
        block_indent = base_indent + explicit_indent
        if first_content_indent < block_indent:
            raise FrontmatterParseError(f" (line {k + 2}): block scalar line is less indented than declared")
    else:
        block_indent = first_content_indent

    block_lines: list[str] = []
    m = start_idx
    while m < n:
        rline = raw_lines[m]
        if rline.strip() == "":
            block_lines.append(rline[block_indent:] if len(rline) > block_indent else "")
            m += 1
            continue
        lspaces = _leading_spaces(rline, m + 2)
        if lspaces < block_indent:
            break
        block_lines.append(rline[block_indent:])
        m += 1

    trailing_empty = 0
    while block_lines and block_lines[-1] == "":
        block_lines.pop()
        trailing_empty += 1

    if not block_lines:
        return ("\n" * trailing_empty if chomp == "+" else ""), m

    body_text = "\n".join(block_lines) if style == "|" else _fold_lines(block_lines)
    if chomp == "-":
        return body_text, m
    if chomp == "+":
        return body_text + "\n" + ("\n" * trailing_empty), m
    return body_text + "\n", m


def _consume_plain_continuations(
    raw_lines: list[str],
    start_idx: int,
    min_indent: int,
    first_chunk: str,
) -> tuple[list[str], int]:
    chunks = [first_chunk]
    n = len(raw_lines)
    m = start_idx
    while m < n:
        b = m
        while b < n and raw_lines[b].strip() == "":
            b += 1
        if b >= n:
            break
        nxt_line = raw_lines[b]
        nxt_stripped_raw = nxt_line.lstrip(" ")
        if nxt_stripped_raw.startswith("#"):
            break
        nxt_indent = _leading_spaces(nxt_line, b + 2)
        if nxt_indent < min_indent:
            break
        cont_clean = _strip_inline_comment(nxt_line[nxt_indent:]).strip()
        if not cont_clean:
            break
        if ": " in cont_clean or cont_clean.endswith(":") or cont_clean == "-" or cont_clean.startswith(("- ", "-\t")):
            raise FrontmatterParseError(f" (line {b + 2}): mapping values or sequence items are not allowed here")
        for _ in range(b - m):
            chunks.append("")
        chunks.append(cont_clean)
        m = b + 1
    return chunks, m


def _consume_block_sequence(
    raw_lines: list[str],
    start_idx: int,
    seq_indent: int,
) -> tuple[list[Any], int]:
    items: list[Any] = []
    n = len(raw_lines)
    m = start_idx
    while m < n:
        rline = raw_lines[m]
        if not rline.strip() or rline.lstrip(" ").startswith("#"):
            m += 1
            continue
        cur_indent = _leading_spaces(rline, m + 2)
        if cur_indent < seq_indent:
            break
        if cur_indent > seq_indent:
            raise FrontmatterParseError(f" (line {m + 2}): unexpected indentation inside block sequence")
        cur_stripped = rline[cur_indent:]
        if not (cur_stripped == "-" or cur_stripped.startswith(("- ", "-\t"))):
            if seq_indent == 0:
                break
            raise FrontmatterParseError(f" (line {m + 2}): expected '-' sequence item")
        item_line_no = m + 2
        item_raw = cur_stripped[1:].strip()
        item_clean = _strip_inline_comment(item_raw).strip()
        m += 1
        if not item_clean:
            items.append(None)
        elif item_clean[0] in {'"', "'", "[", "{"}:
            items.append(_parse_scalar(item_clean, item_line_no))
        else:
            if ": " in item_clean or item_clean.endswith(":"):
                raise FrontmatterParseError(f" (line {item_line_no}): mapping values are not allowed here")
            chunks, m = _consume_plain_continuations(raw_lines, m, seq_indent + 1, item_clean)
            if len(chunks) > 1:
                items.append(_fold_lines(chunks))
            else:
                items.append(_parse_scalar(item_clean, item_line_no))
    return items, m


def _parse_mapping_lines(
    raw_lines: list[str],
    start_idx: int,
    base_indent: int,
) -> tuple[dict[str, Any], int]:
    data: dict[str, Any] = {}
    n = len(raw_lines)
    idx = start_idx
    while idx < n:
        rline = raw_lines[idx]
        line_no = idx + 2
        if not rline.strip() or rline.lstrip(" ").startswith("#"):
            idx += 1
            continue
        indent = _leading_spaces(rline, line_no)
        if indent < base_indent:
            break
        if indent > base_indent:
            raise FrontmatterParseError(f" (line {line_no}): unexpected indentation")
        stripped = rline[indent:]
        kv = _split_key_value_line(stripped, line_no)
        if kv is None:
            raise FrontmatterParseError(f" (line {line_no}): expected key: value mapping")
        key, rest = kv
        rest_clean = _strip_inline_comment(rest).strip()

        if rest_clean and rest_clean[0] in {"|", ">"}:
            hm = BLOCK_SCALAR_HEADER_RE.match(rest_clean)
            if not hm:
                raise FrontmatterParseError(f" (line {line_no}): invalid block scalar header '{rest_clean}'")
            style = hm.group(1)
            chomp = hm.group(2) or ""
            explicit_indent = int(hm.group(3)) if hm.group(3) else None
            val, idx = _consume_block_scalar(raw_lines, idx + 1, base_indent, style, chomp, explicit_indent, line_no)
            data[key] = val
            continue

        if not rest_clean:
            m = idx + 1
            while m < n and (not raw_lines[m].strip() or raw_lines[m].lstrip(" ").startswith("#")):
                m += 1
            if m >= n:
                data[key] = None
                idx = m
                continue
            first_line = raw_lines[m]
            first_indent = _leading_spaces(first_line, m + 2)
            first_stripped = first_line[first_indent:]
            if first_indent >= base_indent and (first_stripped == "-" or first_stripped.startswith(("- ", "-\t"))):
                items, idx = _consume_block_sequence(raw_lines, m, first_indent)
                data[key] = items
            elif first_indent <= base_indent:
                data[key] = None
                idx = m
            else:
                if _split_key_value_line(first_stripped, m + 2) is not None:
                    nested, idx = _parse_mapping_lines(raw_lines, m, first_indent)
                    data[key] = nested
                else:
                    first_clean = _strip_inline_comment(first_stripped).strip()
                    if first_clean and first_clean[0] in {'"', "'", "[", "{"}:
                        data[key] = _parse_scalar(first_clean, m + 2)
                        idx = m + 1
                    else:
                        if ": " in first_clean or first_clean.endswith(":"):
                            raise FrontmatterParseError(f" (line {m + 2}): mapping values are not allowed here")
                        chunks, idx = _consume_plain_continuations(raw_lines, m + 1, first_indent, first_clean)
                        data[key] = _fold_lines(chunks) if len(chunks) > 1 else _parse_scalar(first_clean, m + 2)
            continue

        if rest_clean[0] in {"[", "{"}:
            joined = rest_clean
            m = idx + 1
            while not _is_balanced_flow(joined) and m < n:
                nxt = raw_lines[m]
                if not nxt.strip() or nxt.lstrip(" ").startswith("#"):
                    m += 1
                    continue
                nxt_indent = _leading_spaces(nxt, m + 2)
                nxt_clean = _strip_inline_comment(nxt[nxt_indent:]).strip()
                if nxt_indent <= base_indent and not nxt_clean.startswith(("]", "}")):
                    break
                joined = f"{joined} {nxt_clean}"
                m += 1
            data[key] = _parse_scalar(joined, line_no)
            idx = m
            continue

        if rest_clean[0] in {'"', "'"}:
            joined = rest_clean
            m = idx + 1
            while not _is_balanced_flow(joined) and m < n:
                nxt = raw_lines[m]
                if not nxt.strip():
                    m += 1
                    continue
                nxt_indent = _leading_spaces(nxt, m + 2)
                if nxt_indent <= base_indent:
                    break
                joined = f"{joined} {nxt[nxt_indent:].rstrip()}"
                m += 1
            data[key] = _parse_scalar(joined, line_no)
            idx = m
            continue

        if ": " in rest_clean or rest_clean.endswith(":"):
            raise FrontmatterParseError(f" (line {line_no}): mapping values are not allowed here")
        chunks, idx = _consume_plain_continuations(raw_lines, idx + 1, base_indent + 1, rest_clean)
        if len(chunks) > 1:
            data[key] = _fold_lines(chunks)
        else:
            data[key] = _parse_scalar(rest_clean, line_no)
    return data, idx


def parse_frontmatter_yaml(raw_frontmatter: str) -> Any:
    raw_lines = raw_frontmatter.splitlines()
    data, _ = _parse_mapping_lines(raw_lines, 0, 0)
    return data if data else None


def relative(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def add(
    findings: list[Finding],
    severity: str,
    code: str,
    path: Path,
    root: Path,
    message: str,
) -> None:
    findings.append(Finding(severity, code, relative(path, root), message))


def split_frontmatter_raw(text: str) -> tuple[str | None, list[str]]:
    """Splits frontmatter as raw string and body as list of lines."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != FRONTMATTER_BOUNDARY:
        return None, lines
    for index in range(1, len(lines)):
        if lines[index].strip() == FRONTMATTER_BOUNDARY:
            raw_fm = "\n".join(lines[1:index])
            return raw_fm, lines[index + 1 :]
    return "", []


def strip_code_from_lines(lines: list[str]) -> list[str]:
    """Removes fenced code blocks and inline code spans from body lines."""
    cleaned: list[str] = []
    in_fence = False
    fence_marker = ""
    for line in lines:
        m = FENCED_CODE_RE.match(line)
        if m:
            marker = m.group(1)
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif marker == fence_marker:
                in_fence = False
                fence_marker = ""
            cleaned.append("")
            continue
        if in_fence:
            cleaned.append("")
        else:
            cleaned.append(INLINE_CODE_RE.sub("", line))
    return cleaned


def validate_host_absolute_paths(
    path: Path, text: str, root: Path, findings: list[Finding]
) -> None:
    raw_fm, body_lines = split_frontmatter_raw(text)
    segments: list[tuple[str, str]] = []
    if raw_fm:
        segments.append(("frontmatter", raw_fm))
    segments.append(("body", "\n".join(strip_code_from_lines(body_lines))))

    seen: set[str] = set()
    for location, blob in segments:
        for pattern in HOST_ABS_PATH_PATTERNS:
            for match in pattern.finditer(blob):
                hit = match.group(0)
                if hit in seen:
                    continue
                seen.add(hit)
                add(
                    findings,
                    "error",
                    "host-absolute-path",
                    path,
                    root,
                    f"Host-absolute filesystem path detected in {location}: {hit} (use relative paths instead).",
                )


def validate_concept(
    path: Path, root: Path, findings: list[Finding]
) -> None:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        add(findings, "error", "encoding", path, root, "File is not valid UTF-8.")
        return

    validate_host_absolute_paths(path, text, root, findings)

    raw_frontmatter, _ = split_frontmatter_raw(text)
    if raw_frontmatter is None:
        add(
            findings,
            "error",
            "missing-frontmatter",
            path,
            root,
            "Concept document must start with YAML frontmatter (---).",
        )
        return
    if not raw_frontmatter.strip():
        add(
            findings,
            "error",
            "invalid-frontmatter",
            path,
            root,
            "Frontmatter is empty or has no closing boundary.",
        )
        return

    try:
        data = parse_frontmatter_yaml(raw_frontmatter)
    except FrontmatterParseError as exc:
        add(
            findings,
            "error",
            "yaml-syntax-error",
            path,
            root,
            f"YAML frontmatter syntax error{exc}",
        )
        return

    if not isinstance(data, dict):
        add(
            findings,
            "error",
            "invalid-frontmatter-structure",
            path,
            root,
            "Frontmatter must parse into a YAML key-value mapping.",
        )
        return

    type_val = data.get("type")
    if not type_val or str(type_val).strip() in {"null", "None", "~", ""}:
        add(
            findings,
            "error",
            "missing-type",
            path,
            root,
            "Frontmatter must contain a non-empty 'type' field.",
        )


def validate_index(
    path: Path, root: Path, is_root: bool, findings: list[Finding]
) -> str:
    text = path.read_text(encoding="utf-8")
    validate_host_absolute_paths(path, text, root, findings)
    raw_frontmatter, body = split_frontmatter_raw(text)
    if raw_frontmatter is not None:
        if not is_root:
            add(
                findings,
                "error",
                "index-frontmatter",
                path,
                root,
                "Subdirectory index.md must not have frontmatter.",
            )
        else:
            try:
                data = parse_frontmatter_yaml(raw_frontmatter)
                if not isinstance(data, dict) or set(data.keys()) - {"okf_version"}:
                    add(
                        findings,
                        "error",
                        "index-frontmatter",
                        path,
                        root,
                        "Root index.md frontmatter may only specify okf_version: '0.1'.",
                    )
            except FrontmatterParseError as exc:
                add(
                    findings,
                    "error",
                    "yaml-syntax-error",
                    path,
                    root,
                    f"Root index.md YAML frontmatter syntax error{exc}",
                )

    for line_number, line in enumerate(strip_code_from_lines(body), 1):
        if re.match(r"^\s*[-*]\s+", line) and LINK_RE.search(line):
            if " - " not in line:
                add(
                    findings,
                    "warning",
                    "index-description",
                    path,
                    root,
                    f"Linked index entry on body line {line_number} has no description.",
                )
    return text


def validate_log(path: Path, root: Path, findings: list[Finding]) -> None:
    text = path.read_text(encoding="utf-8")
    validate_host_absolute_paths(path, text, root, findings)
    raw_frontmatter, body = split_frontmatter_raw(text)
    if raw_frontmatter is not None:
        add(
            findings,
            "error",
            "log-frontmatter",
            path,
            root,
            "log.md must not have frontmatter.",
        )

    dates: list[date] = []
    for line_number, line in enumerate(strip_code_from_lines(body), 1):
        if match := DATE_HEADING_RE.match(line):
            try:
                dates.append(date.fromisoformat(match.group(1)))
            except ValueError:
                add(
                    findings,
                    "error",
                    "log-date",
                    path,
                    root,
                    f"Invalid ISO date on body line {line_number}.",
                )
        elif re.match(r"^\s*[-*]\s+", line) and not LOG_ENTRY_RE.match(line):
            add(
                findings,
                "warning",
                "log-entry",
                path,
                root,
                f"Unrecognized log entry prefix on body line {line_number}.",
            )

    if dates != sorted(dates, reverse=True):
        add(
            findings,
            "error",
            "log-order",
            path,
            root,
            "Date headings must be in reverse chronological order.",
        )


def link_target(link: str, from_path: Path, root: Path) -> Path | None:
    if re.match(r"^[a-z][a-z0-9+.-]*:", link, re.IGNORECASE) or link.startswith("#"):
        return None
    clean = link.split("#", 1)[0].split("?", 1)[0].strip()
    if not clean:
        return None
    if clean.startswith("/"):
        parts = Path(clean.lstrip("/")).parts
        if parts and parts[0] == root.name:
            parts = parts[1:]
        return root.joinpath(*parts)
    return from_path.parent / clean


def validate_links_and_orphans(
    markdown_files: list[Path], root: Path, findings: list[Finding]
) -> None:
    indexed_concepts: set[Path] = set()
    linked_indexes: set[Path] = {(root / "index.md").resolve()}

    for md_path in markdown_files:
        if md_path.name == "log.md":
            continue
        try:
            text = md_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue

        _, body_lines = split_frontmatter_raw(text)
        body_clean = "\n".join(strip_code_from_lines(body_lines))

        for link in LINK_RE.findall(body_clean):
            target = link_target(link, md_path, root)
            if target is None:
                continue
            normalized = target.resolve(strict=False)
            try:
                normalized.relative_to(root.resolve())
            except ValueError:
                continue
            if not normalized.exists():
                add(
                    findings,
                    "warning",
                    "broken-link",
                    md_path,
                    root,
                    f"Unresolved internal link: {link}",
                )
            elif md_path.name == "index.md" and normalized.suffix.lower() == ".md":
                if normalized.name == "index.md":
                    linked_indexes.add(normalized)
                elif normalized.name != "log.md":
                    indexed_concepts.add(normalized)

    for md_path in markdown_files:
        if md_path.name == "index.md":
            if md_path.resolve() not in linked_indexes:
                add(
                    findings,
                    "error",
                    "orphan-index",
                    md_path,
                    root,
                    "Subdirectory index.md is not linked from any parent index.md.",
                )
        elif md_path.name != "log.md":
            if md_path.resolve() not in indexed_concepts:
                add(
                    findings,
                    "error",
                    "orphan-concept",
                    md_path,
                    root,
                    "Concept is not linked from any index.md.",
                )


def validate(root: Path) -> list[Finding]:
    findings: list[Finding] = []
    if not root.is_dir():
        return [
            Finding("error", "bundle-root", str(root), "Bundle root is not a directory.")
        ]

    markdown_files = [
        p
        for p in sorted(root.rglob("*.md"))
        if not any(part.startswith(".") for part in p.relative_to(root).parts)
    ]
    root_index = root / "index.md"
    root_log = root / "log.md"

    if not root_index.is_file():
        findings.append(
            Finding("error", "missing-root-index", "index.md", "Root index.md is missing.")
        )
    if not root_log.is_file():
        findings.append(
            Finding("error", "missing-root-log", "log.md", "Root log.md is missing.")
        )

    for path in markdown_files:
        if path.name == "index.md":
            validate_index(path, root, path == root_index, findings)
        elif path.name == "log.md":
            validate_log(path, root, findings)
        else:
            validate_concept(path, root, findings)

    validate_links_and_orphans(markdown_files, root, findings)
    return findings


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle_root", type=Path)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()

    root = args.bundle_root.expanduser().resolve()
    findings = validate(root)
    errors = sum(item.severity == "error" for item in findings)
    warnings = sum(item.severity == "warning" for item in findings)

    if args.as_json:
        print(
            json.dumps(
                {
                    "bundle_root": str(root),
                    "errors": errors,
                    "warnings": warnings,
                    "findings": [asdict(item) for item in findings],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for item in findings:
            print(
                f"{item.severity.upper()} [{item.code}] "
                f"{item.path}: {item.message}"
            )
        print(f"OKF validation: {errors} error(s), {warnings} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
