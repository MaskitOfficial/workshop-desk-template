#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Cross-OS Tri-Agent Sub-Workspace Harness Diagnoser, Wirer & Verifier.

Pure Python 3.11+ stdlib, zero outbound network (offline-safe, zero-bias).

Modes:
  --diagnose <dir>  100% read-only inspection (0-byte mutation asserted).
  --wire <dir>      Content-preserving physical compatibility & safety plumbing
                    (AGENTS.md/CLAUDE.md, .agents/skills <-> .claude/skills,
                    .gitattributes, .gitignore, .claude/settings.json, and
                    pure-POSIX #!/bin/sh .githooks/).
  <dir>             Default read-only deterministic hard gate (Exit 0 / 1).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
HANGUL_RE = re.compile(r"[\uac00-\ud7a3]")
HARDCODED_HOME_RE = re.compile(
    r"(?:/Users/[^/\s\"']+|/home/[^/\s\"']+|[A-Za-z]:\\Users\\[^\\\s\"']+)(?:/|\\)\.claude\b"
)

SKIP_WALK_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".next",
    ".astro",
    "dist",
    "build",
    "target",
}

BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".pdf",
    ".xlsx", ".xls", ".docx", ".pptx", ".hwp", ".hwpx", ".zip", ".tar",
    ".gz", ".7z", ".rar", ".woff", ".woff2", ".m4a", ".mp4", ".mov",
    ".webm", ".mp3", ".wav", ".exe", ".dll", ".so", ".dylib", ".pyc",
}

CLOUD_SYNC_MARKERS = (
    "onedrive",
    "icloud",
    "mobile documents",
    "library/cloudstorage",
    "dropbox",
    "google drive",
    "my drive",
    "naver mybox",
    "mybox",
)

REQUIRED_CLAUDE_DENY_RULES = (
    "Read(./.env)",
    "Edit(./.env)",
    "Write(./.env)",
    "Read(**/.env)",
    "Edit(**/.env)",
    "Write(**/.env)",
    "Read(./.env.local)",
    "Edit(./.env.local)",
    "Read(**/.env.local)",
    "Read(./.dev.vars)",
    "Edit(./.dev.vars)",
    "Read(**/.dev.vars)",
    "Read(**/*.pem)",
    "Read(**/*.key)",
    "Read(./.mcp.json)",
    "Read(./.agents/mcp_config.json)",
    "Read(./.codex/config.toml)",
    "Bash(cat:*.env*)",
)

FORBIDDEN_CLAUDE_WILDCARDS = (
    "Read(./.env.*)",
    "Edit(./.env.*)",
    "Write(./.env.*)",
    "Read(**/.env.*)",
    "Edit(**/.env.*)",
    "Write(**/.env.*)",
)

REQUIRED_GITIGNORE_LINES = (
    ".env",
    ".env.*",
    "!.env.example",
    ".dev.vars",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    ".mcp.json",
    ".agents/mcp_config.json",
    ".codex/config.toml",
    ".claude/settings.local.json",
    ".claude/skills",
    ".claude/skills/",
)

REQUIRED_GITATTRIBUTES_LINES = (
    "* text=auto eol=lf",
    "*.sh text eol=lf",
    ".githooks/* text eol=lf",
    "*.py text eol=lf",
    "*.md text eol=lf",
    "*.json text eol=lf",
    "*.toml text eol=lf",
    "*.yml text eol=lf",
    "*.yaml text eol=lf",
)

FORBIDDEN_TRACKED_RE = re.compile(
    r"(^|/)\.env($|\.(?!example$))"
    r"|(^|/)\.dev\.vars$"
    r"|(^|/)\.agents/mcp_config\.json$"
    r"|(^|/)\.mcp\.json$"
    r"|(^|/)\.codex/config\.toml$"
    r"|(^|/)\.claude/settings\.local\.json$"
    r"|(^|/)\.claude/skills(/|$)"
    r"|\.(pem|key|p12|pfx)$",
    re.IGNORECASE,
)

# Constructed dynamically so static self-scans never flag a contiguous PEM header literal.
PEM_KEY_RE = re.compile("-----BEGIN [A-Z0-9 ]*PRIVATE" + " KEY-----")

TOKEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Anthropic API Key", re.compile(r"(?<![A-Za-z0-9_-])sk-ant-[A-Za-z0-9_-]{8,}")),
    ("OpenAI Project Key", re.compile(r"(?<![A-Za-z0-9_-])sk-proj-[A-Za-z0-9_-]{8,}")),
    ("GitHub Classic PAT", re.compile(r"(?<![A-Za-z0-9_-])ghp_[A-Za-z0-9]{12,}")),
    ("GitHub Fine-Grained PAT", re.compile(r"(?<![A-Za-z0-9_-])github_pat_[A-Za-z0-9_]{12,}")),
    ("Slack Bot Token", re.compile(r"(?<![A-Za-z0-9_-])xoxb-[A-Za-z0-9-]{8,}")),
    ("Slack User Token", re.compile(r"(?<![A-Za-z0-9_-])xoxp-[A-Za-z0-9-]{8,}")),
    ("Google API Key", re.compile(r"(?<![A-Za-z0-9_-])AIza[0-9A-Za-z_-]{35}(?![A-Za-z0-9_-])")),
    ("AWS Access Key ID", re.compile(r"(?<![A-Za-z0-9_-])AKIA[0-9A-Z]{16}(?![A-Za-z0-9_-])")),
    ("Private Key PEM Header", PEM_KEY_RE),
)

KOREAN_RRN_RE = re.compile(
    r"(?<![0-9A-Za-z-])\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])-[1-8]\d{6}(?![0-9A-Za-z])"
)

MINIMAL_AGENTS_STUB = (
    "# AGENTS.md\n\n"
    "Define workspace rules, workflows, and verification commands here.\n"
)


def configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def is_junction(path: Path) -> bool:
    if hasattr(os.path, "isjunction"):
        return os.path.isjunction(path)
    if os.name != "nt":
        return False
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if hasattr(stat, "IO_REPARSE_TAG_MOUNT_POINT") and hasattr(st, "st_reparse_tag"):
        return st.st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT
    attrs = getattr(st, "st_file_attributes", 0)
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return bool(attrs & reparse_flag) and not path.is_symlink()


def is_link_or_junction(path: Path) -> bool:
    return path.is_symlink() or is_junction(path)


def safely_remove_link_or_dir(path: Path) -> None:
    if not path.exists() and not is_link_or_junction(path):
        return
    if path.is_symlink():
        path.unlink()
    elif is_junction(path):
        os.rmdir(path)
    elif path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()


def create_skills_link(link_path: Path, target_dir: Path) -> str:
    link_path.parent.mkdir(parents=True, exist_ok=True)
    safely_remove_link_or_dir(link_path)
    if os.name != "nt":
        os.symlink("../.agents/skills", link_path, target_is_directory=True)
        return "posix-symlink"
    try:
        import _winapi  # type: ignore[import-not-found]

        _winapi.CreateJunction(str(target_dir.resolve()), str(link_path.resolve()))
        return "windows-junction"
    except Exception:
        res = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link_path.resolve()), str(target_dir.resolve())],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0:
            return "windows-junction-mklink"
        os.symlink(str(target_dir.resolve()), link_path, target_is_directory=True)
        return "windows-symlink"


def run_git(args: list[str], cwd: Path) -> tuple[int, bytes, bytes]:
    git_bin = shutil.which("git")
    if not git_bin:
        return 127, b"", b"git not installed"
    proc = subprocess.run([git_bin, *args], cwd=str(cwd), capture_output=True, check=False)
    return proc.returncode, proc.stdout, proc.stderr


def write_lf_text(path: Path, text: str, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if normalized and not normalized.endswith("\n"):
        normalized += "\n"
    path.write_bytes(normalized.encode("utf-8"))
    if executable and os.name != "nt":
        mode = path.stat().st_mode
        path.chmod(mode | 0o755)


def normalize_file_lf(path: Path) -> bool:
    if is_link_or_junction(path) or not path.is_file():
        return False
    raw = path.read_bytes()
    if b"\r\n" not in raw:
        return False
    path.write_bytes(raw.replace(b"\r\n", b"\n"))
    return True


def backup_root(target: Path) -> Path:
    if (target / ".git").is_dir():
        return target / ".git" / "harness-backup"
    return target / ".claude" / "harness-backup"


def snapshot_tree(root: Path) -> dict[str, tuple[int, int]]:
    snap: dict[str, tuple[int, int]] = {}
    if not root.exists():
        return snap
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        current = Path(dirpath)
        kept: list[str] = []
        for d in sorted(dirnames):
            dp = current / d
            if is_link_or_junction(dp) or d in SKIP_WALK_DIRS:
                continue
            kept.append(d)
        dirnames[:] = kept
        for f in sorted(filenames):
            fp = current / f
            try:
                st = os.lstat(fp)
            except OSError:
                continue
            rel = fp.relative_to(root).as_posix()
            snap[rel] = (st.st_size, st.st_mtime_ns)
    return snap


def detect_path_traps(target: Path, desk_root: Path | None) -> list[str]:
    traps: list[str] = []
    resolved = target.expanduser().resolve()
    norm = resolved.as_posix().lower()
    parts = [p.lower() for p in resolved.parts if p and p not in {"/", "\\"}]

    if any(m in norm for m in CLOUD_SYNC_MARKERS):
        traps.append("cloud-sync-folder")
    if any(p in {"downloads", "다운로드"} for p in parts):
        traps.append("downloads-folder")
    if (
        "appdata/local/temp" in norm
        or "windows/temp" in norm
        or "/var/folders/" in norm
        or ".zip/" in (norm + "/")
        or any(p.endswith(".zip") or p.startswith(("temp1_", "temp2_")) for p in parts)
    ):
        traps.append("temp-or-zip-preview")
    if len(parts) >= 2:
        a = re.sub(r"\s*\(\d+\)$", "", parts[-2])
        b = re.sub(r"\s*\(\d+\)$", "", parts[-1])
        if a == b and len(a) > 3:
            traps.append("double-zip-wrapper")

    check_desk = desk_root.expanduser().resolve() if desk_root else None
    if check_desk is None:
        for parent in resolved.parents:
            if (parent / "kb" / "index.md").is_file() and (parent / "AGENTS.md").is_file():
                check_desk = parent
                break
    if check_desk is not None:
        try:
            resolved.relative_to(check_desk)
            if resolved != check_desk:
                traps.append(f"nested-inside-desk ({check_desk})")
        except ValueError:
            pass
    return traps


def parse_skill_frontmatter(path: Path) -> tuple[bool, dict[str, str]]:
    text = path.read_text(encoding="utf-8-sig", errors="replace").replace("\r\n", "\n")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return False, {}
    meta: dict[str, str] = {}
    current_key: str | None = None
    for line in lines[1:]:
        if line.strip() == "---":
            return True, meta
        if ":" in line and not line.startswith((" ", "\t", "-")):
            k, v = line.split(":", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if v in {">", ">-", "|", "|-", ">+", "|+"}:
                meta[k] = ""
                current_key = k
            else:
                meta[k] = v
                current_key = None
        elif current_key and line.startswith((" ", "\t")):
            meta[current_key] = (meta[current_key] + " " + line.strip()).strip()
    return False, {}


def validate_claude_settings(settings_path: Path) -> list[str]:
    issues: list[str] = []
    if settings_path.is_symlink() or not settings_path.is_file():
        return [".claude/settings.json is missing or not a regular file."]
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [f".claude/settings.json JSON parse error: {exc}"]
    perms = data.get("permissions") if isinstance(data, dict) else None
    deny = perms.get("deny") if isinstance(perms, dict) else None
    if not isinstance(deny, list):
        return [".claude/settings.json must contain permissions.deny array."]
    deny_set = {str(x) for x in deny}
    for req in REQUIRED_CLAUDE_DENY_RULES:
        if req not in deny_set:
            issues.append(f".claude/settings.json permissions.deny missing '{req}'.")
    for bad in FORBIDDEN_CLAUDE_WILDCARDS:
        if bad in deny_set:
            issues.append(f".claude/settings.json must NOT contain wildcard '{bad}' (blocks .env.example).")
    return issues


def list_git_index_issues(target: Path) -> tuple[list[str], list[str]]:
    symlinks: list[str] = []
    forbidden: list[str] = []
    if not (target / ".git").is_dir():
        return symlinks, forbidden
    rc, raw, _ = run_git(["ls-files", "-s", "-z"], target)
    if rc != 0:
        return symlinks, forbidden
    for entry in raw.split(b"\x00"):
        if not entry:
            continue
        line = entry.decode("utf-8", errors="replace")
        meta, _, rel = line.partition("\t")
        parts = meta.split()
        if parts and parts[0] == "120000":
            symlinks.append(rel)
        if rel and FORBIDDEN_TRACKED_RE.search(rel):
            forbidden.append(rel)
    return symlinks, forbidden


def scan_workspace_leaks(target: Path) -> list[str]:
    leaks: list[str] = []
    for dirpath, dirnames, filenames in os.walk(target, followlinks=False):
        current = Path(dirpath)
        kept: list[str] = []
        for d in sorted(dirnames):
            dp = current / d
            rel_d = dp.relative_to(target).as_posix()
            if is_link_or_junction(dp) or d in SKIP_WALK_DIRS or rel_d == ".claude/harness-backup":
                continue
            kept.append(d)
        dirnames[:] = kept
        for f in sorted(filenames):
            fp = current / f
            if is_link_or_junction(fp) or fp.suffix.lower() in BINARY_EXTENSIONS:
                continue
            rel = fp.relative_to(target).as_posix()
            if FORBIDDEN_TRACKED_RE.search(rel):
                continue
            try:
                raw = fp.read_bytes()
            except OSError:
                continue
            if len(raw) > 2_000_000 or b"\x00" in raw[:8192]:
                continue
            text = raw.decode("utf-8", errors="replace")
            for label, pat in TOKEN_PATTERNS:
                if pat.search(text):
                    leaks.append(f"{rel}: potential {label} detected.")
            if KOREAN_RRN_RE.search(text):
                leaks.append(f"{rel}: potential Korean RRN pattern detected.")
    return leaks


def build_pre_commit_hook() -> str:
    return (
        "#!/bin/sh\n"
        "# Managed by build-harness (pure POSIX sh)\n"
        "set -eu\n\n"
        "staged_files=$(git diff --cached --name-only --diff-filter=ACMR)\n"
        'if [ -z "$staged_files" ]; then\n'
        "  exit 0\n"
        "fi\n\n"
        "blocked=0\n"
        'OLD_IFS="$IFS"\n'
        "IFS='\n'\n"
        "for f in $staged_files; do\n"
        '  case "$f" in\n'
        "    .env|*/.env|.env.example|*/.env.example)\n"
        '      case "$f" in\n'
        "        .env.example|*/.env.example) ;;\n"
        "        *)\n"
        '          echo "[Harness Pre-Commit] Blocked secret file: $f" >&2\n'
        "          blocked=1\n"
        "          ;;\n"
        "      esac\n"
        "      ;;\n"
        "    .env.*|*/.env.*|.dev.vars|*/.dev.vars|*.pem|*.key|*.p12|*.pfx|.mcp.json|*/.mcp.json|.agents/mcp_config.json|*/.agents/mcp_config.json|.codex/config.toml|*/.codex/config.toml|.claude/settings.local.json|*/.claude/settings.local.json)\n"
        '      echo "[Harness Pre-Commit] Blocked secret/local-config file: $f" >&2\n'
        "      blocked=1\n"
        "      ;;\n"
        "  esac\n"
        "done\n"
        'IFS="$OLD_IFS"\n\n'
        'if [ "$blocked" -ne 0 ]; then\n'
        "  exit 1\n"
        "fi\n\n"
        'added_lines=$(git diff --cached -U0 -- . | LC_ALL=C grep -E "^\\+[^+]" || true)\n'
        'if [ -z "$added_lines" ]; then\n'
        "  exit 0\n"
        "fi\n\n"
        'BEGIN_MARK="-----BEGIN"\n'
        'END_MARK="PRIVATE KEY-----"\n'
        'PEM_PAT="${BEGIN_MARK} [A-Z0-9 ]*${END_MARK}"\n'
        'TOKEN_PAT="(^|[^A-Za-z0-9_-])(sk-ant-[A-Za-z0-9_-]{8,}|sk-proj-[A-Za-z0-9_-]{8,}|ghp_[A-Za-z0-9]{12,}|github_pat_[A-Za-z0-9_]{12,}|xoxb-[A-Za-z0-9-]{8,}|xoxp-[A-Za-z0-9-]{8,}|AIza[0-9A-Za-z_-]{35}|AKIA[0-9A-Z]{16})"\n'
        'RRN_PAT="(^|[^0-9A-Za-z-])[0-9]{2}(0[1-9]|1[0-2])(0[1-9]|[12][0-9]|3[01])-[1-8][0-9]{6}([^0-9A-Za-z]|$)"\n\n'
        'if printf "%s\\n" "$added_lines" | LC_ALL=C grep -Eq "$TOKEN_PAT"; then\n'
        '  echo "[Harness Pre-Commit] Blocked: potential API token detected in staged diff." >&2\n'
        "  exit 1\n"
        "fi\n"
        'if printf "%s\\n" "$added_lines" | LC_ALL=C grep -Eq "$PEM_PAT"; then\n'
        '  echo "[Harness Pre-Commit] Blocked: PEM private key detected in staged diff." >&2\n'
        "  exit 1\n"
        "fi\n"
        'if printf "%s\\n" "$added_lines" | LC_ALL=C grep -Eq "$RRN_PAT"; then\n'
        '  echo "[Harness Pre-Commit] Blocked: potential Korean RRN pattern detected in staged diff." >&2\n'
        "  exit 1\n"
        "fi\n"
        "exit 0\n"
    )


def build_pre_push_hook(policy: str, allowed_remotes: list[str]) -> str:
    if policy == "local-only":
        return (
            "#!/bin/sh\n"
            "# Managed by build-harness (policy: local-only, pure POSIX sh)\n"
            "set -eu\n\n"
            'if [ "${ALLOW_HARNESS_PUSH_OVERRIDE:-0}" = "1" ]; then\n'
            "  exit 0\n"
            "fi\n\n"
            'remote_name="${1:-unknown}"\n'
            'remote_url="${2:-unknown}"\n'
            'echo "[Harness Push Guard] Blocked git push to $remote_name ($remote_url): repository policy is local-only." >&2\n'
            'echo "[Harness Push Guard] Export ALLOW_HARNESS_PUSH_OVERRIDE=1 only if intentionally overriding." >&2\n'
            "exit 1\n"
        )

    case_arms = []
    for raw_pat in allowed_remotes:
        sanitized = raw_pat.strip().replace('"', "").replace("'", "").replace("\n", "")
        if sanitized:
            case_arms.append(f'  *"{sanitized}"*) exit 0 ;;')
    arms_block = "\n".join(case_arms)
    return (
        "#!/bin/sh\n"
        "# Managed by build-harness (policy: private-allowlist, pure POSIX sh)\n"
        "set -eu\n\n"
        'if [ "${ALLOW_HARNESS_PUSH_OVERRIDE:-0}" = "1" ]; then\n'
        "  exit 0\n"
        "fi\n\n"
        'remote_name="${1:-unknown}"\n'
        'remote_url="${2:-unknown}"\n'
        'case "$remote_url" in\n'
        f"{arms_block}\n"
        "esac\n\n"
        'echo "[Harness Push Guard] Blocked git push to unauthorized remote $remote_name ($remote_url)." >&2\n'
        'echo "[Harness Push Guard] Allowed remote patterns did not match. Export ALLOW_HARNESS_PUSH_OVERRIDE=1 to override." >&2\n'
        "exit 1\n"
    )


def merge_lines_file(path: Path, required_lines: tuple[str, ...]) -> bool:
    existing_lines: list[str] = []
    if path.is_file():
        existing_lines = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").splitlines()
    existing_set = {ln.strip() for ln in existing_lines}
    added = [ln for ln in required_lines if ln not in existing_set]
    if not added and path.is_file():
        return normalize_file_lf(path)
    out = list(existing_lines)
    if out and out[-1].strip():
        out.append("")
    out.extend(added)
    write_lf_text(path, "\n".join(out) + "\n")
    return True


def merge_claude_settings(settings_path: Path) -> bool:
    data: dict[str, Any] = {}
    if settings_path.is_file() and not settings_path.is_symlink():
        try:
            loaded = json.loads(settings_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            data = {}
    perms = data.get("permissions")
    if not isinstance(perms, dict):
        perms = {}
        data["permissions"] = perms
    deny = perms.get("deny")
    if not isinstance(deny, list):
        deny = []
    cleaned = [str(item) for item in deny if str(item) not in FORBIDDEN_CLAUDE_WILDCARDS]
    for rule in REQUIRED_CLAUDE_DENY_RULES:
        if rule not in cleaned:
            cleaned.append(rule)
    perms["deny"] = cleaned
    write_lf_text(settings_path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    return True


def run_diagnose(target: Path, desk_root: Path | None) -> dict[str, Any]:
    exists = target.is_dir()
    before = snapshot_tree(target) if exists else {}
    traps = detect_path_traps(target, desk_root)
    gaps: list[str] = []
    inventory: dict[str, Any] = {"exists": exists}

    if exists:
        agents_md = target / "AGENTS.md"
        claude_md = target / "CLAUDE.md"
        gemini_md = target / "GEMINI.md"
        agents_skills = target / ".agents" / "skills"
        claude_skills = target / ".claude" / "skills"
        claude_agents = target / ".claude" / "agents"

        inventory.update(
            {
                "has_git": (target / ".git").is_dir(),
                "has_agents_md": agents_md.is_file(),
                "has_claude_md": claude_md.exists() or claude_md.is_symlink(),
                "has_gemini_md": gemini_md.exists() or gemini_md.is_symlink(),
                "has_skills_lock": (target / "skills-lock.json").is_file(),
                "has_package_json": (target / "package.json").is_file(),
                "has_pyproject_toml": (target / "pyproject.toml").is_file(),
                "agents_skills": sorted(p.name for p in agents_skills.iterdir() if p.is_dir())
                if agents_skills.is_dir() and not is_link_or_junction(agents_skills)
                else [],
                "claude_skills_linked": is_link_or_junction(claude_skills),
                "claude_agents_files": sorted(p.name for p in claude_agents.glob("*.md"))
                if claude_agents.is_dir()
                else [],
                "githooks": sorted(p.name for p in (target / ".githooks").iterdir() if p.is_file())
                if (target / ".githooks").is_dir()
                else [],
            }
        )

        if not agents_md.is_file():
            gaps.append("Missing canonical AGENTS.md (Codex and Antigravity entrypoint).")
        if claude_md.exists() and not agents_md.is_file():
            gaps.append("Claude-only CLAUDE.md found without AGENTS.md.")
        elif claude_md.is_file() and agents_md.is_file():
            try:
                same = os.path.samefile(agents_md, claude_md)
            except OSError:
                same = False
            if not same and claude_md.read_text(encoding="utf-8", errors="replace").strip() != "@AGENTS.md":
                gaps.append("CLAUDE.md diverges from AGENTS.md (not @AGENTS.md and not linked).")
        if gemini_md.exists() or gemini_md.is_symlink():
            gaps.append("GEMINI.md present (Antigravity reads AGENTS.md natively; avoid split-brain).")
        if claude_skills.is_dir() and not is_link_or_junction(claude_skills):
            gaps.append(".claude/skills is an unlinked real directory (should link to .agents/skills).")
        elif not is_link_or_junction(claude_skills):
            gaps.append(".claude/skills link to .agents/skills is missing.")
        if inventory["claude_agents_files"]:
            gaps.append(
                f"Vendor-locked .claude/agents/*.md present ({len(inventory['claude_agents_files'])}): "
                + ", ".join(inventory["claude_agents_files"])
            )

        git_symlinks, git_forbidden = list_git_index_issues(target)
        if git_symlinks:
            gaps.append(f"Git index mode-120000 symlinks detected: {', '.join(git_symlinks)}")
        if git_forbidden:
            gaps.append(f"Tracked secret/local-config/skills-link paths in Git index: {', '.join(git_forbidden)}")

        gaps.extend(validate_claude_settings(target / ".claude" / "settings.json"))
        if not (target / ".gitattributes").is_file():
            gaps.append("Missing .gitattributes LF enforcement.")
        if not (target / ".gitignore").is_file():
            gaps.append("Missing .gitignore secret and .claude/skills exclusions.")

        for p in [agents_md, claude_md, *(target / ".githooks").glob("*")] if (target / ".githooks").is_dir() else [agents_md, claude_md]:
            if p.is_file() and not is_link_or_junction(p) and b"\r\n" in p.read_bytes():
                gaps.append(f"CRLF line endings detected in {p.relative_to(target).as_posix()}.")

        for md_path in sorted(target.rglob("*.md")):
            if any(part in SKIP_WALK_DIRS for part in md_path.relative_to(target).parts):
                continue
            if is_link_or_junction(md_path):
                continue
            raw = md_path.read_bytes()
            rel = md_path.relative_to(target).as_posix()
            if b"\r\n" in raw and rel.startswith((".agents/skills/", ".claude/skills/")):
                gaps.append(f"CRLF line endings detected in {rel}.")
            if HARDCODED_HOME_RE.search(raw.decode("utf-8", errors="replace")):
                gaps.append(f"Hardcoded user home .claude path detected in {rel}.")

    after = snapshot_tree(target) if exists else {}
    if before != after:
        raise RuntimeError("Read-only violation: target tree changed during --diagnose!")

    return {
        "mode": "diagnose",
        "target": str(target.resolve()),
        "read_only_verified": True,
        "path_traps": traps,
        "inventory": inventory,
        "gaps": gaps,
    }


def run_wire(
    target: Path,
    push_policy: str,
    allowed_remotes: list[str],
    no_git_init: bool,
    retire_claude_agents: bool,
) -> dict[str, Any]:
    if push_policy == "private-allowlist" and not [p for p in allowed_remotes if p.strip()]:
        raise SystemExit("ERROR: --push-policy private-allowlist requires at least one --allow-remote <pattern>.")

    target.mkdir(parents=True, exist_ok=True)
    actions: list[str] = []
    backups: list[str] = []

    if not no_git_init and not (target / ".git").is_dir() and shutil.which("git"):
        rc, _, _ = run_git(["init"], target)
        if rc == 0:
            actions.append("Initialized Git repository (.git).")

    has_git = (target / ".git").is_dir()
    b_root = backup_root(target)

    # 1. Entrypoints: AGENTS.md + CLAUDE.md (@AGENTS.md\n) + retire GEMINI.md
    agents_md = target / "AGENTS.md"
    claude_md = target / "CLAUDE.md"
    gemini_md = target / "GEMINI.md"

    if gemini_md.exists() or gemini_md.is_symlink():
        gem_text = gemini_md.read_text(encoding="utf-8", errors="replace") if gemini_md.is_file() else ""
        if not agents_md.is_file() and gem_text.strip() and gem_text.strip() != "@AGENTS.md":
            write_lf_text(agents_md, gem_text)
            actions.append("Promoted GEMINI.md -> AGENTS.md.")
        elif gem_text.strip() and gem_text.strip() != "@AGENTS.md":
            if not agents_md.is_file() or agents_md.read_text(encoding="utf-8", errors="replace").strip() != gem_text.strip():
                bak = b_root / "GEMINI.md.bak"
                write_lf_text(bak, gem_text)
                backups.append(str(bak.relative_to(target).as_posix()))
        safely_remove_link_or_dir(gemini_md)
        if has_git:
            run_git(["rm", "--cached", "--ignore-unmatch", "GEMINI.md"], target)
        actions.append("Removed GEMINI.md (Antigravity loads AGENTS.md natively).")

    if not agents_md.is_file():
        if claude_md.is_file():
            c_text = claude_md.read_text(encoding="utf-8", errors="replace")
            if c_text.strip() and c_text.strip() != "@AGENTS.md":
                write_lf_text(agents_md, c_text)
                actions.append("Promoted CLAUDE.md -> AGENTS.md.")
            else:
                write_lf_text(agents_md, MINIMAL_AGENTS_STUB)
                actions.append("Created minimal AGENTS.md stub.")
        else:
            write_lf_text(agents_md, MINIMAL_AGENTS_STUB)
            actions.append("Created minimal AGENTS.md stub.")
    else:
        if normalize_file_lf(agents_md):
            actions.append("Normalized AGENTS.md line endings to LF.")

    if claude_md.exists() or claude_md.is_symlink():
        same_file = False
        if claude_md.is_file() and agents_md.is_file():
            try:
                same_file = os.path.samefile(agents_md, claude_md)
            except OSError:
                same_file = False
        if not same_file and claude_md.is_file():
            c_text = claude_md.read_text(encoding="utf-8", errors="replace")
            a_text = agents_md.read_text(encoding="utf-8", errors="replace")
            if c_text.strip() and c_text.strip() != "@AGENTS.md" and c_text.strip() != a_text.strip():
                bak = b_root / "CLAUDE.md.bak"
                write_lf_text(bak, c_text)
                backups.append(str(bak.relative_to(target).as_posix()))
                actions.append(f"Backed up divergent CLAUDE.md -> {bak.relative_to(target).as_posix()}.")
        if claude_md.is_symlink() and has_git:
            run_git(["rm", "--cached", "--ignore-unmatch", "CLAUDE.md"], target)
        safely_remove_link_or_dir(claude_md)

    write_lf_text(claude_md, "@AGENTS.md\n")
    actions.append("Wrote regular LF CLAUDE.md (@AGENTS.md, 0 Git symlinks).")

    # 2. Skills SSoT (.agents/skills/) + OS-native .claude/skills link
    agents_skills = target / ".agents" / "skills"
    claude_skills = target / ".claude" / "skills"

    if is_link_or_junction(agents_skills):
        resolved_src = agents_skills.resolve()
        safely_remove_link_or_dir(agents_skills)
        if resolved_src.is_dir():
            shutil.copytree(resolved_src, agents_skills)
        else:
            agents_skills.mkdir(parents=True, exist_ok=True)
    else:
        agents_skills.mkdir(parents=True, exist_ok=True)

    if claude_skills.is_dir() and not is_link_or_junction(claude_skills):
        same_dir = False
        try:
            same_dir = os.path.samefile(claude_skills, agents_skills)
        except OSError:
            same_dir = False
        if not same_dir:
            for item in sorted(claude_skills.iterdir()):
                dest = agents_skills / item.name
                if not dest.exists():
                    if item.is_dir():
                        shutil.copytree(item, dest)
                    else:
                        shutil.copy2(item, dest)
                    actions.append(f"Migrated .claude/skills/{item.name} -> .agents/skills/{item.name}.")
                else:
                    bak = b_root / "claude-skills" / item.name
                    if bak.exists():
                        safely_remove_link_or_dir(bak)
                    bak.parent.mkdir(parents=True, exist_ok=True)
                    if item.is_dir():
                        shutil.copytree(item, bak)
                    else:
                        shutil.copy2(item, bak)
                    backups.append(str(bak.relative_to(target).as_posix()))
            safely_remove_link_or_dir(claude_skills)

    if has_git:
        run_git(["rm", "-r", "--cached", "--ignore-unmatch", ".claude/skills"], target)

    link_kind = create_skills_link(claude_skills, agents_skills)
    actions.append(f"Linked .claude/skills -> .agents/skills ({link_kind}).")

    # 3. Optional retirement of vendor-locked .claude/agents/*.md
    claude_agents = target / ".claude" / "agents"
    if retire_claude_agents and claude_agents.is_dir():
        retired = 0
        for md in sorted(claude_agents.glob("*.md")):
            bak = b_root / "claude-agents" / md.name
            bak.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(md, bak)
            md.unlink()
            backups.append(str(bak.relative_to(target).as_posix()))
            retired += 1
        if retired:
            actions.append(f"Retired {retired} .claude/agents/*.md file(s) into {b_root.relative_to(target).as_posix()}/claude-agents/.")

    # 4. .gitattributes, .gitignore, .claude/settings.json, LF normalization
    if merge_lines_file(target / ".gitattributes", REQUIRED_GITATTRIBUTES_LINES):
        actions.append("Ensured .gitattributes LF rules.")
    if merge_lines_file(target / ".gitignore", REQUIRED_GITIGNORE_LINES):
        actions.append("Ensured .gitignore secret, MCP, and .claude/skills exclusions.")
    if merge_claude_settings(target / ".claude" / "settings.json"):
        actions.append("Ensured .claude/settings.json Credential Dual Lock rules.")

    for ext in ("*.md", "*.sh", "*.py"):
        for f in agents_skills.rglob(ext):
            normalize_file_lf(f)

    # 5. Pure-POSIX #!/bin/sh Git hooks (.githooks/)
    if has_git:
        hooks_dir = target / ".githooks"
        write_lf_text(hooks_dir / "pre-commit", build_pre_commit_hook(), executable=True)
        actions.append("Installed pure-POSIX .githooks/pre-commit (secret/token/RRN guard).")
        if push_policy in {"local-only", "private-allowlist"}:
            write_lf_text(
                hooks_dir / "pre-push",
                build_pre_push_hook(push_policy, allowed_remotes),
                executable=True,
            )
            actions.append(f"Installed pure-POSIX .githooks/pre-push (policy: {push_policy}).")
        run_git(["config", "core.hooksPath", ".githooks"], target)
        actions.append("Configured git core.hooksPath = .githooks.")

    return {
        "mode": "wire",
        "target": str(target.resolve()),
        "push_policy": push_policy,
        "actions": actions,
        "backups": backups,
    }


def run_verify(target: Path) -> dict[str, Any]:
    issues: list[str] = []
    warnings: list[str] = []
    checks: dict[str, str] = {}

    if not target.is_dir():
        return {
            "mode": "verify",
            "status": "FAIL",
            "target": str(target),
            "issues": [f"Target directory does not exist: {target}"],
            "warnings": [],
            "checks": {},
        }

    # 1. Entrypoints
    ep_issues: list[str] = []
    agents_md = target / "AGENTS.md"
    claude_md = target / "CLAUDE.md"
    gemini_md = target / "GEMINI.md"

    if is_link_or_junction(agents_md) or not agents_md.is_file():
        ep_issues.append("AGENTS.md must exist as a regular file.")
    else:
        raw_a = agents_md.read_bytes()
        if not raw_a.strip():
            ep_issues.append("AGENTS.md must be non-empty.")
        if b"\r\n" in raw_a:
            ep_issues.append("AGENTS.md must use LF line endings.")

    if not claude_md.exists() and not claude_md.is_symlink():
        ep_issues.append("CLAUDE.md is missing.")
    elif agents_md.is_file():
        same = False
        try:
            same = os.path.samefile(agents_md, claude_md)
        except OSError:
            same = False
        if not same:
            if claude_md.is_symlink() or not claude_md.is_file():
                ep_issues.append("CLAUDE.md must be a regular file containing '@AGENTS.md\\n' or valid link to AGENTS.md.")
            else:
                raw_c = claude_md.read_bytes()
                if b"\r\n" in raw_c:
                    ep_issues.append("CLAUDE.md must use LF line endings.")
                if raw_c.decode("utf-8", errors="replace").strip() != "@AGENTS.md":
                    ep_issues.append("CLAUDE.md does not match '@AGENTS.md' and is not linked to AGENTS.md.")

    if gemini_md.exists() or gemini_md.is_symlink():
        ep_issues.append("GEMINI.md is prohibited (Antigravity loads AGENTS.md natively).")

    issues.extend(ep_issues)
    checks["entrypoints"] = "PASS" if not ep_issues else "FAIL"

    # 2. Skills & vendor-locked agents
    sk_issues: list[str] = []
    agents_skills = target / ".agents" / "skills"
    claude_skills = target / ".claude" / "skills"
    claude_agents = target / ".claude" / "agents"

    if not agents_skills.is_dir() or is_link_or_junction(agents_skills):
        sk_issues.append(".agents/skills/ must exist as a regular directory.")
    else:
        if not is_link_or_junction(claude_skills):
            sk_issues.append(".claude/skills must be an OS-native symlink or NTFS junction pointing to .agents/skills.")
        else:
            try:
                if not os.path.samefile(claude_skills, agents_skills):
                    sk_issues.append(".claude/skills does not resolve to .agents/skills.")
            except OSError as exc:
                sk_issues.append(f".claude/skills resolution failed: {exc}")

        skill_dirs = sorted(p for p in agents_skills.iterdir() if p.is_dir() and not p.name.startswith("."))
        if not skill_dirs:
            warnings.append("No project-local skills under .agents/skills/ (valid for AGENTS.md-only workspaces).")
        for sd in skill_dirs:
            sm = sd / "SKILL.md"
            if is_link_or_junction(sm) or not sm.is_file():
                sk_issues.append(f"Missing regular SKILL.md: .agents/skills/{sd.name}/SKILL.md")
                continue
            if b"\r\n" in sm.read_bytes():
                sk_issues.append(f"CRLF detected in .agents/skills/{sd.name}/SKILL.md")
            ok, meta = parse_skill_frontmatter(sm)
            if not ok or not meta.get("name") or not meta.get("description"):
                sk_issues.append(f"Incomplete YAML frontmatter (name/description): .agents/skills/{sd.name}/SKILL.md")
            elif meta["name"] != sd.name or not SKILL_NAME_RE.fullmatch(meta["name"]) or len(meta["name"]) > 64:
                sk_issues.append(f"SKILL.md name ({meta['name']!r}) must match kebab-case folder name ({sd.name!r}).")
            elif HANGUL_RE.search(meta["description"]):
                sk_issues.append(f"SKILL.md frontmatter description must be English/ASCII: .agents/skills/{sd.name}/SKILL.md")

    if claude_agents.is_dir():
        legacy = sorted(claude_agents.glob("*.md"))
        if legacy:
            sk_issues.append(
                f"Vendor-locked .claude/agents/*.md files present ({len(legacy)}): "
                + ", ".join(p.name for p in legacy)
            )

    issues.extend(sk_issues)
    checks["skills"] = "PASS" if not sk_issues else "FAIL"

    # 3. Git index & EOL hygiene
    git_issues: list[str] = []
    has_git = (target / ".git").is_dir()
    if has_git:
        git_symlinks, git_forbidden = list_git_index_issues(target)
        for s in git_symlinks:
            git_issues.append(f"Git index symlink prohibited (mode 120000): {s}")
        for f in git_forbidden:
            git_issues.append(f"Tracked secret/local-config/skills-link file prohibited in Git index: {f}")

    gitattributes = target / ".gitattributes"
    if not gitattributes.is_file():
        git_issues.append("Missing .gitattributes with LF enforcement.")
    elif "eol=lf" not in gitattributes.read_text(encoding="utf-8", errors="replace"):
        git_issues.append(".gitattributes must enforce eol=lf.")

    for sh_path in sorted(target.rglob("*.sh")):
        if any(part in SKIP_WALK_DIRS for part in sh_path.relative_to(target).parts):
            continue
        if not is_link_or_junction(sh_path) and sh_path.is_file() and b"\r\n" in sh_path.read_bytes():
            git_issues.append(f"CRLF detected in shell script: {sh_path.relative_to(target).as_posix()}")

    issues.extend(git_issues)
    checks["git_and_eol"] = "PASS" if not git_issues else "FAIL"

    # 4. Security & pure-POSIX hooks
    sec_issues = validate_claude_settings(target / ".claude" / "settings.json")
    gitignore = target / ".gitignore"
    if not gitignore.is_file():
        sec_issues.append("Missing .gitignore.")
    else:
        gi_lines = {ln.strip() for ln in gitignore.read_text(encoding="utf-8", errors="replace").splitlines()}
        for req in (".env", ".claude/skills"):
            if req not in gi_lines:
                sec_issues.append(f".gitignore missing required entry '{req}'.")

    githooks_dir = target / ".githooks"
    if has_git:
        if githooks_dir.is_dir():
            rc, out, _ = run_git(["config", "--get", "core.hooksPath"], target)
            hooks_path = out.decode("utf-8", errors="replace").strip() if rc == 0 else ""
            if hooks_path != ".githooks":
                sec_issues.append(f"git core.hooksPath must be '.githooks' (found: {hooks_path!r}).")
            pre_commit = githooks_dir / "pre-commit"
            if not pre_commit.is_file():
                sec_issues.append("Missing .githooks/pre-commit hook.")
            for hk in sorted(githooks_dir.iterdir()):
                if hk.is_file():
                    if b"\r\n" in hk.read_bytes():
                        sec_issues.append(f"CRLF detected in .githooks/{hk.name}")
                    if os.name != "nt" and not os.access(hk, os.X_OK):
                        sec_issues.append(f"Hook is not executable: .githooks/{hk.name}")
        elif not (target / ".git" / "hooks" / "pre-commit").is_file():
            sec_issues.append("No active pre-commit secret guard found (.githooks/pre-commit or .git/hooks/pre-commit).")

    sec_issues.extend(scan_workspace_leaks(target))
    issues.extend(sec_issues)
    checks["security_and_hooks"] = "PASS" if not sec_issues else "FAIL"

    return {
        "mode": "verify",
        "status": "PASS" if not issues else "FAIL",
        "target": str(target.resolve()),
        "issues": issues,
        "warnings": warnings,
        "checks": checks,
    }


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Cross-OS Tri-Agent sub-workspace harness diagnoser, wirer, and verifier."
    )
    parser.add_argument("target_pos", nargs="?", help="Target sub-workspace directory path.")
    parser.add_argument("--target", dest="target_opt", help="Target sub-workspace directory path.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--diagnose", action="store_true", help="Read-only inspection (0-byte mutation asserted).")
    mode.add_argument("--wire", action="store_true", help="Wire physical cross-agent/cross-OS plumbing.")
    parser.add_argument("--desk-root", default=None, help="Host desk root path for nested-inside-desk detection.")
    parser.add_argument(
        "--push-policy",
        choices=("none", "local-only", "private-allowlist"),
        default="none",
        help="Git pre-push hook policy for --wire (default: none).",
    )
    parser.add_argument(
        "--allow-remote",
        action="append",
        default=[],
        help="Allowed remote URL substring/pattern for --push-policy private-allowlist (repeatable).",
    )
    parser.add_argument("--no-git-init", action="store_true", help="Do not run git init if .git is absent during --wire.")
    parser.add_argument(
        "--retire-claude-agents",
        action="store_true",
        help="Backup and remove vendor-locked .claude/agents/*.md files during --wire.",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args(argv)
    chosen = args.target_opt or args.target_pos
    if not chosen:
        parser.error("Target directory is required (pass <target> or --target <target>).")
    args.target_path = Path(chosen).expanduser()
    return args


def main(argv: list[str] | None = None) -> int:
    configure_utf8_stdio()
    args = parse_args(sys.argv[1:] if argv is None else argv)
    target: Path = args.target_path
    desk_root = Path(args.desk_root).expanduser() if args.desk_root else None

    if args.diagnose:
        res = run_diagnose(target, desk_root)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"=== HARNESS DIAGNOSE: {res['target']} (read-only verified) ===")
            if res["path_traps"]:
                print("PATH TRAPS:")
                for t in res["path_traps"]:
                    print(f"  - [WARN] {t}")
            inv = res["inventory"]
            print(f"EXISTS: {inv.get('exists')} | GIT: {inv.get('has_git', False)}")
            if inv.get("exists"):
                print(
                    f"ENTRYPOINTS: AGENTS.md={inv['has_agents_md']} CLAUDE.md={inv['has_claude_md']} "
                    f"GEMINI.md={inv['has_gemini_md']}"
                )
                print(
                    f"SKILLS: .agents/skills={inv['agents_skills']} | .claude/skills linked={inv['claude_skills_linked']} "
                    f"| .claude/agents={inv['claude_agents_files']}"
                )
            if res["gaps"]:
                print(f"GAPS ({len(res['gaps'])}):")
                for g in res["gaps"]:
                    print(f"  - {g}")
            else:
                print("GAPS: none detected.")
        return 0

    if args.wire:
        res = run_wire(
            target=target,
            push_policy=args.push_policy,
            allowed_remotes=args.allow_remote,
            no_git_init=args.no_git_init,
            retire_claude_agents=args.retire_claude_agents,
        )
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"=== HARNESS WIRED: {res['target']} ===")
            for act in res["actions"]:
                print(f"  - {act}")
            if res["backups"]:
                print("BACKUPS:")
                for b in res["backups"]:
                    print(f"  - {b}")
        return 0

    res = run_verify(target)
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print(f"=== HARNESS VERIFY: {res['status']} ({res['target']}) ===")
        for k, v in res["checks"].items():
            print(f"  [{v}] {k}")
        if res["warnings"]:
            print("WARNINGS:")
            for w in res["warnings"]:
                print(f"  - {w}")
        if res["issues"]:
            print(f"ISSUES ({len(res['issues'])}):")
            for i in res["issues"]:
                print(f"  - {i}")
    return 0 if res["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
