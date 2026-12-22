#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0,<7"]
# ///
"""Atomic 2-phase OKF v0.3 concept relocation, SPEC §5.4 deprecation stub creation, and external log rotation."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import urllib.parse
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import yaml

FRONTMATTER_BOUNDARY = "---"
GARDEN_CONFIG_FILENAME = ".okf-garden.yaml"
DEFAULT_BACKUP_DIR_NAME = ".okf-backups"
ALLOWED_CONFIG_KEYS = frozenset(
    {
        "mutability_keys",
        "mutability_rules",
        "stale_hub_classes",
        "pending_skip_classes",
        "skip_budget_types",
        "exempt_flat_dir_patterns",
        "archive_dir",
        "locale",
        "extra_id_patterns",
        "backup_dir",
        "gitless_marker",
    }
)


class ConfigError(RuntimeError):
    """Fail-closed configuration or symlink boundary error (exit 2)."""


@dataclass(frozen=True)
class MoveConfig:
    config_path: Path | None
    backup_dir: Path
    backup_dir_anchor: Path | None
    gitless_marker: Path | None
    gitless_marker_anchor: Path | None
FENCE_OPEN_RE = re.compile(r"^(?:[ \t]*>[ \t]*)*[ \t]*(`{3,}|~{3,})(.*)$")
FENCE_CLOSE_RE = re.compile(r"^(?:[ \t]*>[ \t]*)*[ \t]*(`{3,}|~{3,})[ \t]*$")
DATE_HEADING_RE = re.compile(r"^##\s+(\d{4}-\d{2}-\d{2})\s*$")
URI_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]{1,}:")
ASCII_PUNCT = set("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")
HOST_ABS_LINK_PATTERNS = [
    re.compile(r"^[A-Za-z]:[\\/]"),
    re.compile(r"^\\\\"),
    re.compile(r"^file://", re.IGNORECASE),
    re.compile(r"^/(?:Users|home|mnt|Volumes|private|var|tmp|etc)(?:/|$)"),
]


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _path_key(path: Path) -> str:
    return _nfc(str(path.resolve(strict=False)))


def _percent_encode_spaces(path_posix: str) -> str:
    return path_posix.replace(" ", "%20")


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


def _walk_md_files(root: Path) -> list[Path]:
    md_files: list[Path] = []

    def _scan(directory: Path) -> None:
        try:
            entries = sorted(os.scandir(directory), key=lambda e: e.name)
        except OSError:
            return
        for entry in entries:
            if entry.name.startswith("."):
                continue
            p = Path(entry.path)
            if _is_symlink_or_reparse(p):
                continue
            if entry.is_dir(follow_symlinks=False):
                _scan(p)
            elif entry.is_file(follow_symlinks=False) and entry.name.lower().endswith(".md"):
                md_files.append(p)

    _scan(root)
    md_files.sort(key=lambda p: _nfc(p.relative_to(root).as_posix()))
    return md_files


def _find_validator(explicit: Path | None) -> Path | None:
    if explicit is not None:
        return explicit if explicit.is_file() else None
    here = Path(__file__).resolve()
    candidate = here.parent.parent.parent / "okf-generate" / "scripts" / "validate.py"
    if candidate.is_file():
        return candidate
    return None


def _run_validator(validator: Path, bundle_root: Path) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, "-B", str(validator), str(bundle_root), "--json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode == 2:
        return 2, proc.stderr or proc.stdout
    try:
        data = json.loads(proc.stdout)
        errs = int(data.get("errors", 0))
        return errs, proc.stdout
    except Exception:
        return 1, proc.stdout or proc.stderr


def _assert_no_symlink_chain(raw_path: Path, anchor: Path | None = None) -> None:
    if _is_symlink_or_reparse(raw_path):
        raise ConfigError(f"Symlink/reparse point prohibited: {raw_path}")
    if anchor is not None and not raw_path.is_absolute():
        cur = anchor
        for part in raw_path.parts:
            cur = cur / part
            if _is_symlink_or_reparse(cur):
                raise ConfigError(f"Symlink/reparse point prohibited along path: {cur}")
        return
    if anchor is not None:
        try:
            rel = raw_path.relative_to(anchor)
        except ValueError:
            rel = None
        if rel is not None:
            cur = anchor
            for part in rel.parts:
                cur = cur / part
                if _is_symlink_or_reparse(cur):
                    raise ConfigError(f"Symlink/reparse point prohibited along path: {cur}")


def _resolve_rel_path(raw: str, base_dir: Path) -> tuple[Path, Path | None]:
    p = Path(raw).expanduser()
    if p.is_absolute():
        _assert_no_symlink_chain(p)
        return p.resolve(strict=False), None
    _assert_no_symlink_chain(p, anchor=base_dir)
    return (base_dir / p).resolve(strict=False), base_dir


def _load_move_config(
    bundle_root: Path,
    cli_config: Path | None = None,
    cli_backup_dir: Path | None = None,
) -> MoveConfig:
    """Load optional flat .okf-garden.yaml with strict fail-closed validation.

    Lookup order:
    1. --config <path> (resolved from CWD)
    2. <bundle_root>/.okf-garden.yaml
    3. <bundle_root>/../.okf-garden.yaml
    4. Neutral defaults (backup_dir=<bundle_root>/.okf-backups, gitless_marker=None)
    """
    chosen: Path | None = None
    cwd_root = Path.cwd().resolve()
    if cli_config is not None:
        raw_cli = cli_config.expanduser()
        if not raw_cli.is_absolute():
            _assert_no_symlink_chain(raw_cli, anchor=cwd_root)
            raw_cli = cwd_root / raw_cli
        else:
            _assert_no_symlink_chain(raw_cli)
        if not raw_cli.is_file():
            raise ConfigError(f"Config file not found: {raw_cli}")
        chosen = raw_cli.resolve()
    else:
        for cand in (bundle_root / GARDEN_CONFIG_FILENAME, bundle_root.parent / GARDEN_CONFIG_FILENAME):
            if _is_symlink_or_reparse(cand):
                raise ConfigError(f"Refusing symlink config file: {cand}")
            if cand.is_file():
                chosen = cand.resolve()
                break

    backup_dir = (bundle_root / DEFAULT_BACKUP_DIR_NAME).resolve(strict=False)
    backup_dir_anchor: Path | None = bundle_root
    gitless_marker: Path | None = None
    gitless_marker_anchor: Path | None = None

    if chosen is not None:
        try:
            raw_text = chosen.read_text(encoding="utf-8-sig")
            loaded = yaml.safe_load(raw_text)
        except (OSError, yaml.YAMLError) as exc:
            raise ConfigError(f"Failed to parse {chosen}: {exc}") from exc
        if loaded is None:
            loaded = {}
        if not isinstance(loaded, dict):
            raise ConfigError(f"Invalid config root in {chosen}: expected YAML mapping.")
        unknown = sorted(set(loaded.keys()) - ALLOWED_CONFIG_KEYS)
        if unknown:
            raise ConfigError(f"Unknown config key(s) in {chosen}: {', '.join(unknown)}")
        cfg_dir = chosen.parent

        if "backup_dir" in loaded and loaded["backup_dir"] is not None:
            if not isinstance(loaded["backup_dir"], str) or not loaded["backup_dir"].strip():
                raise ConfigError("Invalid config field 'backup_dir': expected non-empty string or null.")
            backup_dir, backup_dir_anchor = _resolve_rel_path(loaded["backup_dir"].strip(), cfg_dir)

        if "gitless_marker" in loaded and loaded["gitless_marker"] is not None:
            if not isinstance(loaded["gitless_marker"], str) or not loaded["gitless_marker"].strip():
                raise ConfigError("Invalid config field 'gitless_marker': expected non-empty string or null.")
            gitless_marker, gitless_marker_anchor = _resolve_rel_path(loaded["gitless_marker"].strip(), cfg_dir)

    if cli_backup_dir is not None:
        backup_dir, backup_dir_anchor = _resolve_rel_path(str(cli_backup_dir), cwd_root)
    elif backup_dir_anchor == bundle_root:
        _assert_no_symlink_chain(Path(DEFAULT_BACKUP_DIR_NAME), anchor=bundle_root)

    return MoveConfig(
        config_path=chosen,
        backup_dir=backup_dir,
        backup_dir_anchor=backup_dir_anchor,
        gitless_marker=gitless_marker,
        gitless_marker_anchor=gitless_marker_anchor,
    )


def _check_gitless_marker(cfg: MoveConfig) -> bool:
    if cfg.gitless_marker is None:
        return False
    _assert_no_symlink_chain(cfg.gitless_marker, anchor=cfg.gitless_marker_anchor)
    if not cfg.gitless_marker.exists():
        return False
    if not cfg.gitless_marker.is_file():
        raise ConfigError(f"Configured gitless_marker is not a regular file: {cfg.gitless_marker}")
    if cfg.gitless_marker.suffix.lower() == ".json":
        try:
            data = json.loads(cfg.gitless_marker.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ConfigError(f"Failed to parse JSON gitless_marker {cfg.gitless_marker}: {exc}") from exc
        if not isinstance(data, dict):
            raise ConfigError(f"Invalid JSON gitless_marker {cfg.gitless_marker}: expected object.")
        return (
            str(data.get("mode", "")).lower() == "gitless"
            or data.get("git") is False
            or data.get("gitless") is True
        )
    return True


def _detect_history_context(
    bundle_root: Path,
    cfg: MoveConfig,
    force_gitless: bool = False,
) -> tuple[str, Path, Path | None]:
    """Return (history_mode, workspace_root, git_root_or_none).

    workspace_root is strictly bounded to git_root -> config_path.parent -> bundle_root
    (zero-config mode never escapes to bundle_root.parent).
    """
    non_git_ws = cfg.config_path.parent if cfg.config_path is not None else bundle_root
    if force_gitless or _check_gitless_marker(cfg):
        return "gitless", non_git_ws, None
    if shutil.which("git") is None:
        return "gitless", non_git_ws, None
    proc = subprocess.run(
        ["git", "-C", str(bundle_root), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        git_top = Path(proc.stdout.strip()).resolve()
        return "git", git_top, git_top
    return "gitless", non_git_ws, None


def _check_git_clean(git_root: Path, bundle_root: Path) -> tuple[bool, str]:
    try:
        rel_bundle = bundle_root.resolve().relative_to(git_root.resolve()).as_posix()
        target_arg = "." if rel_bundle in {"", "."} else rel_bundle
    except ValueError:
        target_arg = str(bundle_root)
    proc = subprocess.run(
        ["git", "-C", str(git_root), "status", "--porcelain", "--", target_arg],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    dirty = proc.stdout.strip()
    return (dirty == ""), dirty


def _create_gitless_backup(
    backups_root: Path,
    backups_anchor: Path | None,
    bundle_root: Path,
    files_to_backup: list[Path],
    operation: str,
    max_backups: int = 20,
) -> Path:
    _assert_no_symlink_chain(backups_root, anchor=backups_anchor)
    backups_root.mkdir(parents=True, exist_ok=True)
    if _is_symlink_or_reparse(backups_root):
        raise ConfigError(f"Symlink/reparse point detected at backup directory: {backups_root}")
    base_stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    stamp = base_stamp
    seq = 1
    while (backups_root / stamp).exists():
        stamp = f"{base_stamp}-{seq:02d}"
        seq += 1
    backup_dir = backups_root / stamp
    backup_dir.mkdir(parents=True, exist_ok=False)
    manifest: list[dict[str, str]] = []
    bundle_res = bundle_root.resolve()
    for src in sorted(set(files_to_backup)):
        if not src.is_file() or _is_symlink_or_reparse(src):
            continue
        src_res = src.resolve()
        try:
            rel_bundle = src_res.relative_to(bundle_res)
            dst = backup_dir / bundle_root.name / rel_bundle
            rel_record = _nfc(rel_bundle.as_posix())
        except ValueError:
            dst = backup_dir / "_external" / src.name
            rel_record = f"_external/{src.name}"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        manifest.append({"rel": rel_record, "original": str(src), "backup": str(dst)})
    (backup_dir / "manifest.json").write_text(
        json.dumps(
            {
                "timestamp": stamp,
                "operation": operation,
                "bundle_name": bundle_root.name,
                "bundle_root": str(bundle_res),
                "files": manifest,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    _rotate_backup_dirs(backups_root, max_backups)
    return backup_dir


def _split_frontmatter_preserve(text: str) -> tuple[list[str] | None, list[str]]:
    lines = text.replace("\r\n", "\n").splitlines()
    if not lines or lines[0].strip() != FRONTMATTER_BOUNDARY:
        return None, lines
    for i in range(1, len(lines)):
        if lines[i].strip() == FRONTMATTER_BOUNDARY:
            return lines[: i + 1], lines[i + 1 :]
    return None, lines


def _parse_frontmatter_dict(fm_lines: list[str] | None) -> dict[str, Any]:
    if not fm_lines or len(fm_lines) < 3:
        return {}
    try:
        loaded = yaml.safe_load("\n".join(fm_lines[1:-1]))
        return loaded if isinstance(loaded, dict) else {}
    except yaml.YAMLError:
        return {}


def _resolve_dest_abs(raw_dest: str, from_file: Path, bundle_root: Path) -> tuple[Path | None, str, str, bool]:
    s = raw_dest.strip()
    if not s or s.startswith("#") or s.startswith("//") or _is_host_absolute(s) or URI_SCHEME_RE.match(s):
        return None, "", "", False

    suffix = ""
    path_part = s
    q_idx = path_part.find("?")
    h_idx = path_part.find("#")
    cut = -1
    if q_idx != -1 and h_idx != -1:
        cut = min(q_idx, h_idx)
    elif q_idx != -1:
        cut = q_idx
    elif h_idx != -1:
        cut = h_idx
    if cut != -1:
        suffix = path_part[cut:]
        path_part = path_part[:cut].strip()

    if not path_part:
        return None, suffix, "", False

    used_pct = "%20" in path_part
    decoded = _nfc(urllib.parse.unquote(path_part))
    if _is_host_absolute(decoded):
        return None, suffix, "", False

    if decoded.startswith("/"):
        orig_prefix = "/"
        target = Path(os.path.normpath(bundle_root / decoded.lstrip("/"))).resolve(strict=False)
    else:
        orig_prefix = "./" if path_part.startswith("./") else ""
        target = Path(os.path.normpath(from_file.parent / decoded)).resolve(strict=False)
    return target, suffix, orig_prefix, used_pct


def _format_link(
    new_from_file: Path,
    new_target: Path,
    bundle_root: Path,
    suffix: str,
    orig_prefix: str,
    used_pct: bool,
) -> str:
    if orig_prefix == "/":
        try:
            rel_bundle = new_target.resolve(strict=False).relative_to(bundle_root.resolve()).as_posix()
            formatted = "/" + rel_bundle
            if used_pct or " " in formatted:
                formatted = _percent_encode_spaces(formatted)
            return formatted + suffix
        except ValueError:
            pass
    rel = os.path.relpath(new_target, new_from_file.parent).replace("\\", "/")
    if orig_prefix == "./" and not rel.startswith("../") and not rel.startswith("./"):
        rel = "./" + rel
    if used_pct or " " in rel:
        rel = _percent_encode_spaces(rel)
    return rel + suffix


def _rewrite_path_token(
    raw_dest: str,
    old_file: Path,
    new_file: Path,
    bundle_root: Path,
    move_map: dict[str, Path],
) -> str | None:
    target_abs, suffix, orig_prefix, used_pct = _resolve_dest_abs(raw_dest, old_file, bundle_root)
    if target_abs is None:
        return None
    t_key = _path_key(target_abs)
    new_target = move_map.get(t_key, target_abs)
    if _path_key(old_file) == _path_key(new_file) and t_key == _path_key(new_target):
        return None
    return _format_link(new_file, new_target, bundle_root, suffix, orig_prefix, used_pct)


def _split_yaml_comment(text: str) -> tuple[str, str]:
    in_quote: str | None = None
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if in_quote == '"':
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_quote = None
            i += 1
        elif in_quote == "'":
            if ch == "'" and i + 1 < n and text[i + 1] == "'":
                i += 2
                continue
            if ch == "'":
                in_quote = None
            i += 1
        else:
            if ch in {'"', "'"}:
                in_quote = ch
                i += 1
            elif ch == "#" and (i == 0 or text[i - 1] in {" ", "\t"}):
                ws_start = i
                while ws_start > 0 and text[ws_start - 1] in {" ", "\t"}:
                    ws_start -= 1
                return text[:ws_start], text[ws_start:]
            else:
                i += 1
    return text, ""


def _split_yaml_flow_items(inner: str) -> list[str]:
    parts: list[str] = []
    start = 0
    in_quote: str | None = None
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
            elif ch == "{":
                brace_depth += 1
            elif ch == "}" and brace_depth > 0:
                brace_depth -= 1
            elif ch == "," and brace_depth == 0:
                parts.append(inner[start:i])
                start = i + 1
            i += 1
    parts.append(inner[start:])
    return parts


def _rewrite_frontmatter_lines(
    fm_lines: list[str],
    old_file: Path,
    new_file: Path,
    bundle_root: Path,
    move_map: dict[str, Path],
) -> tuple[list[str], int]:
    """Rewrite path values in superseded_by and sources (both v0.3 resource mappings and legacy strings)."""
    out: list[str] = []
    changes = 0
    in_sources_seq = False
    sources_indent = 0

    def _rewrite_scalar_token(token: str) -> tuple[str, bool]:
        val_part, comment_part = _split_yaml_comment(token)
        stripped = val_part.strip()
        if not stripped:
            return token, False
        quote = ""
        inner = stripped
        if len(stripped) >= 2 and stripped[0] == stripped[-1] and stripped[0] in {'"', "'"}:
            quote = stripped[0]
            inner = stripped[1:-1]
        new_val = _rewrite_path_token(inner, old_file, new_file, bundle_root, move_map)
        if new_val is None or new_val == inner:
            return token, False
        replaced = f"{quote}{new_val}{quote}"
        idx = val_part.find(stripped)
        return val_part[:idx] + replaced + val_part[idx + len(stripped) :] + comment_part, True

    def _rewrite_inline_resource(line: str) -> tuple[str, bool]:
        m = re.search(r"(\bresource\s*:\s*)([^,}#]+)", line)
        if not m:
            return line, False
        new_tok, ch = _rewrite_scalar_token(m.group(2))
        if not ch:
            return line, False
        return line[: m.start(2)] + new_tok + line[m.end(2) :], True

    for line in fm_lines:
        stripped = line.lstrip(" ")
        indent = len(line) - len(stripped)

        if in_sources_seq:
            if not stripped or stripped.startswith("#"):
                out.append(line)
                continue
            if indent > sources_indent or (indent == sources_indent and (stripped.startswith("- ") or stripped == "-")):
                # Check for v0.3 mapping resource: key (block or inline flow mapping)
                m_res = re.match(r"^(\s*(?:-\s*)?resource\s*:\s*)(.*)$", line)
                if m_res and not m_res.group(2).strip().startswith("{"):
                    new_val, ch = _rewrite_scalar_token(m_res.group(2))
                    if ch:
                        changes += 1
                        out.append(f"{m_res.group(1)}{new_val}")
                    else:
                        out.append(line)
                    continue
                if "{" in stripped and "resource" in stripped:
                    new_ln, ch = _rewrite_inline_resource(line)
                    if ch:
                        changes += 1
                    out.append(new_ln)
                    continue
                if stripped.startswith("- ") and ":" not in stripped[2:]:
                    dash_idx = line.find("-")
                    rest = line[dash_idx + 1 :]
                    new_rest, ch = _rewrite_scalar_token(rest)
                    if ch:
                        changes += 1
                        out.append(line[: dash_idx + 1] + new_rest)
                    else:
                        out.append(line)
                    continue
                out.append(line)
                continue
            in_sources_seq = False

        m_sup = re.match(r"^(\s*superseded_by\s*:\s*)(.*)$", line)
        if m_sup and m_sup.group(2).strip():
            new_val, ch = _rewrite_scalar_token(m_sup.group(2))
            if ch:
                changes += 1
                out.append(f"{m_sup.group(1)}{new_val}")
            else:
                out.append(line)
            continue

        m_src = re.match(r"^(\s*sources\s*:\s*)(.*)$", line)
        if m_src:
            val_part, comment_part = _split_yaml_comment(m_src.group(2))
            val_stripped = val_part.strip()
            if not val_stripped:
                in_sources_seq = True
                sources_indent = indent
                out.append(line)
                continue
            if val_stripped.startswith("[") and val_stripped.endswith("]"):
                open_idx = val_part.find("[")
                close_idx = val_part.rfind("]")
                inner = val_part[open_idx + 1 : close_idx]
                parts = _split_yaml_flow_items(inner)
                new_parts: list[str] = []
                line_changed = False
                for part in parts:
                    if "{" in part and "resource" in part:
                        np, ch = _rewrite_inline_resource(part)
                    else:
                        np, ch = _rewrite_scalar_token(part)
                    if ch:
                        line_changed = True
                        changes += 1
                    new_parts.append(np)
                if line_changed:
                    rebuilt = val_part[: open_idx + 1] + ",".join(new_parts) + val_part[close_idx:]
                    out.append(f"{m_src.group(1)}{rebuilt}{comment_part}")
                else:
                    out.append(line)
                continue
            if not val_stripped.startswith("{"):
                new_val, ch = _rewrite_scalar_token(m_src.group(2))
                if ch:
                    changes += 1
                    out.append(f"{m_src.group(1)}{new_val}")
                else:
                    out.append(line)
                continue

        out.append(line)
    return out, changes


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


def _contains_inner_link(label: str) -> bool:
    i = 0
    n = len(label)
    while i < n:
        ch = label[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "`":
            re_end = i
            while re_end < n and label[re_end] == "`":
                re_end += 1
            cl = _find_matching_backticks(label, re_end, re_end - i)
            i = cl + (re_end - i) if cl != -1 else re_end
            continue
        if ch == "!" and i + 1 < n and label[i + 1] == "[":
            i += 2
            continue
        if ch == "[":
            j = i + 1
            bdepth = 1
            while j < n and bdepth > 0:
                if label[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if label[j] == "`":
                    re_end = j
                    while re_end < n and label[re_end] == "`":
                        re_end += 1
                    cl = _find_matching_backticks(label, re_end, re_end - j)
                    j = cl + (re_end - j) if cl != -1 else re_end
                    continue
                if label[j] == "[":
                    bdepth += 1
                elif label[j] == "]":
                    bdepth -= 1
                j += 1
            if bdepth == 0 and j < n and label[j] == "(":
                return True
        i += 1
    return False


def _rewrite_body_line_links(
    line: str,
    old_file: Path,
    new_file: Path,
    bundle_root: Path,
    move_map: dict[str, Path],
) -> tuple[str, int, list[str]]:
    out: list[str] = []
    changes = 0
    referenced_targets: list[str] = []
    i = 0
    n = len(line)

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
                out.append(line[i : close_idx + run_len])
                i = close_idx + run_len
                continue
            out.append(line[i:run_end])
            i = run_end
            continue
        if ch == "[":
            j = i + 1
            bdepth = 1
            while j < n and bdepth > 0:
                if line[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if line[j] == "`":
                    re_end = j
                    while re_end < n and line[re_end] == "`":
                        re_end += 1
                    cl = _find_matching_backticks(line, re_end, re_end - j)
                    if cl != -1:
                        j = cl + (re_end - j)
                        continue
                    j = re_end
                    continue
                if line[j] == "[":
                    bdepth += 1
                elif line[j] == "]":
                    bdepth -= 1
                j += 1
            if bdepth != 0 or j >= n or line[j] != "(":
                out.append(ch)
                i += 1
                continue

            label_end = j - 1
            label = line[i + 1 : label_end]
            if _contains_inner_link(label):
                out.append(ch)
                i += 1
                continue
            p = j + 1
            while p < n and line[p] in {" ", "\t"}:
                p += 1
            if p >= n:
                out.append(ch)
                i += 1
                continue

            dest_start = p
            dest_end = p
            close_paren = -1
            if line[p] == "<":
                dest_start = p + 1
                q = p + 1
                while q < n and line[q] != ">":
                    if line[q] == "\\" and q + 1 < n and line[q + 1] in ASCII_PUNCT:
                        q += 2
                        continue
                    q += 1
                if q < n and line[q] == ">":
                    dest_end = q
                    t = q + 1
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
                        close_paren = t
            else:
                q = p
                pdepth = 0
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
                            close_paren = q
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
                            close_paren = t
                        break
                    q += 1

            if close_paren == -1:
                out.append(ch)
                i += 1
                continue

            raw_dest = line[dest_start:dest_end]
            target_abs, _, _, _ = _resolve_dest_abs(raw_dest, old_file, bundle_root)
            if target_abs is not None:
                referenced_targets.append(_path_key(target_abs))

            rewritten = _rewrite_path_token(raw_dest, old_file, new_file, bundle_root, move_map)
            if rewritten is not None and rewritten != raw_dest:
                changes += 1
                out.append(line[i:dest_start] + rewritten + line[dest_end : close_paren + 1])
            else:
                out.append(line[i : close_paren + 1])
            i = close_paren + 1
            continue

        out.append(ch)
        i += 1
    return "".join(out), changes, referenced_targets


def _rewrite_body_lines(
    body_lines: list[str],
    old_file: Path,
    new_file: Path,
    bundle_root: Path,
    move_map: dict[str, Path],
    *,
    prune_index_targets: set[str] | None = None,
) -> tuple[list[str], int, int]:
    out: list[str] = []
    link_changes = 0
    pruned_lines = 0
    in_fence = False
    fence_char = ""
    fence_len = 0

    for line in body_lines:
        if not in_fence:
            m = FENCE_OPEN_RE.match(line)
            if m:
                marker = m.group(1)
                info = m.group(2)
                if marker[0] == "~" or "`" not in info:
                    in_fence = True
                    fence_char = marker[0]
                    fence_len = len(marker)
                    out.append(line)
                    continue
            new_line, ch_cnt, targets = _rewrite_body_line_links(
                line, old_file, new_file, bundle_root, move_map
            )
            if (
                prune_index_targets
                and re.match(r"^\s*[-*]\s+", line)
                and targets
                and targets[0] in prune_index_targets
            ):
                pruned_lines += 1
                continue
            link_changes += ch_cnt
            out.append(new_line)
        else:
            mc = FENCE_CLOSE_RE.match(line)
            if mc:
                close_marker = mc.group(1)
                if close_marker[0] == fence_char and len(close_marker) >= fence_len:
                    in_fence = False
                    fence_char = ""
                    fence_len = 0
            out.append(line)
    return out, link_changes, pruned_lines


def _build_deprecation_stub(
    old_abs: Path,
    new_abs: Path,
    bundle_root: Path,
    orig_meta: dict[str, Any],
) -> str:
    """Build a conformant OKF v0.3 SPEC §5.4 deprecation stub at the old path."""
    raw_type = str(orig_meta.get("type") or "Reference").strip() or "Reference"
    ctype = "Reference" if raw_type.lower() == "attested computation" else raw_type
    orig_title = str(orig_meta.get("title") or old_abs.stem).strip()
    new_bundle_rel = _percent_encode_spaces(
        "/" + _nfc(new_abs.resolve(strict=False).relative_to(bundle_root.resolve()).as_posix())
    )
    rel_body_link = os.path.relpath(new_abs, old_abs.parent).replace("\\", "/")
    if not rel_body_link.startswith(("../", "./")):
        rel_body_link = "./" + rel_body_link
    rel_body_link = _percent_encode_spaces(rel_body_link)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    stub_meta = {
        "type": ctype,
        "title": f"{orig_title} (Moved)",
        "description": f"Moved to {new_bundle_rel}.",
        "status": "deprecated",
        "superseded_by": new_bundle_rel,
        "generated": {"by": "process:okf-garden-move", "at": now_iso},
    }
    fm_yaml = yaml.safe_dump(stub_meta, sort_keys=False, allow_unicode=True).strip()
    return (
        f"---\n{fm_yaml}\n---\n\n"
        f"# {orig_title} (Moved)\n\n"
        f"This concept has moved to [{orig_title}]({rel_body_link}).\n"
    )


def _is_same_file_path(a: Path, b: Path) -> bool:
    if a == b:
        return True
    try:
        return a.exists() and b.exists() and os.path.samefile(a, b)
    except OSError:
        return False


def _rollback_from_snapshot(
    originals: dict[Path, bytes | None],
    created_dirs: list[Path] | None = None,
) -> None:
    for path, orig_bytes in originals.items():
        if orig_bytes is None:
            if path.exists():
                try:
                    path.unlink()
                except OSError:
                    pass
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(orig_bytes)
    if created_dirs:
        for d in reversed(created_dirs):
            try:
                if d.is_dir():
                    d.rmdir()
            except OSError:
                pass


def _atomic_apply_writes(
    writes: dict[Path, str],
    deletes: list[Path],
) -> tuple[dict[Path, bytes | None], list[Path]]:
    originals: dict[Path, bytes | None] = {}
    affected = set(writes.keys()) | set(deletes)
    for p in affected:
        originals[p] = p.read_bytes() if p.is_file() else None

    staged: list[tuple[Path, Path]] = []
    created_dirs: list[Path] = []
    pid = os.getpid()

    try:
        for idx, (dst, content) in enumerate(writes.items()):
            if not dst.parent.exists():
                missing_chain: list[Path] = []
                cur = dst.parent
                while not cur.exists() and cur != cur.parent:
                    missing_chain.append(cur)
                    cur = cur.parent
                dst.parent.mkdir(parents=True, exist_ok=True)
                for md in reversed(missing_chain):
                    if md not in created_dirs:
                        created_dirs.append(md)
            tmp = dst.parent / f".{dst.name}.okf_tmp_{pid}_{idx}"
            tmp.write_text(content, encoding="utf-8", newline="\n")
            staged.append((tmp, dst))

        for tmp, dst in staged:
            os.replace(tmp, dst)
        for old_p in deletes:
            if not any(_is_same_file_path(old_p, w) for w in writes) and old_p.exists():
                old_p.unlink()
    except Exception:
        for tmp, _ in staged:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass
        _rollback_from_snapshot(originals, created_dirs)
        raise

    return originals, created_dirs


def cmd_move(args: argparse.Namespace) -> int:
    raw_bundle = args.bundle_root.expanduser()
    if _is_symlink_or_reparse(raw_bundle) or not raw_bundle.is_dir():
        print(f"Error: bundle root not found or symlink: {raw_bundle}", file=sys.stderr)
        return 1
    bundle_root = raw_bundle.resolve()

    try:
        cfg = _load_move_config(bundle_root, cli_config=args.config, cli_backup_dir=args.backup_dir)
        history_mode, workspace_root, git_root = _detect_history_context(
            bundle_root, cfg, force_gitless=bool(args.gitless)
        )
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    validator = _find_validator(args.validator)
    if validator is None:
        print("Error: official okf-generate/scripts/validate.py not found (pass --validator).", file=sys.stderr)
        return 1

    move_map: dict[str, Path] = {}
    move_src_paths: dict[str, Path] = {}
    external_retirements: set[str] = set()
    seen_dst: set[str] = set()
    root_log_key = _path_key(bundle_root / "log.md")

    for spec in args.map:
        if ":" not in spec:
            print(f"Error: invalid --map '{spec}' (expected SRC:DST).", file=sys.stderr)
            return 1
        src_rel, dst_rel = spec.split(":", 1)
        src_abs = (bundle_root / src_rel).resolve(strict=False)
        dst_abs = (bundle_root / dst_rel).resolve(strict=False)
        src_key = _path_key(src_abs)
        dst_key = _path_key(dst_abs)
        try:
            src_abs.relative_to(bundle_root)
        except ValueError:
            print(f"Error: source '{src_rel}' is outside bundle root.", file=sys.stderr)
            return 1
        if not src_abs.is_file() or _is_symlink_or_reparse(src_abs):
            print(f"Error: source file missing or symlink: {src_rel}", file=sys.stderr)
            return 1
        if src_abs.name == "index.md" or src_key == root_log_key:
            print(f"Error: predefined file cannot be moved with move_okf.py: {src_rel}", file=sys.stderr)
            return 1
        if dst_abs.name == "index.md" or dst_key == root_log_key:
            print(f"Error: destination cannot overwrite predefined OKF file: {dst_rel}", file=sys.stderr)
            return 1
        if src_key in move_map:
            print(f"Error: duplicate source in --map: {src_rel}", file=sys.stderr)
            return 1
        if dst_key in seen_dst:
            print(f"Error: duplicate destination in --map: {dst_rel}", file=sys.stderr)
            return 1
        if src_key == dst_key:
            continue
        move_map[src_key] = dst_abs
        move_src_paths[src_key] = src_abs
        seen_dst.add(dst_key)
        try:
            dst_abs.relative_to(bundle_root)
        except ValueError:
            external_retirements.add(src_key)

    if args.leave_stub and external_retirements:
        print(
            "Error: --leave-stub is only valid for intra-bundle moves "
            "(SPEC §5.4 superseded_by requires a target inside the bundle).",
            file=sys.stderr,
        )
        return 1

    if args.leave_stub and any(d in move_map for d in seen_dst):
        print(
            "Error: --leave-stub cannot be combined with chained or swapped moves "
            "(destination collides with a stub path).",
            file=sys.stderr,
        )
        return 1

    for src_key, dst_abs in move_map.items():
        if dst_abs.exists() and _path_key(dst_abs) not in move_map:
            print(f"Error: destination already exists: {dst_abs}", file=sys.stderr)
            return 1

    if not move_map:
        print("No moves to apply.")
        return 0

    pre_errs, pre_out = _run_validator(validator, bundle_root)
    if pre_errs != 0:
        print("Error: preflight validate.py failed with errors. Fix errors before moving.", file=sys.stderr)
        print(pre_out, file=sys.stderr)
        return 1

    git_dirty = False
    dirty_out = ""
    if history_mode == "git" and git_root is not None:
        clean, dirty_out = _check_git_clean(git_root, bundle_root)
        git_dirty = not clean
        if git_dirty and args.apply and not args.allow_dirty:
            print(
                "Error: bundle has uncommitted Git changes. Commit first or pass --allow-dirty:\n"
                + dirty_out,
                file=sys.stderr,
            )
            return 1

    all_md = _walk_md_files(bundle_root)
    writes: dict[Path, str] = {}
    deletes: list[Path] = []
    summary_moves: list[dict[str, Any]] = []
    summary_updates: list[dict[str, Any]] = []
    summary_stubs: list[dict[str, str]] = []

    for md_path in all_md:
        old_abs = md_path.resolve()
        old_key = _path_key(old_abs)
        new_abs = move_map.get(old_key, old_abs)
        new_key = _path_key(new_abs)
        raw_text = md_path.read_text(encoding="utf-8-sig")
        had_trailing_nl = raw_text.endswith("\n")
        fm_lines, body_lines = _split_frontmatter_preserve(raw_text)

        fm_changes = 0
        new_fm = fm_lines
        if fm_lines is not None:
            new_fm, fm_changes = _rewrite_frontmatter_lines(
                fm_lines, old_abs, new_abs, bundle_root, move_map
            )

        prune_set = external_retirements if md_path.name == "index.md" else None
        new_body, body_changes, pruned = _rewrite_body_lines(
            body_lines,
            old_abs,
            new_abs,
            bundle_root,
            move_map,
            prune_index_targets=prune_set,
        )

        total_changes = fm_changes + body_changes + pruned
        if old_key != new_key or total_changes > 0:
            merged_lines = (new_fm or []) + new_body
            new_text = "\n".join(merged_lines) + ("\n" if had_trailing_nl or merged_lines else "")
            writes[new_abs] = new_text
            if old_key != new_key:
                if args.leave_stub:
                    orig_meta = _parse_frontmatter_dict(fm_lines)
                    writes[old_abs] = _build_deprecation_stub(old_abs, new_abs, bundle_root, orig_meta)
                    summary_stubs.append(
                        {
                            "stub_path": os.path.relpath(old_abs, workspace_root).replace("\\", "/"),
                            "superseded_by": "/" + _nfc(new_abs.relative_to(bundle_root).as_posix()),
                        }
                    )
                else:
                    deletes.append(old_abs)
                summary_moves.append(
                    {
                        "src": os.path.relpath(old_abs, workspace_root).replace("\\", "/"),
                        "dst": os.path.relpath(new_abs, workspace_root).replace("\\", "/"),
                        "external": old_key in external_retirements,
                        "leave_stub": bool(args.leave_stub),
                        "rewritten_links": fm_changes + body_changes,
                    }
                )
            else:
                summary_updates.append(
                    {
                        "file": os.path.relpath(old_abs, workspace_root).replace("\\", "/"),
                        "rewritten_links": fm_changes + body_changes,
                        "pruned_index_entries": pruned,
                    }
                )

    report: dict[str, Any] = {
        "mode": "apply" if args.apply else "dry-run",
        "history_backend": history_mode,
        "git_dirty": git_dirty,
        "leave_stub": bool(args.leave_stub),
        "moves": summary_moves,
        "stubs": summary_stubs,
        "updated_files": summary_updates,
    }

    if not args.apply:
        if args.as_json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print(f"=== OKF Move Dry-Run ({len(summary_moves)} move(s), {len(summary_updates)} file update(s)) ===")
            for m in summary_moves:
                tag = " [EXTERNAL ARCHIVE]" if m["external"] else (" [LEAVE STUB]" if m["leave_stub"] else "")
                print(f"  MOVE  {m['src']} -> {m['dst']}{tag} (rewrote {m['rewritten_links']} link(s))")
            for st in summary_stubs:
                print(f"  STUB  {st['stub_path']} -> superseded_by: {st['superseded_by']}")
            for u in summary_updates:
                print(
                    f"  EDIT  {u['file']} (rewrote {u['rewritten_links']} link(s), "
                    f"pruned {u['pruned_index_entries']} index entry/entries)"
                )
            if git_dirty:
                print("Note: bundle has uncommitted Git changes (commit or pass --allow-dirty when applying).")
            print("Dry-run only. Re-run with --apply to execute atomically.")
        return 0

    if history_mode == "gitless":
        try:
            backup_dir = _create_gitless_backup(
                cfg.backup_dir, cfg.backup_dir_anchor, bundle_root, list(writes.keys()) + deletes, "move"
            )
        except ConfigError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        report["backup_dir"] = str(backup_dir)

    originals, created_dirs = _atomic_apply_writes(writes, deletes)

    post_errs, post_out = _run_validator(validator, bundle_root)
    if post_errs != 0:
        _rollback_from_snapshot(originals, created_dirs)
        print("Error: post-apply validate.py failed; all changes rolled back.", file=sys.stderr)
        print(post_out, file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"OKF move applied atomically: {len(summary_moves)} moved, "
            f"{len(summary_stubs)} stub(s), {len(summary_updates)} updated, post-validation 0 errors."
        )
    return 0


def _split_log_sections(text: str) -> tuple[list[str], list[tuple[str, list[str]]]]:
    lines = text.replace("\r\n", "\n").splitlines()
    header: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    cur_date: str | None = None
    cur_lines: list[str] = []

    for line in lines:
        m = DATE_HEADING_RE.match(line)
        if m:
            if cur_date is not None:
                sections.append((cur_date, cur_lines))
            cur_date = m.group(1)
            cur_lines = [line]
        else:
            if cur_date is None:
                header.append(line)
            else:
                cur_lines.append(line)
    if cur_date is not None:
        sections.append((cur_date, cur_lines))
    return header, sections


def _quarter_label(iso_date_str: str) -> str:
    d = date.fromisoformat(iso_date_str)
    q = (d.month - 1) // 3 + 1
    return f"{d.year}-Q{q}"


def cmd_rotate_log(args: argparse.Namespace) -> int:
    raw_bundle = args.bundle_root.expanduser()
    if _is_symlink_or_reparse(raw_bundle) or not raw_bundle.is_dir():
        print(f"Error: bundle root not found or symlink: {raw_bundle}", file=sys.stderr)
        return 1
    bundle_root = raw_bundle.resolve()
    try:
        cfg = _load_move_config(bundle_root, cli_config=args.config, cli_backup_dir=args.backup_dir)
        history_mode, workspace_root, git_root = _detect_history_context(
            bundle_root, cfg, force_gitless=bool(args.gitless)
        )
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    log_path = bundle_root / "log.md"
    if not log_path.is_file():
        print(f"Error: log.md not found in {bundle_root}", file=sys.stderr)
        return 1

    try:
        before_date = date.fromisoformat(args.before)
    except ValueError:
        print(f"Error: invalid --before date '{args.before}' (expected YYYY-MM-DD).", file=sys.stderr)
        return 1

    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = (bundle_root / out_dir).resolve(strict=False)
    else:
        out_dir = out_dir.resolve(strict=False)

    try:
        out_dir.relative_to(bundle_root)
        print(
            "Error: --out archive directory must be OUTSIDE bundle_root "
            "(e.g., an external log archive directory) to keep the OKF bundle pure.",
            file=sys.stderr,
        )
        return 1
    except ValueError:
        pass

    validator = _find_validator(args.validator)
    if validator is None:
        print("Error: official okf-generate/scripts/validate.py not found (pass --validator).", file=sys.stderr)
        return 1

    pre_errs, pre_out = _run_validator(validator, bundle_root)
    if pre_errs != 0:
        print("Error: preflight validate.py failed with errors.", file=sys.stderr)
        print(pre_out, file=sys.stderr)
        return 1

    git_dirty = False
    dirty_out = ""
    if history_mode == "git" and git_root is not None:
        clean, dirty_out = _check_git_clean(git_root, bundle_root)
        git_dirty = not clean
        if git_dirty and args.apply and not args.allow_dirty:
            print(
                "Error: bundle has uncommitted Git changes. Commit first or pass --allow-dirty:\n"
                + dirty_out,
                file=sys.stderr,
            )
            return 1

    raw_text = log_path.read_text(encoding="utf-8-sig")
    header, sections = _split_log_sections(raw_text)

    keep_sections: list[tuple[str, list[str]]] = []
    archive_by_quarter: dict[str, list[tuple[str, list[str]]]] = {}

    for sec_date_str, sec_lines in sections:
        sec_d = date.fromisoformat(sec_date_str)
        if sec_d < before_date:
            q_label = _quarter_label(sec_date_str)
            archive_by_quarter.setdefault(q_label, []).append((sec_date_str, sec_lines))
        else:
            keep_sections.append((sec_date_str, sec_lines))

    if not archive_by_quarter:
        print(f"No log sections older than {args.before} to rotate.")
        return 0

    writes: dict[Path, str] = {}
    all_archive_paths: dict[str, Path] = {}
    if out_dir.is_dir():
        for existing_arch in out_dir.glob("log-*.md"):
            if existing_arch.is_file() and not _is_symlink_or_reparse(existing_arch):
                all_archive_paths[existing_arch.name] = existing_arch.resolve()

    for q_label, q_sections in sorted(archive_by_quarter.items(), reverse=True):
        arch_path = out_dir / f"log-{q_label}.md"
        rewritten_map: dict[str, list[str]] = {}
        if arch_path.is_file():
            _, existing_secs = _split_log_sections(arch_path.read_text(encoding="utf-8-sig"))
            for d_str, s_lines in existing_secs:
                rewritten_map[d_str] = s_lines

        for d_str, s_lines in q_sections:
            new_s_lines, _, _ = _rewrite_body_lines(
                s_lines, log_path.resolve(), arch_path.resolve(strict=False), bundle_root, {}
            )
            if d_str in rewritten_map:
                existing_set = set(rewritten_map[d_str])
                for ln in new_s_lines[1:]:
                    if ln.strip() and ln not in existing_set:
                        rewritten_map[d_str].append(ln)
            else:
                rewritten_map[d_str] = new_s_lines

        sorted_dates = sorted(rewritten_map.keys(), reverse=True)
        arch_lines = [f"# Modification Log Archive ({q_label})", ""]
        for d_str in sorted_dates:
            block = list(rewritten_map[d_str])
            while block and not block[-1].strip():
                block.pop()
            arch_lines.extend(block)
            arch_lines.append("")
        writes[arch_path] = "\n".join(arch_lines).rstrip() + "\n"
        all_archive_paths[arch_path.name] = arch_path.resolve(strict=False)

    archive_pointers: list[str] = []
    for arch_name in sorted(all_archive_paths.keys(), reverse=True):
        arch_p = all_archive_paths[arch_name]
        rel_ptr = os.path.relpath(arch_p, log_path.parent).replace("\\", "/")
        archive_pointers.append(f"[{arch_name}]({rel_ptr})")

    clean_header = [ln for ln in header if not ln.startswith("> Archived logs")]
    while clean_header and not clean_header[-1].strip():
        clean_header.pop()
    if not clean_header:
        clean_header = ["# Modification Log"]
    pointer_line = f"> Archived logs (< {args.before}): " + " | ".join(archive_pointers)
    new_log_lines = clean_header + ["", pointer_line, ""]
    for _, s_lines in keep_sections:
        block = list(s_lines)
        while block and not block[-1].strip():
            block.pop()
        new_log_lines.extend(block)
        new_log_lines.append("")

    new_log_text = "\n".join(new_log_lines).rstrip() + "\n"
    writes[log_path] = new_log_text

    before_bytes = len(raw_text.replace("\r\n", "\n").encode("utf-8"))
    after_bytes = len(new_log_text.encode("utf-8"))
    after_lines = len(new_log_text.splitlines())

    report: dict[str, Any] = {
        "mode": "apply" if args.apply else "dry-run",
        "history_backend": history_mode,
        "git_dirty": git_dirty,
        "before_date": args.before,
        "archived_sections": sum(len(v) for v in archive_by_quarter.values()),
        "kept_sections": len(keep_sections),
        "log_bytes_before": before_bytes,
        "log_bytes_after": after_bytes,
        "log_lines_after": after_lines,
        "archive_files": [
            os.path.relpath(p, workspace_root).replace("\\", "/")
            for p in sorted(writes.keys())
            if p != log_path
        ],
    }

    if not args.apply:
        if args.as_json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            dirty_note = (
                "Note: bundle has uncommitted Git changes (commit or pass --allow-dirty when applying).\n"
                if git_dirty
                else ""
            )
            print(
                f"=== OKF Log Rotation Dry-Run (< {args.before}) ===\n"
                f"  Archived sections : {report['archived_sections']} -> {', '.join(report['archive_files'])}\n"
                f"  Kept sections     : {report['kept_sections']}\n"
                f"  Active log.md     : {before_bytes} B -> {after_bytes} B ({after_lines} lines)\n"
                f"{dirty_note}"
                f"Dry-run only. Re-run with --apply to execute atomically."
            )
        return 0

    if history_mode == "gitless":
        try:
            backup_dir = _create_gitless_backup(
                cfg.backup_dir, cfg.backup_dir_anchor, bundle_root, list(writes.keys()), "rotate-log"
            )
        except ConfigError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        report["backup_dir"] = str(backup_dir)

    originals, created_dirs = _atomic_apply_writes(writes, [])
    post_errs, post_out = _run_validator(validator, bundle_root)
    if post_errs != 0:
        _rollback_from_snapshot(originals, created_dirs)
        print("Error: post-apply validate.py failed; all changes rolled back.", file=sys.stderr)
        print(post_out, file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"OKF log rotated atomically: {before_bytes} B -> {after_bytes} B ({after_lines} lines), "
            f"post-validation 0 errors."
        )
    return 0


def _has_symlink_ancestor(path: Path, stop_root: Path) -> bool:
    cur = path
    stop_resolved = stop_root.resolve()
    while True:
        if _is_symlink_or_reparse(cur):
            return True
        if cur.resolve(strict=False) == stop_resolved or cur.parent == cur:
            break
        cur = cur.parent
    return False


def _rotate_backup_dirs(backups_root: Path, max_backups: int) -> list[str]:
    if max_backups < 1 or not backups_root.is_dir() or _is_symlink_or_reparse(backups_root):
        return []
    snap_re = re.compile(r"^\d{8}-\d{6}(?:-\d+)?$")
    dirs: list[Path] = []
    for entry in os.scandir(backups_root):
        p = Path(entry.path)
        if _is_symlink_or_reparse(p):
            continue
        if entry.is_dir(follow_symlinks=False) and snap_re.match(entry.name):
            dirs.append(p)
    dirs.sort(key=lambda p: p.name, reverse=True)
    pruned: list[str] = []
    for old_dir in dirs[max_backups:]:
        shutil.rmtree(old_dir)
        pruned.append(old_dir.name)
    return pruned


def cmd_snapshot(args: argparse.Namespace) -> int:
    raw_bundle = args.bundle_root.expanduser()
    if _is_symlink_or_reparse(raw_bundle) or not raw_bundle.is_dir():
        print(f"Error: invalid or symlink bundle root: {raw_bundle}", file=sys.stderr)
        return 2 if _is_symlink_or_reparse(raw_bundle) else 1
    bundle_root = raw_bundle.resolve()
    try:
        cfg = _load_move_config(bundle_root, cli_config=args.config, cli_backup_dir=args.backup_dir)
        _assert_no_symlink_chain(cfg.backup_dir, anchor=cfg.backup_dir_anchor)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    backups_root = cfg.backup_dir
    cwd_root = Path.cwd().resolve()

    resolved_files: list[tuple[Path, str]] = []
    seen_rels: set[str] = set()
    for raw_f in args.files:
        p = Path(raw_f)
        if not p.is_absolute():
            cand = bundle_root / p
            if not cand.exists() and (cwd_root / p).exists():
                cand = cwd_root / p
            p = cand
        if _is_symlink_or_reparse(p):
            print(f"Error: refusing to snapshot symlink/reparse point: {raw_f}", file=sys.stderr)
            return 2
        p_abs = p.resolve(strict=False)
        try:
            rel_posix = _nfc(p_abs.relative_to(bundle_root).as_posix())
        except ValueError:
            print(f"Error: target '{raw_f}' is outside bundle root '{bundle_root}'.", file=sys.stderr)
            return 1
        if _has_symlink_ancestor(bundle_root / rel_posix, bundle_root):
            print(f"Error: symlink ancestor detected for target: {raw_f}", file=sys.stderr)
            return 2
        if not p_abs.is_file():
            print(f"Error: file not found: {raw_f}", file=sys.stderr)
            return 1
        if rel_posix not in seen_rels:
            seen_rels.add(rel_posix)
            resolved_files.append((p_abs, rel_posix))

    backups_root.mkdir(parents=True, exist_ok=True)
    if _is_symlink_or_reparse(backups_root):
        print(f"Error: symlink/reparse point detected at backup directory: {backups_root}", file=sys.stderr)
        return 2
    base_stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    stamp = base_stamp
    seq = 1
    while (backups_root / stamp).exists():
        stamp = f"{base_stamp}-{seq:02d}"
        seq += 1

    snap_dir = backups_root / stamp
    snap_dir.mkdir(parents=True, exist_ok=False)
    manifest_files: list[dict[str, str]] = []
    for src_abs, rel_posix in resolved_files:
        dst = snap_dir / bundle_root.name / rel_posix
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_abs, dst)
        manifest_files.append(
            {
                "rel": rel_posix,
                "original": str(src_abs),
                "backup": str(dst),
            }
        )

    (snap_dir / "manifest.json").write_text(
        json.dumps(
            {
                "timestamp": stamp,
                "operation": "snapshot",
                "bundle_name": bundle_root.name,
                "bundle_root": str(bundle_root),
                "files": manifest_files,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )

    pruned = _rotate_backup_dirs(backups_root, args.max_backups)
    report = {
        "operation": "snapshot",
        "timestamp": stamp,
        "snapshot_dir": str(snap_dir),
        "bundle_name": bundle_root.name,
        "files_saved": len(manifest_files),
        "files": [m["rel"] for m in manifest_files],
        "pruned_backups": pruned,
    }
    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"Saved pre-edit snapshot ({len(manifest_files)} file(s)) to {snap_dir}"
            + (f" (rotated {len(pruned)} old backup(s))" if pruned else "")
        )
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_move = sub.add_parser("move", help="Relocate concepts and atomically rewrite all links.")
    p_move.add_argument("bundle_root", type=Path)
    p_move.add_argument(
        "--map",
        action="append",
        required=True,
        help="Relocation pair SRC:DST relative to bundle_root (repeatable; DST may start with ../).",
    )
    p_move.add_argument(
        "--leave-stub",
        action="store_true",
        help="Leave a SPEC §5.4 deprecation stub (status: deprecated + superseded_by) at SRC (intra-bundle moves only).",
    )
    p_move.add_argument("--validator", type=Path, default=None)
    p_move.add_argument("--config", type=Path, default=None, help="Optional .okf-garden.yaml path (resolved from CWD).")
    p_move.add_argument("--backup-dir", type=Path, default=None, help="Override backup directory (resolved from CWD).")
    p_move.add_argument("--gitless", action="store_true", help="Force gitless backup mode even inside a Git repository.")
    p_move.add_argument("--allow-dirty", action="store_true")
    p_move.add_argument("--apply", action="store_true", help="Apply changes (default is dry-run).")
    p_move.add_argument("--json", action="store_true", dest="as_json")

    p_rot = sub.add_parser("rotate-log", help="Rotate old log.md date sections outside bundle_root.")
    p_rot.add_argument("bundle_root", type=Path)
    p_rot.add_argument("--before", required=True, help="Rotate date headings strictly older than YYYY-MM-DD.")
    p_rot.add_argument("--out", required=True, help="External archive directory OUTSIDE bundle_root.")
    p_rot.add_argument("--validator", type=Path, default=None)
    p_rot.add_argument("--config", type=Path, default=None, help="Optional .okf-garden.yaml path (resolved from CWD).")
    p_rot.add_argument("--backup-dir", type=Path, default=None, help="Override backup directory (resolved from CWD).")
    p_rot.add_argument("--gitless", action="store_true", help="Force gitless backup mode even inside a Git repository.")
    p_rot.add_argument("--allow-dirty", action="store_true")
    p_rot.add_argument("--apply", action="store_true", help="Apply changes (default is dry-run).")
    p_rot.add_argument("--json", action="store_true", dest="as_json")

    p_snap = sub.add_parser(
        "snapshot",
        help="Save a pre-edit snapshot under the configured backup directory (default: <bundle>/.okf-backups/YYYYMMDD-HHMMSS/) for Gitless Rewrite Loss-Check.",
    )
    p_snap.add_argument("bundle_root", type=Path)
    p_snap.add_argument("files", nargs="+", help="Concept file paths to snapshot (relative to bundle_root or current working directory).")
    p_snap.add_argument("--config", type=Path, default=None, help="Optional .okf-garden.yaml path (resolved from CWD).")
    p_snap.add_argument("--backup-dir", type=Path, default=None, help="Override backup directory (resolved from CWD).")
    p_snap.add_argument("--gitless", action="store_true", help="Explicitly mark gitless snapshot mode.")
    p_snap.add_argument("--max-backups", type=int, default=20, help="Maximum backup snapshots to retain (default: 20).")
    p_snap.add_argument("--json", action="store_true", dest="as_json")

    args = parser.parse_args()
    if args.command == "move":
        return cmd_move(args)
    if args.command == "rotate-log":
        return cmd_rotate_log(args)
    if args.command == "snapshot":
        return cmd_snapshot(args)
    return 1


if __name__ == "__main__":
    sys.exit(main())
