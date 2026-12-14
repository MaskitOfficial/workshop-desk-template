#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Search, navigate, and query Open Knowledge Format (OKF) v0.1 bundles."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


FRONTMATTER_BOUNDARY = "---"
BLOCK_SCALAR_HEADER_RE = re.compile(r"^([|>])([+-])?(\d+)?$")
LINK_RE = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)")
FENCED_CODE_RE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE_RE = re.compile(r"`[^`]+`")


class FrontmatterParseError(ValueError):
    """Raised when YAML frontmatter cannot be parsed."""


@dataclass
class ConceptMetadata:
    path: str
    concept_id: str
    type: str = ""
    title: str = ""
    description: str = ""
    tags: list[str] = field(default_factory=list)
    timestamp: str = ""
    resource: str = ""
    internal_links: list[str] = field(default_factory=list)
    custom_props: dict[str, str] = field(default_factory=dict)


@dataclass
class SearchMatch:
    concept: ConceptMetadata
    score: int
    matched_fields: list[str]
    snippet: str = ""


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


def parse_frontmatter_yaml(raw_fm: str) -> Any:
    raw_lines = raw_fm.splitlines()
    data, _ = _parse_mapping_lines(raw_lines, 0, 0)
    return data if data else None


def split_frontmatter_raw(text: str) -> tuple[str | None, list[str]]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != FRONTMATTER_BOUNDARY:
        return None, lines
    for index in range(1, len(lines)):
        if lines[index].strip() == FRONTMATTER_BOUNDARY:
            raw_fm = "\n".join(lines[1:index])
            return raw_fm, lines[index + 1 :]
    return "", []


def strip_code_from_lines(lines: list[str]) -> list[str]:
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


def resolve_link_to_concept_id(target: str, from_path: Path, root: Path) -> str | None:
    target_clean = target.split("#", 1)[0].split("?", 1)[0].strip()
    if not target_clean or re.match(r"^[a-z][a-z0-9+.-]*:", target_clean):
        return None
    if target_clean.startswith("/"):
        parts = Path(target_clean.lstrip("/")).parts
        if parts and parts[0] == root.name:
            parts = parts[1:]
        resolved = root.joinpath(*parts)
    else:
        resolved = (from_path.parent / target_clean).resolve()

    try:
        rel = resolved.relative_to(root.resolve()).as_posix()
        return rel[:-3] if rel.endswith(".md") else rel
    except ValueError:
        return None


def parse_concept(path: Path, root: Path) -> ConceptMetadata | None:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None

    rel_path = path.relative_to(root).as_posix()
    concept_id = rel_path[:-3] if rel_path.endswith(".md") else rel_path

    raw_fm, body_lines = split_frontmatter_raw(text)
    metadata = ConceptMetadata(path=rel_path, concept_id=concept_id)

    if raw_fm:
        try:
            data = parse_frontmatter_yaml(raw_fm)
            if isinstance(data, dict):
                def _clean_str(val: Any) -> str:
                    return "" if val is None else str(val).strip()

                metadata.type = _clean_str(data.get("type"))
                metadata.title = _clean_str(data.get("title"))
                metadata.description = _clean_str(data.get("description"))
                tags_raw = data.get("tags", [])
                metadata.tags = (
                    [str(t) for t in tags_raw if t is not None]
                    if isinstance(tags_raw, list)
                    else ([_clean_str(tags_raw)] if tags_raw else [])
                )
                metadata.timestamp = _clean_str(data.get("timestamp"))
                metadata.resource = _clean_str(data.get("resource"))
                for k, v in data.items():
                    if k not in {"type", "title", "description", "tags", "timestamp", "resource"}:
                        metadata.custom_props[k] = "" if v is None else str(v)
        except Exception:
            pass

    body_clean = "\n".join(strip_code_from_lines(body_lines))
    resolved_links: list[str] = []
    for _, target in LINK_RE.findall(body_clean):
        cid = resolve_link_to_concept_id(target, path, root)
        if cid:
            resolved_links.append(cid)
    metadata.internal_links = resolved_links
    return metadata


def load_all_concepts(root: Path) -> list[tuple[Path, ConceptMetadata]]:
    concepts: list[tuple[Path, ConceptMetadata]] = []
    for md_file in sorted(root.rglob("*.md")):
        if any(part.startswith(".") for part in md_file.relative_to(root).parts):
            continue
        if md_file.name in {"index.md", "log.md"}:
            continue
        parsed = parse_concept(md_file, root)
        if parsed:
            concepts.append((md_file, parsed))
    return concepts


def normalize_query_concept_id(target: str, root: Path) -> str:
    cid = resolve_link_to_concept_id(target, root / "placeholder.md", root)
    if cid:
        return cid
    clean = target.strip().lstrip("/").replace(".md", "")
    if clean.startswith(root.name + "/"):
        clean = clean[len(root.name) + 1 :]
    return clean


def find_backlinks(concepts: list[tuple[Path, ConceptMetadata]], target_path: str, root: Path) -> list[ConceptMetadata]:
    target_cid = normalize_query_concept_id(target_path, root)
    matches: list[ConceptMetadata] = []
    for _, meta in concepts:
        for link_cid in meta.internal_links:
            if link_cid == target_cid:
                matches.append(meta)
                break
    return matches


def build_sitemap_tree(root: Path) -> dict:
    def traverse_index(index_path: Path) -> dict:
        node = {
            "path": index_path.relative_to(root).as_posix(),
            "categories": {},
            "sub_indexes": [],
        }
        try:
            text = index_path.read_text(encoding="utf-8")
        except Exception:
            return node

        _, body_lines = split_frontmatter_raw(text)
        current_category = "General"
        for line in strip_code_from_lines(body_lines):
            line_str = line.strip()
            if line_str.startswith("#"):
                current_category = line_str.lstrip("#").strip()
                if current_category not in node["categories"]:
                    node["categories"][current_category] = []
            elif re.match(r"^[-*]\s+", line_str):
                for match in LINK_RE.finditer(line_str):
                    title = match.group(1)
                    target = match.group(2)
                    target_clean = target.split("#", 1)[0].split("?", 1)[0].strip()
                    desc = ""
                    if " - " in line_str:
                        desc = line_str.split(" - ", 1)[1].strip()
                    item = {"title": title, "path": target, "description": desc}
                    if Path(target_clean).name == "index.md" and target_clean != "index.md":
                        if target_clean.startswith("/"):
                            parts = Path(target_clean.lstrip("/")).parts
                            if parts and parts[0] == root.name:
                                parts = parts[1:]
                            sub_path = root.joinpath(*parts).resolve()
                        else:
                            sub_path = (index_path.parent / target_clean).resolve()
                        if sub_path.is_file() and sub_path != index_path:
                            node["sub_indexes"].append(traverse_index(sub_path))
                    else:
                        if current_category not in node["categories"]:
                            node["categories"][current_category] = []
                        node["categories"][current_category].append(item)
        return node

    root_index = root / "index.md"
    if root_index.is_file():
        return traverse_index(root_index)
    return {"path": "", "categories": {}, "sub_indexes": []}


def print_sitemap_tree(tree: dict, indent: int = 0) -> None:
    prefix = "  " * indent
    path_name = tree.get("path", "index.md")
    print(f"{prefix}📂 {path_name}")
    for cat, items in tree.get("categories", {}).items():
        if items:
            print(f"{prefix}  📁 [{cat}]")
            for item in items:
                print(f"{prefix}    📄 {item['title']} ({item['path']}) - {item['description']}")
    for sub in tree.get("sub_indexes", []):
        print_sitemap_tree(sub, indent + 1)


def search_concepts(
    concepts: list[tuple[Path, ConceptMetadata]],
    query: str | None,
    concept_type: str | None,
    tag: str | None,
) -> list[SearchMatch]:
    results: list[SearchMatch] = []
    q = query.lower() if query else None
    t = concept_type.lower() if concept_type else None
    tg = tag.lower() if tag else None

    for path, meta in concepts:
        matched_fields: list[str] = []
        score = 0

        if t:
            if t in meta.type.lower():
                matched_fields.append("type")
                score += 10
            else:
                continue

        if tg:
            if any(tg in item.lower() for item in meta.tags):
                matched_fields.append("tag")
                score += 10
            else:
                continue

        snippet = ""
        if q:
            q_match = False
            if q in meta.title.lower():
                matched_fields.append("title")
                score += 20
                q_match = True
            if q in meta.concept_id.lower():
                matched_fields.append("concept_id")
                score += 15
                q_match = True
            if q in meta.description.lower():
                matched_fields.append("description")
                score += 10
                q_match = True
            if any(q in item.lower() for item in meta.tags):
                matched_fields.append("tags")
                score += 10
                q_match = True

            try:
                content = path.read_text(encoding="utf-8")
                lines = content.splitlines()
                for line in lines:
                    if q in line.lower() and not line.startswith("---"):
                        if "body" not in matched_fields:
                            matched_fields.append("body")
                            score += 5
                            q_match = True
                        if not snippet:
                            snippet = line.strip()
            except Exception:
                pass

            if not q_match:
                continue
        else:
            score += 1

        results.append(SearchMatch(concept=meta, score=score, matched_fields=matched_fields, snippet=snippet))

    results.sort(key=lambda m: m.score, reverse=True)
    return results


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle_root", type=Path, nargs="?", default=Path("."))
    parser.add_argument("-q", "--query", help="Keyword to search across titles, descriptions, tags, IDs, and bodies")
    parser.add_argument("-t", "--type", help="Filter by ConceptType")
    parser.add_argument("--tag", help="Filter by frontmatter tag")
    parser.add_argument("--links-to", help="Find all concepts that link to the specified target path or Concept ID")
    parser.add_argument("--sitemap", "--tree", action="store_true", help="Display hierarchical sitemap tree of index.md files")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Output results in JSON format")

    args = parser.parse_args()
    root = args.bundle_root.expanduser().resolve()

    if not root.is_dir():
        print(f"Error: Bundle root directory not found: {root}", file=sys.stderr)
        return 1

    if args.sitemap:
        tree = build_sitemap_tree(root)
        if args.as_json:
            print(json.dumps(tree, ensure_ascii=False, indent=2))
        else:
            print(f"=== OKF Sitemap Tree ({root.name}) ===")
            print_sitemap_tree(tree)
        return 0

    concepts = load_all_concepts(root)

    if args.links_to:
        backlinks = find_backlinks(concepts, args.links_to, root)
        if args.as_json:
            print(json.dumps([asdict(b) for b in backlinks], ensure_ascii=False, indent=2))
        else:
            print(f"=== Inbound References (Backlinks to '{args.links_to}') [{len(backlinks)} found] ===")
            for b in backlinks:
                print(f"- [{b.title or b.concept_id}](./{b.path}) (type: {b.type}) - {b.description}")
        return 0

    results = search_concepts(concepts, args.query, args.type, args.tag)

    if args.as_json:
        data = {
            "bundle_root": str(root),
            "total_matches": len(results),
            "results": [
                {
                    "concept_id": r.concept.concept_id,
                    "path": r.concept.path,
                    "type": r.concept.type,
                    "title": r.concept.title,
                    "description": r.concept.description,
                    "tags": r.concept.tags,
                    "timestamp": r.concept.timestamp,
                    "matched_fields": r.matched_fields,
                    "score": r.score,
                    "snippet": r.snippet,
                    "internal_links": r.concept.internal_links,
                }
                for r in results
            ],
        }
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(f"=== OKF Search Results [{len(results)} matches in {root.name}] ===")
        for r in results:
            c = r.concept
            print(f"\n• [{c.title or c.concept_id}](./{c.path})")
            print(f"  Concept ID : {c.concept_id}")
            print(f"  Type       : {c.type or '(unspecified)'}")
            if c.tags:
                print(f"  Tags       : {', '.join(c.tags)}")
            if c.description:
                print(f"  Description: {c.description}")
            if r.snippet:
                print(f"  Snippet    : {r.snippet}")
            if c.internal_links:
                print(f"  Outbound   : {', '.join(c.internal_links[:4])}{'...' if len(c.internal_links) > 4 else ''}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
