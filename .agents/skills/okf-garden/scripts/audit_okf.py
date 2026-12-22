#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0,<7"]
# ///
"""OKF v0.3 bundle health audit, inbound backlink tracer, and Rewrite Loss-Check engine.

Delegates standard OKF v0.3 conformance checks to okf-generate/scripts/validate.py
and layers advisory 4-axis gardening diagnostics, 4-class mutability budgets,
inbound backlink lookup (--links-to), and deterministic Rewrite Loss-Check
(--loss-check) using PyYAML.
"""

from __future__ import annotations

import argparse
import difflib
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import urllib.parse
from dataclasses import dataclass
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

VALID_MUTABILITY_CLASSES = ("archive-candidate", "synthesis", "evidence", "reference")
RULE_MUTABILITY_CLASSES = ("archive-candidate", "synthesis", "evidence")
GARDEN_CONFIG_FILENAME = ".okf-garden.yaml"
DEFAULT_BACKUP_DIR_NAME = ".okf-backups"
ALLOWED_CONFIG_KEYS = {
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

# Rewrite Loss-Check constants (Mechanism core: locale- and host-neutral)
EXT_URL_RE = re.compile(r"https?://[^\s<>\"'`\)\]]+")
EPHEMERAL_URL_RE = re.compile(
    r"(?:/actions/runs/\d+|/pull/\d+|/issues/\d+|"
    r"^https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0)(?::\d+)?(?:/|$)|"
    r"^https?://(?:[^/]*\.)?example\.(?:com|org|net)(?::\d+)?(?:/|$))",
    re.IGNORECASE,
)
FOOTNOTE_REF_RE = re.compile(r"\[\^([A-Za-z0-9_-]+)\]")
FOOTNOTE_DEF_LINE_RE = re.compile(r"^\s*\[\^([A-Za-z0-9_-]+)\]:.*$", re.MULTILINE)
ISO_DATE_RE = re.compile(r"\b20\d{2}-\d{2}-\d{2}\b")
PERCENT_RE = re.compile(r"\b\d+(?:\.\d+)?%")
CORE_ID_RE = re.compile(
    r"(?:\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b|\b[0-9a-f]{32}\b)"
)
EN_NEGATION_RE = re.compile(r"(?:\bno\b|\bnot\b|\bnever\b|\bprohibited\b)", re.IGNORECASE)
KO_NEGATION_RE = re.compile(r"(?:\uc54a|\uc544\ub2c8|\ubbf8\ud655\uc778|\ubbf8\uc815|\ubd88\uac00|\uae08\uc9c0)")
KRW_COMPOUND_RE = re.compile(
    r"(?<!\d)(\d[\d,]*(?:\.\d+)?)\s*\uc5b5(?:\s*(\d[\d,]*(?:\.\d+)?)\s*\ub9cc)?\s*\uc6d0?"
)
KRW_MAN_RE = re.compile(r"(?<!\d)(\d[\d,]*(?:\.\d+)?)\s*\ub9cc\s*\uc6d0")
KRW_WON_RE = re.compile(r"(?<!\d)(\d{1,3}(?:,\d{3})+|\d{5,})\s*\uc6d0")
LATEX_MATH_SPAN_RE = re.compile(
    r"(?<!\\)\$(?:\\[A-Za-z]+[^$\n]*|[A-Za-z][A-Za-z0-9_^{}()\\ ]*)\$"
)
USD_RANGE_RE = re.compile(
    r"(?<![A-Za-z0-9_/])\$(?!\s)(\d[\d,]*(?:\.\d+)?)(?:\s*[~\-–—]\s*\$?(?!\s)(\d[\d,]*(?:\.\d+)?))?"
)
USD_CODE_RE = re.compile(r"\bUSD\s*(\d[\d,]*(?:\.\d+)?)", re.IGNORECASE)
HEADING_H23_RE = re.compile(r"^(#{2,3})\s+(.*)$")
SHINGLE_STRIP_MD_RE = re.compile(r"[#*_`>|~]+")
SNAPSHOT_DIR_RE = re.compile(r"^\d{8}-\d{6}(?:-\d+)?$")


class ConfigError(RuntimeError):
    """Fail-closed configuration or symlink boundary error (exit 2)."""


@dataclass(frozen=True)
class MutabilityRule:
    filename_globs: tuple[str, ...] = ()
    path_prefixes: tuple[str, ...] = ()
    types: frozenset[str] = frozenset()


@dataclass(frozen=True)
class GardenConfig:
    config_path: Path | None
    mutability_keys: tuple[str, ...]
    mutability_rules: dict[str, MutabilityRule]
    stale_hub_classes: frozenset[str]
    pending_skip_classes: frozenset[str]
    skip_budget_types: frozenset[str]
    exempt_flat_dir_patterns: tuple[re.Pattern[str], ...]
    archive_dir: Path | None
    locale: str | None
    extra_id_patterns: tuple[re.Pattern[str], ...]
    backup_dir: Path
    backup_dir_explicit: bool
    gitless_marker: Path | None


def _default_mutability_rules() -> dict[str, MutabilityRule]:
    return {
        "archive-candidate": MutabilityRule(),
        "synthesis": MutabilityRule(),
        "evidence": MutabilityRule(types=frozenset({"evidence", "transcript"})),
    }


def _assert_no_symlink_chain(raw_path: Path, anchor: Path | None = None) -> None:
    """Fail-closed if raw_path or any relative segment under anchor is a symlink/reparse point."""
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


def _resolve_config_rel_path(raw: str, base_dir: Path, field_name: str) -> Path:
    p = Path(raw).expanduser()
    if p.is_absolute():
        _assert_no_symlink_chain(p)
        return p.resolve(strict=False)
    combined = base_dir / p
    _assert_no_symlink_chain(p, anchor=base_dir)
    return combined.resolve(strict=False)


def _as_str_list(value: Any, field_name: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ConfigError(f"Invalid config field '{field_name}': expected list of strings.")
    return [item for item in value]


def _load_garden_config(bundle_root: Path, cli_config: Path | None = None) -> GardenConfig:
    """Load optional flat .okf-garden.yaml with strict fail-closed validation.

    Lookup order:
    1. --config <path> (resolved from CWD; missing/symlink/invalid -> ConfigError -> exit 2)
    2. <bundle_root>/.okf-garden.yaml
    3. <bundle_root>/../.okf-garden.yaml
    4. Built-in neutral defaults
    """
    chosen: Path | None = None
    if cli_config is not None:
        raw_cli = cli_config.expanduser()
        cwd_root = Path.cwd().resolve()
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

    mutability_keys: tuple[str, ...] = ("x-garden-mutability",)
    mutability_rules = _default_mutability_rules()
    stale_hub_classes = frozenset({"synthesis"})
    pending_skip_classes = frozenset({"evidence"})
    skip_budget_types: frozenset[str] = frozenset()
    exempt_flat_dir_patterns: tuple[re.Pattern[str], ...] = ()
    archive_dir: Path | None = None
    locale: str | None = None
    extra_id_patterns: tuple[re.Pattern[str], ...] = ()
    backup_dir = (bundle_root / DEFAULT_BACKUP_DIR_NAME).resolve(strict=False)
    backup_dir_explicit = False
    gitless_marker: Path | None = None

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

        if "mutability_keys" in loaded and loaded["mutability_keys"] is not None:
            vals = [v.strip() for v in _as_str_list(loaded["mutability_keys"], "mutability_keys") if v.strip()]
            if not vals:
                raise ConfigError("Invalid config field 'mutability_keys': must be non-empty.")
            mutability_keys = tuple(vals)

        if "mutability_rules" in loaded and loaded["mutability_rules"] is not None:
            raw_rules = loaded["mutability_rules"]
            if not isinstance(raw_rules, dict):
                raise ConfigError("Invalid config field 'mutability_rules': expected mapping.")
            for cls_name, rule_val in raw_rules.items():
                if cls_name not in RULE_MUTABILITY_CLASSES:
                    raise ConfigError(
                        f"Invalid mutability_rules class '{cls_name}': expected one of {', '.join(RULE_MUTABILITY_CLASSES)}."
                    )
                if rule_val is None:
                    mutability_rules[cls_name] = MutabilityRule()
                    continue
                if not isinstance(rule_val, dict):
                    raise ConfigError(f"Invalid mutability_rules.{cls_name}: expected mapping.")
                bad_sub = sorted(set(rule_val.keys()) - {"filename_globs", "path_prefixes", "types"})
                if bad_sub:
                    raise ConfigError(f"Unknown mutability_rules.{cls_name} key(s): {', '.join(bad_sub)}")
                globs = tuple(
                    g.strip().lower()
                    for g in _as_str_list(rule_val.get("filename_globs", []), f"mutability_rules.{cls_name}.filename_globs")
                    if g.strip()
                )
                prefixes = tuple(
                    _nfc(p.strip().replace("\\", "/").lstrip("/"))
                    for p in _as_str_list(rule_val.get("path_prefixes", []), f"mutability_rules.{cls_name}.path_prefixes")
                    if p.strip()
                )
                types = frozenset(
                    t.strip().lower()
                    for t in _as_str_list(rule_val.get("types", []), f"mutability_rules.{cls_name}.types")
                    if t.strip()
                )
                mutability_rules[cls_name] = MutabilityRule(
                    filename_globs=globs, path_prefixes=prefixes, types=types
                )

        if "stale_hub_classes" in loaded and loaded["stale_hub_classes"] is not None:
            vals = [v.strip().lower() for v in _as_str_list(loaded["stale_hub_classes"], "stale_hub_classes") if v.strip()]
            bad = [v for v in vals if v not in VALID_MUTABILITY_CLASSES]
            if bad:
                raise ConfigError(f"Invalid stale_hub_classes value(s): {', '.join(bad)}")
            stale_hub_classes = frozenset(vals)

        if "pending_skip_classes" in loaded and loaded["pending_skip_classes"] is not None:
            vals = [v.strip().lower() for v in _as_str_list(loaded["pending_skip_classes"], "pending_skip_classes") if v.strip()]
            bad = [v for v in vals if v not in VALID_MUTABILITY_CLASSES]
            if bad:
                raise ConfigError(f"Invalid pending_skip_classes value(s): {', '.join(bad)}")
            pending_skip_classes = frozenset(vals)

        if "skip_budget_types" in loaded and loaded["skip_budget_types"] is not None:
            skip_budget_types = frozenset(
                v.strip().lower()
                for v in _as_str_list(loaded["skip_budget_types"], "skip_budget_types")
                if v.strip()
            )

        if "exempt_flat_dir_patterns" in loaded and loaded["exempt_flat_dir_patterns"] is not None:
            compiled: list[re.Pattern[str]] = []
            for pat in _as_str_list(loaded["exempt_flat_dir_patterns"], "exempt_flat_dir_patterns"):
                try:
                    compiled.append(re.compile(pat))
                except re.error as exc:
                    raise ConfigError(f"Invalid regex in exempt_flat_dir_patterns ({pat!r}): {exc}") from exc
            exempt_flat_dir_patterns = tuple(compiled)

        if "archive_dir" in loaded and loaded["archive_dir"] is not None:
            if not isinstance(loaded["archive_dir"], str) or not loaded["archive_dir"].strip():
                raise ConfigError("Invalid config field 'archive_dir': expected non-empty string or null.")
            archive_dir = _resolve_config_rel_path(loaded["archive_dir"].strip(), cfg_dir, "archive_dir")

        if "locale" in loaded and loaded["locale"] is not None:
            if not isinstance(loaded["locale"], str) or not loaded["locale"].strip():
                raise ConfigError("Invalid config field 'locale': expected string or null.")
            loc = loaded["locale"].strip().lower()
            locale = None if loc == "none" else loc

        if "extra_id_patterns" in loaded and loaded["extra_id_patterns"] is not None:
            compiled_ids: list[re.Pattern[str]] = []
            for pat in _as_str_list(loaded["extra_id_patterns"], "extra_id_patterns"):
                try:
                    compiled_ids.append(re.compile(pat))
                except re.error as exc:
                    raise ConfigError(f"Invalid regex in extra_id_patterns ({pat!r}): {exc}") from exc
            extra_id_patterns = tuple(compiled_ids)

        if "backup_dir" in loaded and loaded["backup_dir"] is not None:
            if not isinstance(loaded["backup_dir"], str) or not loaded["backup_dir"].strip():
                raise ConfigError("Invalid config field 'backup_dir': expected non-empty string or null.")
            backup_dir = _resolve_config_rel_path(loaded["backup_dir"].strip(), cfg_dir, "backup_dir")
            backup_dir_explicit = True

        if "gitless_marker" in loaded and loaded["gitless_marker"] is not None:
            if not isinstance(loaded["gitless_marker"], str) or not loaded["gitless_marker"].strip():
                raise ConfigError("Invalid config field 'gitless_marker': expected non-empty string or null.")
            gitless_marker = _resolve_config_rel_path(loaded["gitless_marker"].strip(), cfg_dir, "gitless_marker")

    if not backup_dir_explicit:
        _assert_no_symlink_chain(Path(DEFAULT_BACKUP_DIR_NAME), anchor=bundle_root)

    return GardenConfig(
        config_path=chosen,
        mutability_keys=mutability_keys,
        mutability_rules=mutability_rules,
        stale_hub_classes=stale_hub_classes,
        pending_skip_classes=pending_skip_classes,
        skip_budget_types=skip_budget_types,
        exempt_flat_dir_patterns=exempt_flat_dir_patterns,
        archive_dir=archive_dir,
        locale=locale,
        extra_id_patterns=extra_id_patterns,
        backup_dir=backup_dir,
        backup_dir_explicit=backup_dir_explicit,
        gitless_marker=gitless_marker,
    )


def _effective_locale(args_locale: str | None, cfg: GardenConfig) -> str | None:
    if args_locale is not None:
        loc = args_locale.strip().lower()
        return None if loc in {"", "none"} else loc
    return cfg.locale


def _classify_mutability(
    rel_from_bundle: str, meta: dict[str, Any] | None, cfg: GardenConfig | None = None
) -> str:
    """Classify a concept into one of 4 exhaustive classes.

    Explicit mutability_keys win -> deterministic fallback precedence:
    archive-candidate -> synthesis -> evidence -> reference (explicit default).
    """
    keys = cfg.mutability_keys if cfg is not None else ("x-garden-mutability",)
    rules = cfg.mutability_rules if cfg is not None else _default_mutability_rules()
    if isinstance(meta, dict):
        for k in keys:
            raw_mut = meta.get(k)
            if isinstance(raw_mut, str):
                norm = raw_mut.strip().lower()
                if norm in VALID_MUTABILITY_CLASSES:
                    return norm
    rel_posix = _nfc(rel_from_bundle).lstrip("/")
    name = Path(rel_posix).name.lower()
    ctype = str((meta or {}).get("type") or "").strip().lower()
    for cls_name in RULE_MUTABILITY_CLASSES:
        rule = rules.get(cls_name)
        if rule is None:
            continue
        if any(fnmatch.fnmatchcase(name, pat) for pat in rule.filename_globs):
            return cls_name
        if any(rel_posix.startswith(pfx) for pfx in rule.path_prefixes):
            return cls_name
        if ctype and ctype in rule.types:
            return cls_name
    return "reference"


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


def _strip_code_lines(lines: list[str], mask_inline: bool = True) -> list[tuple[int, str]]:
    """Return list of (0-based line offset, processed line) skipping fenced blocks.

    When mask_inline=True (default), inline backtick spans are masked for Markdown
    link/footnote parsing. When mask_inline=False, inline backtick delimiters are
    unwrapped while preserving their text for prose anchor extraction (money/dates/%).
    """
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
            if mask_inline:
                cleaned.append((idx, _mask_inline_code_line(line)))
            else:
                cleaned.append((idx, re.sub(r"`+", "", line)))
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

    try:
        cfg = _load_garden_config(bundle_root, cli_config=args.config)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.loss_check:
        return run_loss_check(args, bundle_root, cfg)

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
            mutability = _classify_mutability(rel, meta, cfg)
            concepts[pkey] = {
                "path": p,
                "rel": rel,
                "meta": meta,
                "body_lines": body_lines,
                "lf_bytes": lf_bytes,
                "line_count": len(lf_lines),
                "status": status,
                "type": str(meta.get("type") or "").strip(),
                "mutability": mutability,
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
    stale_hubs: list[dict[str, Any]] = []
    pending_markers: list[dict[str, Any]] = []

    eff_locale = _effective_locale(args.locale, cfg)
    pending_re: re.Pattern[str] | None = None
    if args.stale_pattern:
        pending_re = re.compile(args.stale_pattern, re.IGNORECASE)
    elif eff_locale and eff_locale in LOCALE_PENDING_PATTERNS:
        pending_re = re.compile(LOCALE_PENDING_PATTERNS[eff_locale], re.IGNORECASE)

    for c in sorted(concepts.values(), key=lambda x: x["rel"]):
        status = c["status"]
        mut = c["mutability"]
        if status == "deprecated":
            continue

        sa_raw = c["meta"].get("stale_after")
        if sa_raw is not None:
            sa_dt = _parse_rfc3339_or_date_utc(sa_raw)
            if sa_dt is None or now_utc >= sa_dt:
                stale_after_expired.append({"path": c["rel"], "stale_after": str(sa_raw)})

        if mut in cfg.stale_hub_classes:
            gen = c["meta"].get("generated")
            gen_at = gen.get("at") if isinstance(gen, dict) else None
            ts_date = _parse_any_date(gen_at) or _parse_any_date(c["meta"].get("timestamp"))
            if ts_date is None:
                try:
                    ts_date = datetime.fromtimestamp(c["path"].stat().st_mtime, tz=timezone.utc).date()
                except OSError:
                    ts_date = None
            if ts_date is not None and (today - ts_date).days > args.stale_days:
                stale_hubs.append(
                    {
                        "path": c["rel"],
                        "last_updated": ts_date.isoformat(),
                        "days_since_update": (today - ts_date).days,
                    }
                )

        if pending_re is not None and mut not in cfg.pending_skip_classes:
            hits = sum(len(pending_re.findall(ln)) for _, ln in _strip_code_lines(c["body_lines"]))
            if hits > 0:
                pending_markers.append({"path": c["rel"], "matches": hits})

    freshness = {
        "stale_after_expired_count": len(stale_after_expired),
        "stale_after_expired": stale_after_expired,
        "stale_hubs_count": len(stale_hubs),
        "stale_hubs": stale_hubs,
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
        if any(pat.search(d_rel) for pat in cfg.exempt_flat_dir_patterns):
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

    # 4. Budgets (Role-Aware 4-Class Mutability Partition)
    mutability_counts: dict[str, int] = {k: 0 for k in VALID_MUTABILITY_CLASSES}
    oversized_synthesis_hubs: list[dict[str, Any]] = []
    large_evidence_docs: list[dict[str, Any]] = []
    large_reference_docs: list[dict[str, Any]] = []
    archive_candidates: list[dict[str, Any]] = []
    preamble_bloat: list[dict[str, Any]] = []

    for c in sorted(concepts.values(), key=lambda x: x["rel"]):
        mut = c["mutability"]
        mutability_counts[mut] = mutability_counts.get(mut, 0) + 1
        if c["status"] == "deprecated":
            continue
        skip_budget = c["type"].lower() in cfg.skip_budget_types
        is_over = c["lf_bytes"] > args.max_bytes or c["line_count"] > args.max_lines
        entry = {
            "path": c["rel"],
            "lf_bytes": c["lf_bytes"],
            "lines": c["line_count"],
            "mutability": mut,
        }
        if mut == "synthesis":
            if is_over:
                oversized_synthesis_hubs.append(entry)
        elif mut == "evidence":
            if not skip_budget and is_over:
                large_evidence_docs.append(entry)
        elif mut == "archive-candidate":
            archive_candidates.append({**entry, "over_budget": is_over})
        else:
            if is_over:
                large_reference_docs.append(entry)
        if not skip_budget:
            for pi in _detect_preamble_bloat(c["body_lines"]):
                preamble_bloat.append({"path": c["rel"], **pi})

    for rel_idx, (lf_b, ln_c) in sorted(index_metrics.items()):
        if lf_b > args.max_bytes or ln_c > args.max_lines:
            oversized_synthesis_hubs.append(
                {"path": rel_idx, "lf_bytes": lf_b, "lines": ln_c, "mutability": "index"}
            )

    oversized_archive_candidates_count = sum(1 for a in archive_candidates if a["over_budget"])
    log_over = (
        log_metrics["bytes"] > args.max_log_bytes or log_metrics["lines"] > args.max_log_lines
    )
    budgets = {
        "max_bytes": args.max_bytes,
        "max_lines": args.max_lines,
        "oversized_docs_count": len(oversized_synthesis_hubs),
        "oversized_docs": oversized_synthesis_hubs,
        "oversized_synthesis_hubs_count": len(oversized_synthesis_hubs),
        "oversized_synthesis_hubs": oversized_synthesis_hubs,
        "large_evidence_docs_count": len(large_evidence_docs),
        "large_evidence_docs": large_evidence_docs,
        "large_reference_docs_count": len(large_reference_docs),
        "large_reference_docs": large_reference_docs,
        "archive_candidates_count": len(archive_candidates),
        "oversized_archive_candidates_count": oversized_archive_candidates_count,
        "archive_candidates": archive_candidates,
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
            "mutability_counts": mutability_counts,
            "conformance_errors": conformance["errors"],
            "conformance_warnings": conformance["warnings"],
            "conformance_info": conformance["info"],
            "non_md_clutter": hygiene["non_md_clutter_count"],
            "orphan_concepts": hygiene["orphan_concepts_count"],
            "stale_after_expired": freshness["stale_after_expired_count"],
            "links_to_deprecated": freshness["links_to_deprecated_count"],
            "oversized_docs": budgets["oversized_synthesis_hubs_count"],
            "oversized_synthesis_hubs": budgets["oversized_synthesis_hubs_count"],
            "large_evidence_docs": budgets["large_evidence_docs_count"],
            "large_reference_docs": budgets["large_reference_docs_count"],
            "archive_candidates": budgets["archive_candidates_count"],
            "oversized_archive_candidates": budgets["oversized_archive_candidates_count"],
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
            f"({s['total_concepts']} concepts, {s['total_indexes']} indexes; "
            f"mutability: evidence={mutability_counts['evidence']}, "
            f"synthesis={mutability_counts['synthesis']}, "
            f"reference={mutability_counts['reference']}, "
            f"archive-candidate={mutability_counts['archive-candidate']})"
        )
        print(
            f"[1] Hygiene   : clutter={hygiene['non_md_clutter_count']}, "
            f"missing_ts_or_gen={hygiene['missing_timestamp_or_generated_count']}, "
            f"orphan_concepts={hygiene['orphan_concepts_count']}, "
            f"orphan_indexes={hygiene['orphan_indexes_count']}"
        )
        print(
            f"[2] Freshness : stale_after_expired={freshness['stale_after_expired_count']}, "
            f"stale_hubs={freshness['stale_hubs_count']}, "
            f"links_to_deprecated={freshness['links_to_deprecated_count']}, "
            f"pending_markers={freshness['pending_markers_count'] if freshness['pending_markers_enabled'] else 'off'}"
        )
        print(
            f"[3] Taxonomy  : flat_dirs>={taxonomy['flat_limit']}={taxonomy['flat_dirs_over_limit_count']}, "
            f"dirs_depth>{taxonomy['max_depth']}={taxonomy['dirs_over_max_depth_count']}"
        )
        lb = budgets["log_budget"]
        print(
            f"[4] Budgets   : oversized_synthesis_hubs={budgets['oversized_synthesis_hubs_count']}, "
            f"large_evidence={budgets['large_evidence_docs_count']}, "
            f"large_reference={budgets['large_reference_docs_count']}, "
            f"archive_candidates={budgets['archive_candidates_count']} "
            f"(over={budgets['oversized_archive_candidates_count']}), "
            f"preamble_bloat={budgets['preamble_bloat_count']}, "
            f"long_index_desc={budgets['long_index_descriptions_count']}, "
            f"log.md={lb['bytes']} B / {lb['lines']} L "
            f"({'OVER' if lb['over_budget'] else 'OK'}, long_entries={lb['long_entries_count']})"
        )

    if conformance["errors"] > 0 or (args.strict and conformance["warnings"] > 0):
        return 1
    return 0


# ---------------------------------------------------------------------------
# Rewrite Loss-Check Engine (K1-3)
# ---------------------------------------------------------------------------


def _check_gitless_marker(cfg: GardenConfig) -> bool:
    marker = cfg.gitless_marker
    if marker is None:
        return False
    if _is_symlink_or_reparse(marker):
        raise ConfigError(f"Symlink/reparse point prohibited at gitless_marker: {marker}")
    if not marker.is_file():
        return False
    if marker.suffix.lower() == ".json":
        try:
            data = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ConfigError(f"Failed to parse JSON gitless_marker {marker}: {exc}") from exc
        if not isinstance(data, dict):
            raise ConfigError(f"Invalid JSON gitless_marker {marker}: expected object.")
        return (
            str(data.get("mode", "")).lower() == "gitless"
            or data.get("git") is False
            or data.get("gitless") is True
        )
    return True


def _detect_loss_history_mode(
    bundle_root: Path, cfg: GardenConfig, force_gitless: bool = False
) -> tuple[str, Path]:
    """Return ('git', git_top) or ('gitless', workspace_root). Never uses git -c."""
    non_git_ws = cfg.config_path.parent if cfg.config_path is not None else bundle_root
    if force_gitless or _check_gitless_marker(cfg):
        return "gitless", non_git_ws
    if shutil.which("git") is None:
        return "gitless", non_git_ws
    proc = subprocess.run(
        ["git", "-C", str(bundle_root), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        return "git", Path(proc.stdout.strip()).resolve()
    return "gitless", non_git_ws


def _git_cat_file_batch(git_root: Path, specs: list[str]) -> dict[str, str]:
    """Fetch multiple git blobs in a single subprocess using git cat-file --batch."""
    if not specs:
        return {}
    unique_specs = list(dict.fromkeys(specs))
    stdin_bytes = ("\n".join(unique_specs) + "\n").encode("utf-8")
    proc = subprocess.run(
        ["git", "-C", str(git_root), "cat-file", "--batch"],
        input=stdin_bytes,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"git cat-file --batch failed: {proc.stderr.decode('utf-8', errors='replace').strip()}"
        )
    buf = proc.stdout
    pos = 0
    total = len(buf)
    results: dict[str, str] = {}
    for spec in unique_specs:
        nl = buf.find(b"\n", pos)
        if nl == -1:
            break
        header = buf[pos:nl].decode("utf-8", errors="replace")
        pos = nl + 1
        if header.endswith(" missing") or header.endswith(" ambiguous"):
            continue
        parts = header.rsplit(" ", 2)
        if len(parts) != 3:
            continue
        obj_type = parts[1]
        try:
            size = int(parts[2])
        except ValueError:
            continue
        raw = buf[pos : pos + size]
        pos += size
        if pos < total and buf[pos : pos + 1] == b"\n":
            pos += 1
        if obj_type == "blob":
            text = raw.decode("utf-8-sig", errors="replace").replace("\r\n", "\n")
            results[spec] = _nfc(text)
    return results


def _normalize_url_token(raw: str) -> str | None:
    url = raw.strip().rstrip(".,;:!?")
    while url.endswith(")") and url.count(")") > url.count("("):
        url = url[:-1]
    while url.endswith("]") and url.count("]") > url.count("["):
        url = url[:-1]
    url = url.rstrip("/")
    if not url or EPHEMERAL_URL_RE.search(url):
        return None
    return _nfc(url)


def _extract_canonical_urls(text: str) -> set[str]:
    urls: set[str] = set()
    for m in EXT_URL_RE.finditer(text):
        u = _normalize_url_token(m.group(0))
        if u:
            urls.add(u)
    return urls


def _canonicalize_internal_link(
    raw_dest: str, from_file_virtual: Path, bundle_root: Path, workspace_root: Path
) -> str | None:
    s = raw_dest.strip()
    if not s or s.startswith("#") or s.startswith("//") or _is_host_absolute(s) or URI_SCHEME_RE.match(s):
        return None
    clean = urllib.parse.unquote(s.split("#", 1)[0].split("?", 1)[0]).strip()
    if not clean or _is_host_absolute(clean):
        return None
    clean = _nfc(clean)
    if clean.startswith("/"):
        candidate = Path(os.path.normpath(bundle_root / clean.lstrip("/"))).resolve(strict=False)
    else:
        candidate = Path(os.path.normpath(from_file_virtual.parent / clean)).resolve(strict=False)
    try:
        return _nfc(candidate.relative_to(workspace_root.resolve()).as_posix())
    except ValueError:
        return _nfc(os.path.relpath(candidate, workspace_root.resolve()).replace("\\", "/"))


def _extract_internal_links_from_doc(
    meta: dict[str, Any] | None,
    body_lines: list[str],
    virtual_path: Path,
    bundle_root: Path,
    workspace_root: Path,
) -> set[str]:
    links: set[str] = set()
    for _, raw_ref in _extract_frontmatter_refs(meta):
        c = _canonicalize_internal_link(raw_ref, virtual_path, bundle_root, workspace_root)
        if c:
            links.add(c)
    for _, masked in _strip_code_lines(body_lines):
        for _, dest in _extract_markdown_links(masked):
            c = _canonicalize_internal_link(dest, virtual_path, bundle_root, workspace_root)
            if c:
                links.add(c)
    return links


def _extract_money_tokens(text: str, locale: str | None = None) -> set[str]:
    tokens: set[str] = set()
    if locale == "ko":
        masked = text

        def _krw_compound_repl(m: re.Match[str]) -> str:
            eok = float(m.group(1).replace(",", ""))
            man = float(m.group(2).replace(",", "")) if m.group(2) else 0.0
            val = int(round(eok * 100_000_000 + man * 10_000))
            if val > 0:
                tokens.add(f"KRW:{val}")
            return " "

        masked = KRW_COMPOUND_RE.sub(_krw_compound_repl, masked)

        def _krw_man_repl(m: re.Match[str]) -> str:
            man = float(m.group(1).replace(",", ""))
            val = int(round(man * 10_000))
            if val > 0:
                tokens.add(f"KRW:{val}")
            return " "

        masked = KRW_MAN_RE.sub(_krw_man_repl, masked)

        for m in KRW_WON_RE.finditer(masked):
            val = int(m.group(1).replace(",", ""))
            if val > 0:
                tokens.add(f"KRW:{val}")

    usd_text = LATEX_MATH_SPAN_RE.sub(" ", text)
    for m in USD_RANGE_RE.finditer(usd_text):
        v1 = m.group(1).replace(",", "")
        tokens.add(f"USD:{v1.rstrip('0').rstrip('.') if '.' in v1 else v1}")
        if m.group(2):
            v2 = m.group(2).replace(",", "")
            tokens.add(f"USD:{v2.rstrip('0').rstrip('.') if '.' in v2 else v2}")

    for m in USD_CODE_RE.finditer(usd_text):
        v = m.group(1).replace(",", "")
        tokens.add(f"USD:{v.rstrip('0').rstrip('.') if '.' in v else v}")

    return tokens


def _extract_anchor_sets(
    meta: dict[str, Any] | None,
    body_lines: list[str],
    virtual_path: Path,
    bundle_root: Path,
    workspace_root: Path,
    locale: str | None = None,
    extra_id_patterns: tuple[re.Pattern[str], ...] = (),
) -> dict[str, Any]:
    body_text = "\n".join(body_lines)
    non_code_text = "\n".join(ln for _, ln in _strip_code_lines(body_lines, mask_inline=True))
    anchor_prose_text = "\n".join(ln for _, ln in _strip_code_lines(body_lines, mask_inline=False))
    full_for_urls = body_text
    if isinstance(meta, dict):
        for _, raw_ref in _extract_frontmatter_refs(meta):
            full_for_urls += "\n" + raw_ref
    urls = _extract_canonical_urls(full_for_urls)
    internal_links = _extract_internal_links_from_doc(
        meta, body_lines, virtual_path, bundle_root, workspace_root
    )
    footnotes = {m.group(1) for m in FOOTNOTE_REF_RE.finditer(non_code_text)}
    ids = {m.group(0) for m in CORE_ID_RE.finditer(body_text)}
    for pat in extra_id_patterns:
        for m in pat.finditer(body_text):
            ids.add(m.group(0))
    money = _extract_money_tokens(anchor_prose_text, locale=locale)
    dates = set(ISO_DATE_RE.findall(anchor_prose_text))
    percents = set(PERCENT_RE.findall(anchor_prose_text))
    neg_count = len(EN_NEGATION_RE.findall(anchor_prose_text))
    if locale == "ko":
        neg_count += len(KO_NEGATION_RE.findall(anchor_prose_text))
    status_val = str((meta or {}).get("status") or "stable").strip().lower()
    return {
        "urls": urls,
        "internal_links": internal_links,
        "footnotes": footnotes,
        "ids": ids,
        "money": money,
        "dates": dates,
        "percents": percents,
        "negation_count": neg_count,
        "status": status_val,
    }


def _plain_text_for_shingles(text: str) -> str:
    s = FOOTNOTE_DEF_LINE_RE.sub(" ", text)
    s = FOOTNOTE_REF_RE.sub(" ", s)
    s = MD_LINK_URL_RE.sub(r"\1", s)
    s = BARE_URL_RE.sub(" ", s)
    s = SHINGLE_STRIP_MD_RE.sub(" ", s)
    s = _nfc(s).lower()
    return " ".join(s.split())


def _sample_shingles(plain: str, k: int = 24, max_samples: int = 12) -> list[str]:
    n = len(plain)
    if n == 0:
        return []
    if n < k:
        return [plain]
    max_start = n - k
    if max_start == 0:
        return [plain[:k]]
    count = min(max_samples, max_start + 1)
    if count == 1:
        return [plain[:k]]
    step = max_start / (count - 1)
    seen: set[str] = set()
    out: list[str] = []
    for i in range(count):
        idx = int(round(i * step))
        sh = plain[idx : idx + k]
        if sh not in seen:
            seen.add(sh)
            out.append(sh)
    return out


def _split_h23_sections(body_lines: list[str]) -> list[tuple[str, int, int, list[str]]]:
    """Return list of (heading_label, start_idx, end_idx, lines) for H2/H3 sections."""
    sections: list[tuple[str, int, int, list[str]]] = []
    cur_heading = "(preamble)"
    cur_start = 0
    for idx, line in enumerate(body_lines):
        m = HEADING_H23_RE.match(line)
        if m:
            if idx > cur_start:
                sections.append((cur_heading, cur_start, idx, body_lines[cur_start:idx]))
            cur_heading = line.strip()
            cur_start = idx
    if cur_start < len(body_lines):
        sections.append((cur_heading, cur_start, len(body_lines), body_lines[cur_start:]))
    return sections


def _extract_deleted_blocks(
    old_body_lines: list[str],
    new_body_lines: list[str],
    self_after_plain: str,
    corpus_plain_blob: str,
) -> list[dict[str, Any]]:
    """Detect removed H2/H3 sections and >= 500 B net-deleted blocks inside retained H2/H3s.

    MINOR-R3-1 guardrail: subtracts shingles retained inside {self}_after FIRST
    before checking extraction into union(kb/** \\ {self} U archive/**), and requires
    net shrinkage >= 500 B on in-place replacements inside retained sections so
    table single-cell edits, heading renames, and equal-length policy updates do not
    trigger false Tier 2 alarms.
    """
    matcher = difflib.SequenceMatcher(None, old_body_lines, new_body_lines, autojunk=False)
    opcodes = matcher.get_opcodes()

    new_headings = {
        _plain_text_for_shingles(m.group(2))
        for ln in new_body_lines
        if (m := HEADING_H23_RE.match(ln))
    }

    deleted_line_flags = [False] * len(old_body_lines)
    # Track net byte delta per opcode mapped onto old line indices
    pure_del_hunks: list[tuple[int, int, int]] = []  # (i1, i2, net_shrink_bytes)
    for tag, i1, i2, j1, j2 in opcodes:
        if tag == "delete":
            for k in range(i1, i2):
                deleted_line_flags[k] = True
            old_b = sum(len((ln + "\n").encode("utf-8")) for ln in old_body_lines[i1:i2])
            pure_del_hunks.append((i1, i2, old_b))
        elif tag == "replace":
            for k in range(i1, i2):
                deleted_line_flags[k] = True
            old_b = sum(len((ln + "\n").encode("utf-8")) for ln in old_body_lines[i1:i2])
            new_b = sum(len((ln + "\n").encode("utf-8")) for ln in new_body_lines[j1:j2])
            if old_b - new_b >= 500 and old_b >= 2 * new_b:
                pure_del_hunks.append((i1, i2, old_b - new_b))

    lost_blocks: list[dict[str, Any]] = []
    sections = _split_h23_sections(old_body_lines)

    for heading, s_start, s_end, sec_lines in sections:
        m_h = HEADING_H23_RE.match(heading)
        heading_plain = _plain_text_for_shingles(m_h.group(2)) if m_h else ""
        heading_removed = bool(m_h and heading_plain and heading_plain not in new_headings)

        # Compute total net shrinkage from qualifying delete/shrinking-replace hunks inside this section
        sec_hunk_lines: list[str] = []
        sec_net_shrink = 0
        for i1, i2, shrink_b in pure_del_hunks:
            ov_s = max(s_start, i1)
            ov_e = min(s_end, i2)
            if ov_e > ov_s:
                sec_hunk_lines.extend(old_body_lines[ov_s:ov_e])
                # Scale shrink proportionally if opcode spanned section boundary
                full_b = sum(len((ln + "\n").encode("utf-8")) for ln in old_body_lines[i1:i2])
                ov_b = sum(len((ln + "\n").encode("utf-8")) for ln in old_body_lines[ov_s:ov_e])
                sec_net_shrink += int(round(shrink_b * (ov_b / full_b))) if full_b > 0 else 0

        if heading_removed:
            # Check if the removed section actually lost >= 500 B (not just a heading rename with body kept/replaced in place)
            del_lines = [old_body_lines[k] for k in range(s_start, s_end) if deleted_line_flags[k]]
            candidate_lines = del_lines if sec_net_shrink >= 500 else sec_hunk_lines
        else:
            candidate_lines = sec_hunk_lines

        if not candidate_lines or sec_net_shrink < 500:
            continue

        del_text = "\n".join(candidate_lines)
        del_bytes = len(del_text.encode("utf-8"))
        if del_bytes < 500:
            continue
        plain = _plain_text_for_shingles(del_text)
        shingles = _sample_shingles(plain, k=24, max_samples=12)
        if not shingles:
            continue
        retained_self = sum(1 for sh in shingles if sh in self_after_plain)
        extracted_corpus = sum(
            1 for sh in shingles if sh not in self_after_plain and sh in corpus_plain_blob
        )
        self_ratio = retained_self / len(shingles)
        total_preserved_ratio = (retained_self + extracted_corpus) / len(shingles)
        net_deleted_bytes = int(round(del_bytes * (1.0 - self_ratio)))
        if net_deleted_bytes >= 500 and total_preserved_ratio < 0.50:
            lost_blocks.append(
                {
                    "heading": heading[:80],
                    "deleted_bytes": del_bytes,
                    "net_deleted_bytes": net_deleted_bytes,
                    "self_retained_ratio": round(self_ratio, 3),
                    "preserved_ratio": round(total_preserved_ratio, 3),
                }
            )
    return lost_blocks


def _resolve_latest_snapshot(backups_root: Path) -> Path | None:
    if _is_symlink_or_reparse(backups_root):
        raise ConfigError(f"Symlink/reparse point prohibited at backup directory: {backups_root}")
    if not backups_root.is_dir():
        return None
    candidates: list[Path] = []
    try:
        for entry in os.scandir(backups_root):
            p = Path(entry.path)
            if _is_symlink_or_reparse(p):
                continue
            if entry.is_dir(follow_symlinks=False) and SNAPSHOT_DIR_RE.match(entry.name):
                candidates.append(p)
    except OSError:
        return None
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.name, reverse=True)
    return candidates[0]


def _load_snapshot_old_files(
    snap_dir: Path, bundle_root: Path
) -> dict[str, str]:
    """Load snapshotted bundle files mapped by rel_from_bundle -> normalized text."""
    old_map: dict[str, str] = {}
    if _is_symlink_or_reparse(snap_dir) or not snap_dir.is_dir():
        raise RuntimeError(f"Invalid or symlink snapshot directory: {snap_dir}")

    manifest_path = snap_dir / "manifest.json"
    if manifest_path.is_file() and not _is_symlink_or_reparse(manifest_path):
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise RuntimeError(f"Failed to parse snapshot manifest.json: {exc}") from exc
        files_list = manifest.get("files", [])
        if isinstance(files_list, list):
            for entry in files_list:
                if not isinstance(entry, dict):
                    continue
                bpath = Path(str(entry.get("backup", "")))
                if not bpath.is_file() or _is_symlink_or_reparse(bpath):
                    continue
                rel = entry.get("rel")
                if not rel:
                    orig = Path(str(entry.get("original", "")))
                    try:
                        rel = _relative(orig.resolve(strict=False), bundle_root.resolve())
                    except ValueError:
                        continue
                rel_str = _nfc(str(rel).replace("\\", "/").lstrip("/"))
                old_map[rel_str] = _nfc(
                    bpath.read_text(encoding="utf-8-sig", errors="replace").replace("\r\n", "\n")
                )
            return old_map

    # Fallback layout: <snap>/<bundle_name>/<rel> -> <snap>/<rel>
    sub_bundle = snap_dir / bundle_root.name
    scan_root = sub_bundle if (sub_bundle.is_dir() and not _is_symlink_or_reparse(sub_bundle)) else snap_dir
    for p in _walk_bundle(scan_root)[0]:
        rel_str = _relative(p, scan_root)
        old_map[rel_str] = _nfc(
            p.read_text(encoding="utf-8-sig", errors="replace").replace("\r\n", "\n")
        )
    return old_map


def _walk_markdown_dir(root: Path) -> list[Path]:
    if not root.is_dir() or _is_symlink_or_reparse(root):
        return []
    md_files: list[Path] = []

    def _scan(d: Path) -> None:
        try:
            entries = sorted(os.scandir(d), key=lambda e: e.name)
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
    return md_files


def _build_corpus_entries_from_disk(
    bundle_root: Path, archive_dir: Path | None, workspace_root: Path
) -> list[tuple[str, Path, str, bool]]:
    """Return list of (rel_from_bundle_or_archive_key, abs_path, text, is_index_or_log)."""
    entries: list[tuple[str, Path, str, bool]] = []
    for p in _walk_markdown_dir(bundle_root):
        rel = _relative(p, bundle_root)
        txt = _nfc(p.read_text(encoding="utf-8-sig", errors="replace").replace("\r\n", "\n"))
        is_idx = p.name in {"index.md", "log.md"}
        entries.append((f"kb:{rel}", p, txt, is_idx))
    if archive_dir is not None and archive_dir.is_dir() and not _is_symlink_or_reparse(archive_dir):
        for p in _walk_markdown_dir(archive_dir):
            try:
                rel_a = _nfc(p.relative_to(workspace_root.resolve()).as_posix())
            except ValueError:
                rel_a = _nfc(p.relative_to(archive_dir.resolve()).as_posix())
            txt = _nfc(p.read_text(encoding="utf-8-sig", errors="replace").replace("\r\n", "\n"))
            entries.append((f"arch:{rel_a}", p, txt, False))
    return entries


def run_loss_check(args: argparse.Namespace, bundle_root: Path, cfg: GardenConfig) -> int:
    t0 = time.perf_counter()
    eff_locale = _effective_locale(args.locale, cfg)
    try:
        history_mode, git_or_ws_root = _detect_loss_history_mode(
            bundle_root, cfg, force_gitless=bool(args.gitless)
        )
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    workspace_root = git_or_ws_root
    archive_dir: Path | None = None
    if args.archive_dir is not None:
        raw_arch = args.archive_dir.expanduser()
        if not raw_arch.is_absolute():
            raw_arch = Path.cwd().resolve() / raw_arch
        if _is_symlink_or_reparse(raw_arch):
            print(f"Error: symlink/reparse point prohibited at --archive-dir: {raw_arch}", file=sys.stderr)
            return 2
        cand = raw_arch.resolve(strict=False)
        if cand.is_dir():
            archive_dir = cand
    elif cfg.archive_dir is not None and cfg.archive_dir.is_dir() and not _is_symlink_or_reparse(cfg.archive_dir):
        archive_dir = cfg.archive_dir

    cwd_root = Path.cwd().resolve()
    backups_root = cfg.backup_dir
    if args.backup_dir is not None:
        raw_bdir = args.backup_dir.expanduser()
        try:
            if not raw_bdir.is_absolute():
                _assert_no_symlink_chain(raw_bdir, anchor=cwd_root)
                raw_bdir = cwd_root / raw_bdir
            else:
                _assert_no_symlink_chain(raw_bdir)
        except ConfigError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        backups_root = raw_bdir.resolve(strict=False)

    use_snapshot = args.snapshot is not None
    if not use_snapshot and history_mode == "gitless":
        use_snapshot = True

    changed_items: list[tuple[str, str, str, str]] = []  # (rel_from_bundle, status, old_text, new_text)
    corpus_entries: list[tuple[str, Path, str, bool]] = []
    mode_label = "git"
    base_label = args.base or "HEAD"
    target_label = "STAGED" if args.staged else (args.target or "WORKTREE")

    if use_snapshot:
        mode_label = "snapshot"
        if args.snapshot and args.snapshot != "__AUTO__":
            raw_snap = Path(args.snapshot).expanduser()
            try:
                if not raw_snap.is_absolute():
                    _assert_no_symlink_chain(raw_snap, anchor=cwd_root)
                    raw_snap = cwd_root / raw_snap
                else:
                    _assert_no_symlink_chain(raw_snap)
            except ConfigError as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 2
            snap_dir = raw_snap.resolve(strict=False)
        else:
            try:
                snap_dir = _resolve_latest_snapshot(backups_root)
            except ConfigError as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 2
            if snap_dir is None:
                if args.snapshot == "__AUTO__":
                    print(
                        f"Error: no snapshot directory found under {backups_root}.",
                        file=sys.stderr,
                    )
                    return 2
                payload = {
                    "mode": "snapshot",
                    "base": None,
                    "target": "WORKTREE",
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                    "evidence_violations": [],
                    "reports": [],
                }
                if args.as_json:
                    print(json.dumps(payload, ensure_ascii=False, indent=2))
                else:
                    print("Rewrite Loss-Check (snapshot): no pre-edit snapshots found; 0 issues.")
                return 0
        try:
            old_map = _load_snapshot_old_files(snap_dir, bundle_root)
        except RuntimeError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        base_label = str(snap_dir)
        target_label = "WORKTREE"
        for rel, old_text in sorted(old_map.items()):
            cur_path = bundle_root / rel
            if cur_path.is_file() and not _is_symlink_or_reparse(cur_path):
                new_text = _nfc(
                    cur_path.read_text(encoding="utf-8-sig", errors="replace").replace("\r\n", "\n")
                )
                if new_text != old_text:
                    changed_items.append((rel, "M", old_text, new_text))
            else:
                changed_items.append((rel, "D", old_text, ""))
        corpus_entries = _build_corpus_entries_from_disk(bundle_root, archive_dir, workspace_root)
    else:
        git_root = git_or_ws_root
        workspace_root = git_root
        try:
            rel_bundle_git = bundle_root.resolve().relative_to(git_root.resolve()).as_posix()
        except ValueError:
            print(f"Error: bundle root '{bundle_root}' is outside git root '{git_root}'.", file=sys.stderr)
            return 2
        bundle_pathspec = "." if rel_bundle_git in {"", "."} else rel_bundle_git

        # Verify base ref (gracefully handle unborn HEAD when base_label == "HEAD")
        base_exists = True
        chk_base = subprocess.run(
            ["git", "-C", str(git_root), "rev-parse", "--verify", f"{base_label}^{{commit}}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if chk_base.returncode != 0:
            is_unborn = False
            if base_label == "HEAD" and not args.target:
                rev_any = subprocess.run(
                    ["git", "-C", str(git_root), "rev-list", "-n", "1", "--all"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    check=False,
                )
                is_unborn = (rev_any.returncode == 0 and rev_any.stdout.strip() == "")
            if is_unborn:
                base_exists = False
                if not args.staged:
                    payload = {
                        "mode": "git",
                        "base": None,
                        "target": target_label,
                        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                        "evidence_violations": [],
                        "reports": [],
                    }
                    if args.as_json:
                        print(json.dumps(payload, ensure_ascii=False, indent=2))
                    else:
                        print(
                            f"Rewrite Loss-Check (unborn HEAD -> {target_label}): "
                            f"0 modified/deleted concepts checked ({payload['elapsed_ms']} ms)."
                        )
                    return 0
            else:
                print(f"Error: invalid git base ref '{base_label}'.", file=sys.stderr)
                return 2

        if args.target:
            chk_tgt = subprocess.run(
                ["git", "-C", str(git_root), "rev-parse", "--verify", f"{args.target}^{{commit}}"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            if chk_tgt.returncode != 0:
                print(f"Error: invalid git target ref '{args.target}'.", file=sys.stderr)
                return 2

        diff_cmd = ["git", "-C", str(git_root), "diff", "--no-renames", "--name-status", "-z"]
        if args.staged:
            diff_cmd.append("--cached")
            if base_exists:
                diff_cmd.append(base_label)
        elif args.target:
            diff_cmd.extend([base_label, args.target])
        else:
            diff_cmd.append(base_label)
        diff_cmd.extend(["--", bundle_pathspec])

        diff_proc = subprocess.run(diff_cmd, capture_output=True, check=False)
        if diff_proc.returncode != 0:
            print(
                f"Error: git diff failed: {diff_proc.stderr.decode('utf-8', errors='replace').strip()}",
                file=sys.stderr,
            )
            return 2

        tokens = diff_proc.stdout.split(b"\x00")
        raw_changes: list[tuple[str, str, str]] = []  # (status, git_path, rel_from_bundle)
        i = 0
        while i + 1 < len(tokens):
            st_b = tokens[i]
            if not st_b:
                i += 1
                continue
            st = st_b.decode("utf-8", errors="replace").strip()[:1]
            gp = _nfc(tokens[i + 1].decode("utf-8", errors="replace"))
            i += 2
            if not gp.lower().endswith(".md"):
                continue
            if bundle_pathspec == ".":
                rel_from_bundle = gp
            elif gp.startswith(bundle_pathspec + "/"):
                rel_from_bundle = gp[len(bundle_pathspec) + 1 :]
            else:
                continue
            fname = Path(rel_from_bundle).name
            if fname in {"index.md", "log.md"}:
                continue
            if st in {"M", "D"}:
                raw_changes.append((st, gp, rel_from_bundle))

        if not raw_changes:
            payload = {
                "mode": "git",
                "base": base_label if base_exists else None,
                "target": target_label,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "evidence_violations": [],
                "reports": [],
            }
            if args.as_json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(
                    f"Rewrite Loss-Check ({base_label} -> {target_label}): "
                    f"0 modified/deleted concepts checked ({payload['elapsed_ms']} ms)."
                )
            return 0

        # Fetch changed blobs first (fast path); defer full corpus fetch until needed
        specs_to_fetch: list[str] = []
        for st, gp, _ in raw_changes:
            if base_exists:
                specs_to_fetch.append(f"{base_label}:{gp}")
            if st != "D":
                if args.staged:
                    specs_to_fetch.append(f":{gp}")
                elif args.target:
                    specs_to_fetch.append(f"{args.target}:{gp}")

        try:
            blob_map = _git_cat_file_batch(git_root, specs_to_fetch)
        except RuntimeError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

        for st, gp, rel_from_bundle in raw_changes:
            old_text = blob_map.get(f"{base_label}:{gp}", "") if base_exists else ""
            if st == "D":
                new_text = ""
            elif args.staged:
                new_text = blob_map.get(f":{gp}", "")
            elif args.target:
                new_text = blob_map.get(f"{args.target}:{gp}", "")
            else:
                cur_p = bundle_root / rel_from_bundle
                new_text = (
                    _nfc(cur_p.read_text(encoding="utf-8-sig", errors="replace").replace("\r\n", "\n"))
                    if cur_p.is_file()
                    else ""
                )
            changed_items.append((rel_from_bundle, st, old_text, new_text))

        corpus_loader_ctx = {
            "kind": "git",
            "git_root": git_root,
            "bundle_pathspec": bundle_pathspec,
        }

    # Lazy corpus cache — only loaded when at least one changed file hits Full Loss-Check or Evidence threshold
    corpus_cache: list[tuple[str, dict[str, Any], str, bool]] | None = None
    bundle_existing_rels: set[str] = set()
    workspace_existing_rels: set[str] = set()

    def _ensure_corpus_loaded() -> list[tuple[str, dict[str, Any], str, bool]]:
        nonlocal corpus_cache
        if corpus_cache is not None:
            return corpus_cache
        loaded_entries: list[tuple[str, Path, str, bool]] = []
        if use_snapshot or (not args.target and not args.staged):
            loaded_entries = _build_corpus_entries_from_disk(bundle_root, archive_dir, workspace_root)
        else:
            g_root: Path = corpus_loader_ctx["git_root"]
            b_spec: str = corpus_loader_ctx["bundle_pathspec"]
            arch_spec: str | None = None
            if archive_dir is not None:
                try:
                    arch_spec = archive_dir.resolve().relative_to(g_root.resolve()).as_posix()
                except ValueError:
                    arch_spec = None
            pathspecs = [b_spec] + ([arch_spec] if arch_spec else [])
            if args.target:
                ls_cmd = ["git", "-C", str(g_root), "ls-tree", "-r", "-z", "--name-only", args.target, "--"] + pathspecs
                spec_prefix = f"{args.target}:"
            else:
                ls_cmd = ["git", "-C", str(g_root), "ls-files", "-z", "--"] + pathspecs
                spec_prefix = ":"
            ls_proc = subprocess.run(ls_cmd, capture_output=True, check=False)
            c_specs: list[str] = []
            c_meta: list[tuple[str, str, Path, bool]] = []
            if ls_proc.returncode == 0:
                for raw_p in ls_proc.stdout.split(b"\x00"):
                    if not raw_p:
                        continue
                    gp = _nfc(raw_p.decode("utf-8", errors="replace"))
                    if not gp.lower().endswith(".md"):
                        continue
                    spec = f"{spec_prefix}{gp}"
                    c_specs.append(spec)
                    if b_spec == ".":
                        key = f"kb:{gp}"
                        is_idx = Path(gp).name in {"index.md", "log.md"}
                    elif gp.startswith(b_spec + "/"):
                        key = f"kb:{gp[len(b_spec) + 1 :]}"
                        is_idx = Path(gp).name in {"index.md", "log.md"}
                    else:
                        key = f"arch:{gp}"
                        is_idx = False
                    c_meta.append((spec, key, g_root / gp, is_idx))
            c_blobs = _git_cat_file_batch(g_root, c_specs)
            for spec, key, vpath, is_idx in c_meta:
                txt = c_blobs.get(spec)
                if txt is not None:
                    loaded_entries.append((key, vpath, txt, is_idx))

        cache: list[tuple[str, dict[str, Any], str, bool]] = []
        for key, vpath, txt, is_idx in loaded_entries:
            if key.startswith("kb:"):
                bundle_existing_rels.add(key[3:])
            try:
                workspace_existing_rels.add(_nfc(vpath.resolve(strict=False).relative_to(workspace_root.resolve()).as_posix()))
            except ValueError:
                pass
            meta_c, body_c, _ = _split_frontmatter(txt)
            anchors_c = _extract_anchor_sets(
                meta_c,
                body_c,
                vpath,
                bundle_root,
                workspace_root,
                locale=eff_locale,
                extra_id_patterns=cfg.extra_id_patterns,
            )
            plain_c = _plain_text_for_shingles("\n".join(body_c))
            cache.append((key, anchors_c, plain_c, is_idx))
        corpus_cache = cache
        return corpus_cache

    reports: list[dict[str, Any]] = []
    evidence_violations: list[dict[str, Any]] = []

    for rel, status, old_text, new_text in changed_items:
        old_meta, old_body_lines, _ = _split_frontmatter(old_text)
        new_meta, new_body_lines, _ = _split_frontmatter(new_text)
        old_has_type = bool(old_meta and str(old_meta.get("type") or "").strip())
        new_has_type = bool(new_meta and str(new_meta.get("type") or "").strip())
        if not old_has_type and not new_has_type:
            continue

        mutability_before = _classify_mutability(rel, old_meta if old_has_type else new_meta, cfg)
        old_bytes = len(old_text.encode("utf-8"))
        new_bytes = len(new_text.encode("utf-8"))

        old_all_lines = old_text.splitlines()
        new_all_lines = new_text.splitlines()
        all_matcher = difflib.SequenceMatcher(None, old_all_lines, new_all_lines, autojunk=False)
        deleted_hunk_bytes = 0
        for tag, i1, i2, _, _ in all_matcher.get_opcodes():
            if tag in {"delete", "replace"}:
                deleted_hunk_bytes += sum(len((ln + "\n").encode("utf-8")) for ln in old_all_lines[i1:i2])
        deleted_ratio = (deleted_hunk_bytes / old_bytes) if old_bytes > 0 else 0.0

        body_matcher = difflib.SequenceMatcher(None, old_body_lines, new_body_lines, autojunk=False)
        deleted_body_lines = 0
        deleted_body_bytes = 0
        deleted_body_chunks: list[str] = []
        for tag, i1, i2, _, _ in body_matcher.get_opcodes():
            if tag in {"delete", "replace"}:
                chunk_lines = old_body_lines[i1:i2]
                deleted_body_lines += len(chunk_lines)
                deleted_body_bytes += sum(len((ln + "\n").encode("utf-8")) for ln in chunk_lines)
                deleted_body_chunks.extend(chunk_lines)

        vpath = bundle_root / rel
        old_anchors = _extract_anchor_sets(
            old_meta,
            old_body_lines,
            vpath,
            bundle_root,
            workspace_root,
            locale=eff_locale,
            extra_id_patterns=cfg.extra_id_patterns,
        )
        new_anchors = _extract_anchor_sets(
            new_meta,
            new_body_lines,
            vpath,
            bundle_root,
            workspace_root,
            locale=eff_locale,
            extra_id_patterns=cfg.extra_id_patterns,
        )

        # Always-On Anchor Delta (ALL 4 classes)
        anchor_delta: dict[str, Any] = {
            "money_removed": sorted(old_anchors["money"] - new_anchors["money"]),
            "money_added": sorted(new_anchors["money"] - old_anchors["money"]),
            "dates_removed": sorted(old_anchors["dates"] - new_anchors["dates"]),
            "dates_added": sorted(new_anchors["dates"] - old_anchors["dates"]),
            "percents_removed": sorted(old_anchors["percents"] - new_anchors["percents"]),
            "percents_added": sorted(new_anchors["percents"] - old_anchors["percents"]),
            "ids_removed": sorted(old_anchors["ids"] - new_anchors["ids"]),
            "ids_added": sorted(new_anchors["ids"] - old_anchors["ids"]),
            "status_changed": (
                f"{old_anchors['status']} -> {new_anchors['status']}"
                if old_anchors["status"] != new_anchors["status"]
                else None
            ),
            "negation_delta": {
                "old": old_anchors["negation_count"],
                "new": new_anchors["negation_count"],
                "delta": new_anchors["negation_count"] - old_anchors["negation_count"],
            },
        }

        full_check_triggered = (
            status == "D" or deleted_hunk_bytes >= 2048 or deleted_ratio >= 0.20
        )
        evidence_threshold_hit = (
            mutability_before == "evidence"
            and (status == "D" or deleted_body_lines >= 3 or deleted_body_bytes >= 512)
        )

        # Check SPEC §5.4 deprecation stub exemption
        spec_54_stub = False
        if status == "M" and new_meta and str(new_meta.get("status") or "").strip().lower() == "deprecated":
            sup_raw = new_meta.get("superseded_by")
            if isinstance(sup_raw, str) and sup_raw.strip():
                sup_resolved = _resolve_bundle_target(sup_raw.strip(), vpath, bundle_root)
                if sup_resolved is not None:
                    try:
                        sup_rel = _relative(sup_resolved, bundle_root)
                        if sup_rel in bundle_existing_rels or sup_resolved.is_file():
                            spec_54_stub = True
                    except ValueError:
                        pass

        unaccounted_anchors: dict[str, list[str]] = {
            "urls": [],
            "internal_links": [],
            "footnotes": [],
            "ids": [],
            "money": [],
        }
        lost_blocks: list[dict[str, Any]] = []
        union_shingle_conservation = 1.0
        exempted_reason: str | None = None
        tier2_required = False

        if full_check_triggered or evidence_threshold_hit:
            active_corpus = _ensure_corpus_loaded()
            # Re-check SPEC §5.4 stub against loaded bundle_existing_rels (for historical --target commits)
            if not spec_54_stub and status == "M" and new_meta and str(new_meta.get("status") or "").strip().lower() == "deprecated":
                sup_raw = new_meta.get("superseded_by")
                if isinstance(sup_raw, str) and sup_raw.strip():
                    sup_resolved = _resolve_bundle_target(sup_raw.strip(), vpath, bundle_root)
                    if sup_resolved is not None:
                        try:
                            if _relative(sup_resolved, bundle_root) in bundle_existing_rels:
                                spec_54_stub = True
                        except ValueError:
                            pass

            self_key = f"kb:{rel}"
            corpus_urls: set[str] = set()
            corpus_links: set[str] = set()
            corpus_footnotes: set[str] = set()
            corpus_ids: set[str] = set()
            corpus_money: set[str] = set()
            corpus_plain_parts: list[str] = []

            for c_key, c_anc, c_plain, c_is_idx in active_corpus:
                if c_key == self_key:
                    continue
                corpus_urls.update(c_anc["urls"])
                if not c_is_idx:
                    corpus_links.update(c_anc["internal_links"])
                corpus_footnotes.update(c_anc["footnotes"])
                corpus_ids.update(c_anc["ids"])
                corpus_money.update(c_anc["money"])
                if not c_is_idx:
                    corpus_plain_parts.append(c_plain)

            corpus_plain_blob = "\n".join(corpus_plain_parts)
            self_after_plain = _plain_text_for_shingles("\n".join(new_body_lines))

            # Only flag removed internal links whose target still exists in the target workspace
            # (rewriting links away from files that were themselves moved/deleted in the same commit is valid)
            raw_dropped_links = (
                old_anchors["internal_links"] - new_anchors["internal_links"] - corpus_links
            )
            unaccounted_links = sorted(
                lnk
                for lnk in raw_dropped_links
                if lnk in workspace_existing_rels or (workspace_root / lnk).is_file()
            )
            unaccounted_anchors = {
                "urls": sorted(old_anchors["urls"] - new_anchors["urls"] - corpus_urls),
                "internal_links": unaccounted_links,
                "footnotes": sorted(
                    old_anchors["footnotes"] - new_anchors["footnotes"] - corpus_footnotes
                ),
                "ids": sorted(old_anchors["ids"] - new_anchors["ids"] - corpus_ids),
                "money": sorted(old_anchors["money"] - new_anchors["money"] - corpus_money),
            }
            unaccounted_total = sum(len(v) for v in unaccounted_anchors.values())

            # Union shingle conservation across deleted body text
            del_body_plain = _plain_text_for_shingles("\n".join(deleted_body_chunks))
            del_shingles = _sample_shingles(del_body_plain, k=24, max_samples=24)
            if del_shingles:
                if status == "D":
                    conserved = sum(1 for sh in del_shingles if sh in corpus_plain_blob)
                else:
                    conserved = sum(
                        1 for sh in del_shingles if (sh in self_after_plain or sh in corpus_plain_blob)
                    )
                union_shingle_conservation = round(conserved / len(del_shingles), 3)
            else:
                union_shingle_conservation = 1.0

            lost_blocks = _extract_deleted_blocks(
                old_body_lines, new_body_lines, self_after_plain, corpus_plain_blob
            )

            if spec_54_stub:
                exempted_reason = "spec-5-4-deprecation-stub"
                tier2_required = False
            elif (
                unaccounted_total == 0
                and union_shingle_conservation >= 0.90
                and len(lost_blocks) == 0
            ):
                exempted_reason = (
                    "lossless-cell-division" if evidence_threshold_hit else "lossless-conservation"
                )
                tier2_required = False
            else:
                tier2_required = (
                    deleted_hunk_bytes >= 8192
                    or deleted_ratio >= 0.35
                    or len(lost_blocks) >= 1
                )

            if evidence_threshold_hit and exempted_reason is None:
                if args.allow_evidence_edit:
                    exempted_reason = "allow-evidence-edit"
                else:
                    evidence_violations.append(
                        {
                            "path": rel,
                            "status": status,
                            "deleted_body_lines": deleted_body_lines,
                            "deleted_body_bytes": deleted_body_bytes,
                            "union_shingle_conservation": union_shingle_conservation,
                            "unaccounted_anchor_count": unaccounted_total,
                            "reason": (
                                "Immutable evidence concept deleted or body reduced "
                                "(>= 3 lines or >= 512 B) without SPEC §5.4 stub, "
                                "lossless cell division (>= 90% shingles & 0 lost anchors), "
                                "or --allow-evidence-edit."
                            ),
                        }
                    )

        reports.append(
            {
                "path": rel,
                "mutability_before": mutability_before,
                "status": status,
                "old_bytes": old_bytes,
                "new_bytes": new_bytes,
                "deleted_hunk_bytes": deleted_hunk_bytes,
                "deleted_ratio": round(deleted_ratio, 4),
                "deleted_body_lines": deleted_body_lines,
                "deleted_body_bytes": deleted_body_bytes,
                "full_check_triggered": full_check_triggered,
                "anchor_delta": anchor_delta,
                "unaccounted_anchors": unaccounted_anchors,
                "lost_blocks": lost_blocks,
                "union_shingle_conservation": union_shingle_conservation,
                "tier2_required": tier2_required,
                "exempted_reason": exempted_reason,
            }
        )

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    payload = {
        "mode": mode_label,
        "base": base_label,
        "target": target_label,
        "elapsed_ms": elapsed_ms,
        "evidence_violations": evidence_violations,
        "reports": reports,
    }

    if args.as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        tier2_cnt = sum(1 for r in reports if r["tier2_required"])
        print(
            f"=== OKF Rewrite Loss-Check ({mode_label}: {base_label} -> {target_label}, {elapsed_ms} ms) ==="
        )
        print(
            f"Checked: {len(reports)} concept(s) | "
            f"evidence_violations={len(evidence_violations)} | tier2_required={tier2_cnt}"
        )
        for v in evidence_violations:
            print(
                f"  [EVIDENCE BLOCKED] {v['path']} ({v['status']}, "
                f"-{v['deleted_body_lines']}L / -{v['deleted_body_bytes']}B, "
                f"shingle={v['union_shingle_conservation']}, lost_anchors={v['unaccounted_anchor_count']})"
            )
        for r in reports:
            unacc = sum(len(v) for v in r["unaccounted_anchors"].values())
            if r["tier2_required"] or unacc > 0 or r["lost_blocks"] or r["exempted_reason"]:
                tag = "TIER2" if r["tier2_required"] else (r["exempted_reason"] or "ADVISORY")
                print(
                    f"  [{tag}] {r['path']} ({r['mutability_before']}, {r['status']}, "
                    f"del={r['deleted_hunk_bytes']}B/{r['deleted_ratio']*100:.1f}%, "
                    f"shingle={r['union_shingle_conservation']}, lost_anchors={unacc}, "
                    f"lost_blocks={len(r['lost_blocks'])})"
                )

    if evidence_violations:
        return 1
    if args.strict_loss and not args.fail_on_evidence_only:
        for r in reports:
            if r["exempted_reason"] is not None:
                continue
            unacc = sum(len(v) for v in r["unaccounted_anchors"].values())
            if r["tier2_required"] or unacc > 0 or r["lost_blocks"]:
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
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Optional flat .okf-garden.yaml host policy path (resolved from CWD)",
    )
    parser.add_argument("--stale-days", type=int, default=30)
    parser.add_argument("--locale", type=str, default=None, help="Locale pack (en, ko, or none to disable)")
    parser.add_argument("--stale-pattern", type=str, default=None)
    parser.add_argument("--max-bytes", type=int, default=40960)
    parser.add_argument("--max-lines", type=int, default=650)
    parser.add_argument("--max-log-bytes", type=int, default=45056)
    parser.add_argument("--max-log-lines", type=int, default=750)
    parser.add_argument("--flat-limit", type=int, default=25)
    parser.add_argument("--max-depth", type=int, default=3)
    parser.add_argument("--cluster-min", type=int, default=5)
    parser.add_argument(
        "--loss-check",
        action="store_true",
        help="Run deterministic Rewrite Loss-Check (anchor delta, 24-char union shingles, evidence protection)",
    )
    parser.add_argument("--base", type=str, default=None, help="Git base ref for --loss-check (default: HEAD)")
    parser.add_argument("--target", type=str, default=None, help="Git target ref for --loss-check (default: working tree)")
    parser.add_argument("--staged", action="store_true", help="Compare staged Git index against --base (default: HEAD)")
    parser.add_argument(
        "--snapshot",
        nargs="?",
        const="__AUTO__",
        default=None,
        help="Gitless pre-edit snapshot directory (defaults to latest YYYYMMDD-HHMMSS under backup_dir)",
    )
    parser.add_argument(
        "--backup-dir",
        type=Path,
        default=None,
        help="Optional backup root directory for --snapshot lookup (resolved from CWD; default: <bundle-root>/.okf-backups)",
    )
    parser.add_argument(
        "--gitless",
        action="store_true",
        help="Force Gitless snapshot mode for --loss-check",
    )
    parser.add_argument(
        "--archive-dir",
        type=Path,
        default=None,
        help="Optional external archive directory for union conservation check (resolved from CWD)",
    )
    parser.add_argument(
        "--fail-on-evidence-only",
        action="store_true",
        help="Exit 1 only on immutable evidence hard-block violations (ideal for pre-commit hooks)",
    )
    parser.add_argument(
        "--strict-loss",
        action="store_true",
        help="Exit 1 on non-exempted Full Loss-Check / Tier 2 findings in addition to evidence violations",
    )
    parser.add_argument(
        "--allow-evidence-edit",
        action="store_true",
        help="Explicitly override immutable evidence body deletion hard-block",
    )
    args = parser.parse_args()
    return run_audit(args)


if __name__ == "__main__":
    sys.exit(main())
