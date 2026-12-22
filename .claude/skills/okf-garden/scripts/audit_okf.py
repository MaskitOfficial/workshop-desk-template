#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml==6.0.5"]
# ///
"""OKF v0.3 bundle health audit and inbound backlink tracer.

Delegates standard OKF v0.3 conformance checks to okf-generate/scripts/validate.py
and layers advisory 4-axis gardening diagnostics plus inbound backlink lookup
(--links-to) using PyYAML.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import unicodedata
import urllib.parse
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import yaml

FRONTMATTER_BOUNDARY = "---"
FENCE_OPEN_RE = re.compile(r"^(?:[ \t]*>[ \t]*)*[ \t]*(`{3,}|~{3,})(.*)$")
FENCE_CLOSE_RE = re.compile(r"^(?:[ \t]*>[ \t]*)*[ \t]*(`{3,}|~{3,})[ \t]*$")
URI_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]{1,}:")
DATE_ONLY_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})$")
DATE_PREFIX_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")
DATED_CALLOUT_RE = re.compile(r"(?:\b20\d{2}[-./]\d{2}[-./]\d{2}\b|\b\d{1,2}/\d{1,2}\b)")
TRACKING_SUBDIR_RE = re.compile(r"^tracking/\d{4}-\d{2}$")
INDEX_BULLET_RE = re.compile(r"^\s*[-*]\s+\[[^\]]+\]\([^)]+\)\s*(?:[-–—:]\s*)?(.*)$")
LOG_ENTRY_RE = re.compile(r"^\s*[-*]\s+(.*)$")
MD_LINK_URL_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
BARE_URL_RE = re.compile(r"https?://\S+")
ASCII_PUNCT = set("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")
CLUTTER_DOTFILES = {".DS_Store", ".Spotlight-V100", ".Trashes"}
CLUTTER_NAMES = {"Thumbs.db", "desktop.ini"}
HOST_ABS_LINK_PATTERNS = [
    re.compile(r"^[A-Za-z]:[\\/]"),
    re.compile(r"^\\\\"),
    re.compile(r"^file://", re.IGNORECASE),
    re.compile(r"^/(?:Users|home|mnt|Volumes|private|var|tmp|etc)(?:/|$)"),
]
LOCALE_PENDING_PATTERNS = {
    "en": r"\b(?:TBD|TODO|FIXME|PENDING|UNCONFIRMED|NEEDS[ -]REVIEW)\b",
    "ko": (
        r"(?:\ubbf8\uc815|\ubbf8\ud655\uc778|\ud655\uc778\s*\ud544\uc694|"
        r"\ub300\uae30\s*\uc911|\ucd94\ud6c4\s*\ud655\uc815|\bTBD\b|\bTODO\b)"
    ),
}


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _path_key(path: Path) -> str:
    return _nfc(str(path.resolve(strict=False)))


def _relative(path: Path, root: Path) -> str:
    return _nfc(path.relative_to(root).as_posix())


def _is_symlink_or_reparse(path: Path) -> bool:
    if path.is_symlink():
        return True
    try:
        st = os.lstat(path)
        attrs = getattr(st, "st_file_attributes", 0)
        if attrs & 0x400:
            return True
    except OSError:
        return False
    return False


def _is_host_absolute(raw: str) -> bool:
    s = raw.strip()
    return any(p.search(s) for p in HOST_ABS_LINK_PATTERNS)


def _find_validator(explicit: Path | None) -> Path | None:
    if explicit is not None:
        return explicit if explicit.is_file() else None
    here = Path(__file__).resolve()
    candidate = here.parent.parent.parent / "okf-generate" / "scripts" / "validate.py"
    if candidate.is_file():
        return candidate
    return None


def _run_official_validator(validator: Path, bundle_root: Path) -> dict[str, Any]:
    proc = subprocess.run(
        [sys.executable, "-B", str(validator), str(bundle_root), "--json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode == 2:
        raise RuntimeError(proc.stderr.strip() or f"validate.py exited with code 2")
    try:
        data = json.loads(proc.stdout)
    except Exception as exc:
        raise RuntimeError(
            f"Failed to parse validate.py JSON output (exit={proc.returncode}): "
            f"{proc.stderr.strip() or proc.stdout[:200]}"
        ) from exc
    return {
        "bundle": data.get("bundle", str(bundle_root)),
        "okf_version": data.get("okf_version"),
        "files_checked": int(data.get("files_checked", 0)),
        "errors": int(data.get("errors", 0)),
        "warnings": int(data.get("warnings", 0)),
        "info": int(data.get("info", 0)),
        "findings": data.get("findings", []),
    }


def _walk_bundle(root: Path) -> tuple[list[Path], list[str], list[Path]]:
    md_files: list[Path] = []
    non_md_clutter: list[str] = []
    all_dirs: list[Path] = [root]

    def _scan(directory: Path) -> None:
        try:
            entries = sorted(os.scandir(directory), key=lambda e: e.name)
        except OSError:
            return
        for entry in entries:
            p = Path(entry.path)
            name = entry.name
            if _is_symlink_or_reparse(p):
                continue
            if entry.is_dir(follow_symlinks=False):
                if name.startswith("."):
                    continue
                all_dirs.append(p)
                _scan(p)
            elif entry.is_file(follow_symlinks=False):
                if name in CLUTTER_DOTFILES or name in CLUTTER_NAMES:
                    non_md_clutter.append(_relative(p, root))
                elif name.startswith("."):
                    continue
                elif name.lower().endswith(".md"):
                    md_files.append(p)
                else:
                    non_md_clutter.append(_relative(p, root))

    _scan(root)
    md_files.sort(key=lambda p: _relative(p, root))
    return md_files, sorted(non_md_clutter), all_dirs


def _split_frontmatter(text: str) -> tuple[dict[str, Any] | None, list[str], int]:
    """Return (parsed_yaml_mapping_or_None, body_lines, body_start_line_1based)."""
    lines = text.replace("\r\n", "\n").splitlines()
    if not lines or lines[0].strip() != FRONTMATTER_BOUNDARY:
        return None, lines, 1
    for i in range(1, len(lines)):
        if lines[i].strip() == FRONTMATTER_BOUNDARY:
            raw_fm = "\n".join(lines[1:i])
            try:
                loaded = yaml.safe_load(raw_fm)
            except yaml.YAMLError:
                loaded = None
            meta = loaded if isinstance(loaded, dict) else None
            return meta, lines[i + 1 :], i + 2
    return None, lines, 1


def _find_matching_backticks(line: str, start: int, run_len: int) -> int:
    n = len(line)
    j = start
    while j < n:
        if line[j] == "`":
            k = j
            while k < n and line[k] == "`":
                k += 1
            if (k - j) == run_len:
                return j
            j = k
        else:
            j += 1
    return -1


def _mask_inline_code_line(line: str) -> str:
    out: list[str] = []
    i = 0
    n = len(line)
    bracket_depth = 0
    while i < n:
        ch = line[i]
        if ch == "\\" and i + 1 < n:
            out.append(line[i : i + 2])
            i += 2
            continue
        if ch == "`":
            run_end = i
            while run_end < n and line[run_end] == "`":
                run_end += 1
            run_len = run_end - i
            close_idx = _find_matching_backticks(line, run_end, run_len)
            if close_idx != -1:
                if bracket_depth > 0:
                    out.append("CODE")
                i = close_idx + run_len
                continue
            out.append(line[i:run_end])
            i = run_end
            continue
        if ch == "[":
            bracket_depth += 1
            out.append(ch)
        elif ch == "]":
            if bracket_depth > 0:
                bracket_depth -= 1
            out.append(ch)
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _strip_code_lines(lines: list[str]) -> list[tuple[int, str]]:
    """Return list of (0-based line offset, masked line) skipping fenced blocks."""
    cleaned: list[tuple[int, str]] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    for idx, line in enumerate(lines):
        if not in_fence:
            m = FENCE_OPEN_RE.match(line)
            if m:
                marker = m.group(1)
                info = m.group(2)
                if marker[0] == "~" or "`" not in info:
                    in_fence = True
                    fence_char = marker[0]
                    fence_len = len(marker)
                    continue
            cleaned.append((idx, _mask_inline_code_line(line)))
        else:
            mc = FENCE_CLOSE_RE.match(line)
            if mc:
                close_marker = mc.group(1)
                if close_marker[0] == fence_char and len(close_marker) >= fence_len:
                    in_fence = False
                    fence_char = ""
                    fence_len = 0
    return cleaned


def _unescape_dest(raw_dest: str) -> str:
    if _is_host_absolute(raw_dest):
        return raw_dest
    out: list[str] = []
    i = 0
    n = len(raw_dest)
    while i < n:
        if raw_dest[i] == "\\" and i + 1 < n and raw_dest[i + 1] in ASCII_PUNCT:
            out.append(raw_dest[i + 1])
            i += 2
        else:
            out.append(raw_dest[i])
            i += 1
    return "".join(out)


def _extract_markdown_links(line: str) -> list[tuple[str, str]]:
    results: list[tuple[str, str]] = []
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "!" and i + 1 < n and line[i + 1] == "[":
            i += 2
            continue
        if ch == "[":
            j = i + 1
            bdepth = 1
            while j < n and bdepth > 0:
                if line[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if line[j] == "[":
                    bdepth += 1
                elif line[j] == "]":
                    bdepth -= 1
                j += 1
            if bdepth != 0 or j >= n or line[j] != "(":
                i += 1
                continue
            label = line[i + 1 : j - 1]
            p = j + 1
            while p < n and line[p] in {" ", "\t"}:
                p += 1
            if p >= n:
                i += 1
                continue
            raw_dest = ""
            closed_ok = False
            end_idx = -1
            if line[p] == "<":
                q = p + 1
                while q < n and line[q] != ">":
                    if line[q] == "\\" and q + 1 < n and line[q + 1] in ASCII_PUNCT:
                        q += 2
                        continue
                    q += 1
                if q < n and line[q] == ">":
                    raw_dest = line[p + 1 : q].strip()
                    q += 1
                    while q < n and line[q] in {" ", "\t"}:
                        q += 1
                    if q < n and line[q] in {'"', "'"}:
                        qt = line[q]
                        q += 1
                        while q < n and line[q] != qt:
                            if line[q] == "\\" and q + 1 < n:
                                q += 2
                                continue
                            q += 1
                        if q < n:
                            q += 1
                        while q < n and line[q] in {" ", "\t"}:
                            q += 1
                    if q < n and line[q] == ")":
                        closed_ok = True
                        end_idx = q + 1
            else:
                q = p
                pdepth = 0
                dest_end = p
                while q < n:
                    c = line[q]
                    if c == "\\" and q + 1 < n and line[q + 1] in ASCII_PUNCT:
                        q += 2
                        continue
                    if c == "(":
                        pdepth += 1
                        q += 1
                        continue
                    if c == ")":
                        if pdepth == 0:
                            dest_end = q
                            closed_ok = True
                            end_idx = q + 1
                            break
                        pdepth -= 1
                        q += 1
                        continue
                    if c in {" ", "\t"} and pdepth == 0:
                        dest_end = q
                        t = q
                        while t < n and line[t] in {" ", "\t"}:
                            t += 1
                        if t < n and line[t] in {'"', "'"}:
                            qt = line[t]
                            t += 1
                            while t < n and line[t] != qt:
                                if line[t] == "\\" and t + 1 < n:
                                    t += 2
                                    continue
                                t += 1
                            if t < n:
                                t += 1
                            while t < n and line[t] in {" ", "\t"}:
                                t += 1
                        if t < n and line[t] == ")":
                            closed_ok = True
                            end_idx = t + 1
                        break
                    q += 1
                raw_dest = line[p:dest_end].strip()
            if closed_ok and raw_dest:
                results.append((label, _unescape_dest(raw_dest)))
                i = end_idx
                continue
        i += 1
    return results


def _resolve_bundle_target(raw_dest: str, from_file: Path, bundle_root: Path) -> Path | None:
    s = raw_dest.strip()
    if not s or s.startswith("#") or s.startswith("//") or _is_host_absolute(s) or URI_SCHEME_RE.match(s):
        return None
    clean = urllib.parse.unquote(s.split("#", 1)[0].split("?", 1)[0]).strip()
    if not clean or _is_host_absolute(clean):
        return None
    clean = _nfc(clean)
    if clean.startswith("/"):
        candidate = Path(os.path.normpath(bundle_root / clean.lstrip("/")))
    else:
        candidate = Path(os.path.normpath(from_file.parent / clean))
    try:
        candidate.resolve(strict=False).relative_to(bundle_root.resolve())
    except ValueError:
        return None
    return candidate.resolve(strict=False)


def _extract_frontmatter_refs(meta: dict[str, Any] | None) -> list[tuple[str, str]]:
    """Return list of (kind, raw_path) from superseded_by and sources."""
    if not meta:
        return []
    refs: list[tuple[str, str]] = []
    sup = meta.get("superseded_by")
    if isinstance(sup, str) and sup.strip():
        refs.append(("superseded_by", sup.strip()))
    sources = meta.get("sources")
    if isinstance(sources, list):
        for item in sources:
            if isinstance(item, dict):
                res = item.get("resource")
                if isinstance(res, str) and res.strip():
                    refs.append(("source", res.strip()))
            elif isinstance(item, str) and item.strip():
                refs.append(("source", item.strip()))
    elif isinstance(sources, str) and sources.strip():
        refs.append(("source", sources.strip()))
    return refs


def _parse_rfc3339_or_date_utc(raw: Any) -> datetime | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        if raw.tzinfo is None:
            return raw.replace(tzinfo=timezone.utc)
        return raw.astimezone(timezone.utc)
    if isinstance(raw, date):
        return datetime(raw.year, raw.month, raw.day, tzinfo=timezone.utc)
    s = str(raw).strip()
    if not s:
        return None
    if DATE_ONLY_RE.match(s):
        try:
            d = date.fromisoformat(s)
            return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
        except ValueError:
            return None
    try:
        iso = s[:-1] + "+00:00" if s.endswith(("Z", "z")) else s
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            return None
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _parse_any_date(raw: Any) -> date | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    s = str(raw).strip()
    m = DATE_PREFIX_RE.match(s)
    if not m:
        return None
    try:
        return date.fromisoformat(m.group(1))
    except ValueError:
        return None


def _visible_text_len(text: str) -> int:
    s = MD_LINK_URL_RE.sub(r"\1", text)
    s = BARE_URL_RE.sub("", s)
    return len(" ".join(s.split()))


def _detect_preamble_bloat(body_lines: list[str]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    n = len(body_lines)

    def _measure_quote(start: int) -> tuple[int, int, int, str]:
        end = start
        quote_lines: list[str] = []
        while end < n:
            s = body_lines[end].strip()
            if s.startswith(">"):
                quote_lines.append(s.lstrip(">").strip())
                end += 1
            else:
                break
        vis_chars = sum(_visible_text_len(ql) for ql in quote_lines)
        return len(quote_lines), vis_chars, end, "\n".join(quote_lines)

    idx = 0
    while idx < n and not body_lines[idx].strip():
        idx += 1
    if idx < n and body_lines[idx].lstrip().startswith("# "):
        idx += 1
        while idx < n and not body_lines[idx].strip():
            idx += 1
    if idx < n and body_lines[idx].lstrip().startswith(">"):
        q_lines, q_chars, next_idx, _ = _measure_quote(idx)
        if q_lines > 5 or q_chars > 500:
            issues.append({"location": "top-preamble", "lines": q_lines, "visible_chars": q_chars})
        idx = next_idx

    i = idx
    while i < n:
        if body_lines[i].lstrip().startswith("## "):
            j = i + 1
            while j < n and not body_lines[j].strip():
                j += 1
            if j < n and body_lines[j].lstrip().startswith(">"):
                q_lines, q_chars, end_j, q_text = _measure_quote(j)
                if DATED_CALLOUT_RE.search(q_text) and (q_lines > 5 or q_chars > 500):
                    issues.append(
                        {
                            "location": f"h2-callout:{body_lines[i].strip()[:40]}",
                            "lines": q_lines,
                            "visible_chars": q_chars,
                        }
                    )
                i = end_j
                continue
        i += 1
    return issues


def _resolve_cli_target(bundle_root: Path, raw_target: str) -> Path:
    s = _nfc(raw_target.strip())
    if s.startswith("/"):
        return Path(os.path.normpath(bundle_root / s.lstrip("/"))).resolve(strict=False)
    direct = Path(os.path.normpath(bundle_root / s)).resolve(strict=False)
    if direct.exists():
        return direct
    prefix = bundle_root.name + "/"
    if s.startswith(prefix):
        stripped = Path(os.path.normpath(bundle_root / s[len(prefix) :])).resolve(strict=False)
        if stripped.exists():
            return stripped
    return direct


def run_links_to(bundle_root: Path, raw_target: str, as_json: bool) -> int:
    target_abs = _resolve_cli_target(bundle_root, raw_target)
    try:
        target_rel = _relative(target_abs, bundle_root)
    except ValueError:
        print(f"Error: target '{raw_target}' resolves outside bundle root '{bundle_root}'.", file=sys.stderr)
        return 2
    target_key = _path_key(target_abs)

    md_files, _, _ = _walk_bundle(bundle_root)
    refs: list[dict[str, Any]] = []
    for md_path in md_files:
        raw_text = md_path.read_text(encoding="utf-8-sig", errors="replace")
        meta, body_lines, body_start = _split_frontmatter(raw_text)
        src_rel = _relative(md_path, bundle_root)

        for kind, raw_link in _extract_frontmatter_refs(meta):
            resolved = _resolve_bundle_target(raw_link, md_path, bundle_root)
            if resolved is not None and _path_key(resolved) == target_key:
                refs.append({"source": src_rel, "kind": kind, "line": 1, "raw": raw_link})

        for offset, masked in _strip_code_lines(body_lines):
            for _, dest in _extract_markdown_links(masked):
                resolved = _resolve_bundle_target(dest, md_path, bundle_root)
                if resolved is not None and _path_key(resolved) == target_key:
                    refs.append(
                        {
                            "source": src_rel,
                            "kind": "body",
                            "line": body_start + offset,
                            "raw": dest,
                        }
                    )

    unique_sources = sorted({r["source"] for r in refs})
    payload = {
        "bundle_root": str(bundle_root),
        "target": target_rel,
        "target_exists": target_abs.is_file(),
        "inbound_reference_count": len(refs),
        "inbound_file_count": len(unique_sources),
        "inbound_files": unique_sources,
        "references": refs,
    }
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"Inbound backlinks to {target_rel}: "
            f"{len(refs)} reference(s) across {len(unique_sources)} file(s)"
        )
        for r in refs:
            print(f"  - {r['source']}:{r['line']} [{r['kind']}] -> {r['raw']}")
    return 0


def run_audit(args: argparse.Namespace) -> int:
    bundle_root = args.bundle_root.expanduser().resolve()
    if not bundle_root.is_dir():
        print(f"Error: bundle root not found: {bundle_root}", file=sys.stderr)
        return 2

    if args.links_to:
        return run_links_to(bundle_root, args.links_to, args.as_json)

    validator = _find_validator(args.validator)
    if validator is None:
        print("Error: official okf-generate/scripts/validate.py not found (pass --validator).", file=sys.stderr)
        return 2

    if args.stale_pattern:
        try:
            re.compile(args.stale_pattern, re.IGNORECASE)
        except re.error as exc:
            print(f"Error: invalid --stale-pattern regex: {exc}", file=sys.stderr)
            return 2

    try:
        conformance = _run_official_validator(validator, bundle_root)
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    now_utc = datetime.now(timezone.utc)
    today = now_utc.date()
    md_files, non_md_clutter, all_dirs = _walk_bundle(bundle_root)
    root_index = bundle_root / "index.md"
    root_log = bundle_root / "log.md"
    root_log_key = _path_key(root_log)

    concepts: dict[str, dict[str, Any]] = {}
    deprecated_keys: set[str] = set()
    index_metrics: dict[str, tuple[int, int]] = {}
    long_index_descriptions: list[dict[str, Any]] = []
    log_metrics: dict[str, Any] = {
        "bytes": 0,
        "lines": 0,
        "long_entries_count": 0,
        "long_entries_sample": [],
    }

    parsed_files: dict[str, tuple[Path, dict[str, Any] | None, list[str]]] = {}
    for p in md_files:
        raw_text = p.read_text(encoding="utf-8-sig", errors="replace")
        lf_text = raw_text.replace("\r\n", "\n")
        lf_bytes = len(lf_text.encode("utf-8"))
        lf_lines = lf_text.splitlines()
        meta, body_lines, _ = _split_frontmatter(raw_text)
        rel = _relative(p, bundle_root)
        pkey = _path_key(p)
        parsed_files[pkey] = (p, meta, body_lines)

        if p.name == "index.md":
            index_metrics[rel] = (lf_bytes, len(lf_lines))
            for idx_off, masked in _strip_code_lines(body_lines):
                m = INDEX_BULLET_RE.match(masked)
                if m:
                    desc = m.group(1).strip()
                    vis = _visible_text_len(desc)
                    if vis > 90:
                        long_index_descriptions.append(
                            {"path": rel, "line": idx_off + 1, "visible_chars": vis}
                        )
        elif pkey == root_log_key:
            long_entries: list[dict[str, Any]] = []
            for idx_off, line in enumerate(lf_lines):
                m = LOG_ENTRY_RE.match(line)
                if m:
                    vis = _visible_text_len(m.group(1))
                    if vis > 120:
                        long_entries.append({"line": idx_off + 1, "visible_chars": vis})
            log_metrics = {
                "bytes": lf_bytes,
                "lines": len(lf_lines),
                "long_entries_count": len(long_entries),
                "long_entries_sample": long_entries[:15],
            }
        elif meta and str(meta.get("type") or "").strip():
            status = str(meta.get("status") or "stable").strip().lower()
            concepts[pkey] = {
                "path": p,
                "rel": rel,
                "meta": meta,
                "body_lines": body_lines,
                "lf_bytes": lf_bytes,
                "line_count": len(lf_lines),
                "status": status,
                "type": str(meta.get("type") or "").strip(),
            }
            if status == "deprecated":
                deprecated_keys.add(pkey)

    # Link & index reachability scan
    linked_indexes: set[str] = {_path_key(root_index)} if root_index.is_file() else set()
    indexed_concepts: set[str] = set()
    links_to_deprecated: list[dict[str, str]] = []

    for pkey, (md_path, meta, body_lines) in parsed_files.items():
        rel = _relative(md_path, bundle_root)
        src_is_deprecated = pkey in deprecated_keys

        # Check frontmatter + body links
        targets: list[Path] = []
        for _, raw_ref in _extract_frontmatter_refs(meta):
            t = _resolve_bundle_target(raw_ref, md_path, bundle_root)
            if t is not None:
                targets.append(t)
        for _, masked in _strip_code_lines(body_lines):
            for _, dest in _extract_markdown_links(masked):
                t = _resolve_bundle_target(dest, md_path, bundle_root)
                if t is not None:
                    targets.append(t)

        for t in targets:
            tkey = _path_key(t)
            if (
                not src_is_deprecated
                and md_path.name != "index.md"
                and pkey != root_log_key
                and tkey in deprecated_keys
                and tkey != pkey
            ):
                links_to_deprecated.append({"source": rel, "target": _relative(t, bundle_root)})
            if md_path.name == "index.md" and t.suffix.lower() == ".md":
                if t.name == "index.md":
                    linked_indexes.add(tkey)
                elif tkey != root_log_key:
                    indexed_concepts.add(tkey)

    # Deduplicate links_to_deprecated
    seen_ltd: set[tuple[str, str]] = set()
    dedup_ltd: list[dict[str, str]] = []
    for item in links_to_deprecated:
        pair = (item["source"], item["target"])
        if pair not in seen_ltd:
            seen_ltd.add(pair)
            dedup_ltd.append(item)

    orphan_indexes = sorted(
        _relative(p, bundle_root)
        for pkey, (p, _, _) in parsed_files.items()
        if p.name == "index.md" and pkey not in linked_indexes
    )
    orphan_concepts = sorted(
        c["rel"]
        for pkey, c in concepts.items()
        if pkey not in indexed_concepts
        and not (c["status"] == "deprecated" and c["meta"].get("superseded_by"))
    )

    # 1. Hygiene
    missing_ts_or_gen: list[str] = []
    for c in sorted(concepts.values(), key=lambda x: x["rel"]):
        gen = c["meta"].get("generated")
        gen_at = gen.get("at") if isinstance(gen, dict) else None
        ts = c["meta"].get("timestamp")
        if not gen_at and not ts:
            missing_ts_or_gen.append(c["rel"])

    lower_map: dict[str, list[str]] = {}
    for p in md_files:
        rel = _relative(p, bundle_root)
        lower_map.setdefault(rel.lower(), []).append(rel)
    case_collisions = [paths for paths in lower_map.values() if len(paths) > 1]

    hygiene = {
        "non_md_clutter_count": len(non_md_clutter),
        "non_md_clutter": non_md_clutter,
        "case_collisions": case_collisions,
        "missing_timestamp_or_generated_count": len(missing_ts_or_gen),
        "missing_timestamp_or_generated": missing_ts_or_gen,
        "orphan_indexes_count": len(orphan_indexes),
        "orphan_indexes": orphan_indexes,
        "orphan_concepts_count": len(orphan_concepts),
        "orphan_concepts": orphan_concepts,
    }

    # 2. Freshness
    stale_after_expired: list[dict[str, str]] = []
    stale_overviews: list[dict[str, Any]] = []
    pending_markers: list[dict[str, Any]] = []

    pending_re: re.Pattern[str] | None = None
    if args.stale_pattern:
        pending_re = re.compile(args.stale_pattern, re.IGNORECASE)
    elif args.locale and args.locale.lower() in LOCALE_PENDING_PATTERNS:
        pending_re = re.compile(LOCALE_PENDING_PATTERNS[args.locale.lower()], re.IGNORECASE)

    for c in sorted(concepts.values(), key=lambda x: x["rel"]):
        status = c["status"]
        ctype = c["type"].lower()
        if status == "deprecated" or "archive" in Path(c["rel"]).parts:
            continue

        sa_raw = c["meta"].get("stale_after")
        if sa_raw is not None:
            sa_dt = _parse_rfc3339_or_date_utc(sa_raw)
            if sa_dt is None or now_utc >= sa_dt:
                stale_after_expired.append({"path": c["rel"], "stale_after": str(sa_raw)})

        if ctype == "track" and c["path"].name == "overview.md":
            gen = c["meta"].get("generated")
            gen_at = gen.get("at") if isinstance(gen, dict) else None
            ts_date = _parse_any_date(gen_at) or _parse_any_date(c["meta"].get("timestamp"))
            if ts_date is None:
                try:
                    ts_date = datetime.fromtimestamp(c["path"].stat().st_mtime, tz=timezone.utc).date()
                except OSError:
                    ts_date = None
            if ts_date is not None and (today - ts_date).days > args.stale_days:
                stale_overviews.append(
                    {
                        "path": c["rel"],
                        "last_updated": ts_date.isoformat(),
                        "days_since_update": (today - ts_date).days,
                    }
                )

        if pending_re is not None and ctype != "tracking":
            hits = sum(len(pending_re.findall(ln)) for _, ln in _strip_code_lines(c["body_lines"]))
            if hits > 0:
                pending_markers.append({"path": c["rel"], "matches": hits})

    freshness = {
        "stale_after_expired_count": len(stale_after_expired),
        "stale_after_expired": stale_after_expired,
        "stale_overviews_count": len(stale_overviews),
        "stale_overviews": stale_overviews,
        "links_to_deprecated_count": len(dedup_ltd),
        "links_to_deprecated": dedup_ltd,
        "pending_markers_enabled": pending_re is not None,
        "pending_markers_count": len(pending_markers),
        "pending_markers": pending_markers,
    }

    # 3. Taxonomy
    dir_concepts: dict[str, list[str]] = {}
    for c in concepts.values():
        parent_rel = Path(c["rel"]).parent.as_posix()
        dir_concepts.setdefault(parent_rel, []).append(c["path"].stem)

    flat_dirs_over_limit: list[dict[str, Any]] = []
    promotion_candidates: list[dict[str, Any]] = []
    for d_rel, stems in sorted(dir_concepts.items()):
        if d_rel == "decisions" or TRACKING_SUBDIR_RE.match(d_rel):
            continue
        if len(stems) >= args.flat_limit:
            flat_dirs_over_limit.append({"dir": d_rel, "concept_count": len(stems)})
            prefix_counts: dict[str, int] = {}
            for st in stems:
                if "-" in st:
                    pfx = st.split("-", 1)[0]
                    prefix_counts[pfx] = prefix_counts.get(pfx, 0) + 1
            for pfx, cnt in sorted(prefix_counts.items()):
                if cnt >= args.cluster_min:
                    promotion_candidates.append({"dir": d_rel, "prefix": pfx, "count": cnt})

    dirs_over_max_depth: list[dict[str, Any]] = []
    for d in all_dirs:
        if d == bundle_root:
            continue
        rel_d = _relative(d, bundle_root)
        depth = len(Path(rel_d).parts)
        if depth > args.max_depth:
            dirs_over_max_depth.append({"dir": rel_d, "depth": depth})

    taxonomy = {
        "flat_limit": args.flat_limit,
        "max_depth": args.max_depth,
        "flat_dirs_over_limit_count": len(flat_dirs_over_limit),
        "flat_dirs_over_limit": flat_dirs_over_limit,
        "dirs_over_max_depth_count": len(dirs_over_max_depth),
        "dirs_over_max_depth": dirs_over_max_depth,
        "promotion_candidates": promotion_candidates,
    }

    # 4. Budgets
    oversized_docs: list[dict[str, Any]] = []
    preamble_bloat: list[dict[str, Any]] = []
    for c in sorted(concepts.values(), key=lambda x: x["rel"]):
        if c["status"] == "deprecated" or c["type"].lower() == "tracking":
            continue
        if c["lf_bytes"] > args.max_bytes or c["line_count"] > args.max_lines:
            oversized_docs.append(
                {"path": c["rel"], "lf_bytes": c["lf_bytes"], "lines": c["line_count"]}
            )
        for pi in _detect_preamble_bloat(c["body_lines"]):
            preamble_bloat.append({"path": c["rel"], **pi})

    for rel_idx, (lf_b, ln_c) in sorted(index_metrics.items()):
        if lf_b > args.max_bytes or ln_c > args.max_lines:
            oversized_docs.append({"path": rel_idx, "lf_bytes": lf_b, "lines": ln_c})

    log_over = (
        log_metrics["bytes"] > args.max_log_bytes or log_metrics["lines"] > args.max_log_lines
    )
    budgets = {
        "max_bytes": args.max_bytes,
        "max_lines": args.max_lines,
        "oversized_docs_count": len(oversized_docs),
        "oversized_docs": oversized_docs,
        "preamble_bloat_count": len(preamble_bloat),
        "preamble_bloat": preamble_bloat,
        "long_index_descriptions_count": len(long_index_descriptions),
        "long_index_descriptions": long_index_descriptions[:25],
        "log_budget": {
            "bytes": log_metrics["bytes"],
            "lines": log_metrics["lines"],
            "max_bytes": args.max_log_bytes,
            "max_lines": args.max_log_lines,
            "over_budget": log_over,
            "long_entries_count": log_metrics["long_entries_count"],
            "long_entries_sample": log_metrics["long_entries_sample"],
        },
    }

    payload = {
        "bundle_root": str(bundle_root),
        "conformance": conformance,
        "summary": {
            "total_markdown_files": len(md_files),
            "total_concepts": len(concepts),
            "total_indexes": len(index_metrics),
            "conformance_errors": conformance["errors"],
            "conformance_warnings": conformance["warnings"],
            "conformance_info": conformance["info"],
            "non_md_clutter": hygiene["non_md_clutter_count"],
            "orphan_concepts": hygiene["orphan_concepts_count"],
            "stale_after_expired": freshness["stale_after_expired_count"],
            "links_to_deprecated": freshness["links_to_deprecated_count"],
            "oversized_docs": budgets["oversized_docs_count"],
            "preamble_bloat": budgets["preamble_bloat_count"],
            "log_bytes": log_metrics["bytes"],
            "log_lines": log_metrics["lines"],
            "log_over_budget": log_over,
        },
        "hygiene": hygiene,
        "freshness": freshness,
        "taxonomy": taxonomy,
        "budgets": budgets,
    }

    if args.as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        s = payload["summary"]
        print("=== OKF v0.3 Health Audit (Official Conformance + 4-Axis Scorecard) ===")
        print(
            f"Conformance : {conformance['files_checked']} files checked -> "
            f"{conformance['errors']} errors, {conformance['warnings']} warnings, {conformance['info']} info"
        )
        print(
            f"Bundle      : {s['total_markdown_files']} md "
            f"({s['total_concepts']} concepts, {s['total_indexes']} indexes)"
        )
        print(
            f"[1] Hygiene   : clutter={hygiene['non_md_clutter_count']}, "
            f"missing_ts_or_gen={hygiene['missing_timestamp_or_generated_count']}, "
            f"orphan_concepts={hygiene['orphan_concepts_count']}, "
            f"orphan_indexes={hygiene['orphan_indexes_count']}"
        )
        print(
            f"[2] Freshness : stale_after_expired={freshness['stale_after_expired_count']}, "
            f"stale_overviews={freshness['stale_overviews_count']}, "
            f"links_to_deprecated={freshness['links_to_deprecated_count']}, "
            f"pending_markers={freshness['pending_markers_count'] if freshness['pending_markers_enabled'] else 'off'}"
        )
        print(
            f"[3] Taxonomy  : flat_dirs>={taxonomy['flat_limit']}={taxonomy['flat_dirs_over_limit_count']}, "
            f"dirs_depth>{taxonomy['max_depth']}={taxonomy['dirs_over_max_depth_count']}"
        )
        lb = budgets["log_budget"]
        print(
            f"[4] Budgets   : oversized_docs={budgets['oversized_docs_count']}, "
            f"preamble_bloat={budgets['preamble_bloat_count']}, "
            f"long_index_desc={budgets['long_index_descriptions_count']}, "
            f"log.md={lb['bytes']} B / {lb['lines']} L "
            f"({'OVER' if lb['over_budget'] else 'OK'}, long_entries={lb['long_entries_count']})"
        )

    if conformance["errors"] > 0 or (args.strict and conformance["warnings"] > 0):
        return 1
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle_root", type=Path, help="OKF bundle root directory")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    parser.add_argument(
        "--links-to",
        type=str,
        default=None,
        help="Trace inbound references (body links, superseded_by, sources[].resource) targeting this concept path",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit 1 when official validate.py reports conformance warnings as well as errors",
    )
    parser.add_argument("--validator", type=Path, default=None, help="Explicit path to official validate.py")
    parser.add_argument("--stale-days", type=int, default=30)
    parser.add_argument("--locale", type=str, default=None)
    parser.add_argument("--stale-pattern", type=str, default=None)
    parser.add_argument("--max-bytes", type=int, default=40960)
    parser.add_argument("--max-lines", type=int, default=650)
    parser.add_argument("--max-log-bytes", type=int, default=45056)
    parser.add_argument("--max-log-lines", type=int, default=750)
    parser.add_argument("--flat-limit", type=int, default=25)
    parser.add_argument("--max-depth", type=int, default=3)
    parser.add_argument("--cluster-min", type=int, default=5)
    args = parser.parse_args()
    return run_audit(args)


if __name__ == "__main__":
    sys.exit(main())
