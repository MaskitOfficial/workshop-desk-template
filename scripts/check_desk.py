#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Cross-Platform Environment, Dual-Mode Tri-Agent Linking, Security & OKF Verifier (v1.1.0).

Full Mode Checks:
1. 4-Core Runtimes (`git`, `uv`, `node`, `pnpm`) with OS-aware install hints.
2. Cloud-Sync Path Warning (`OneDrive`, `iCloud`, `Mobile Documents`, `Dropbox`, `Google Drive`, `My Drive`).
3. Dual-Mode Tri-Agent Linking:
   - Factory Mode (`scripts/provision_desk.py` present): zero symlinks, `CLAUDE.md == "@AGENTS.md\\n"`,
     physical `.agents/skills/` <-> `.claude/skills/` mirror, no `GEMINI.md`, no `.agents/departments/`.
   - Active Desk Mode (spawned `../<slug>-desk`): `.claude/skills` valid symlink or NTFS Junction -> `.agents/skills`,
     `CLAUDE.md` valid symlink or hardlink -> `AGENTS.md`, `.gitignore` ignores `.claude/skills` while tracking
     `.claude/settings.json`, `HEAD:CLAUDE.md == "@AGENTS.md\\n"`, zero `120000` in Git index, no `GEMINI.md` / `.agents/departments/`.
4. `.claude/settings.json` Credential Dual Lock (20-rule baseline enforced; `.env.*` wildcards and deprecated colon-syntax Bash rules rejected).
5. Git Hooks (`pre-commit`, `pre-push`, `post-checkout`, `post-merge` templates LF-only; Factory installs 2, Active Desk installs 4).
6. Security & Privacy Guard Scan (forbidden files, `.env` secret literals, API token patterns, Korean RRN).
7. OKF v0.3 Validation (`validate.py kb --strict` via `uv run --script`).

Preflight Mode (`--preflight`):
Read-only Act 1 check for `workshop-desk-template` (4-core runtimes, parent dir cloud-sync warning,
Factory integrity & settings lock) without modifying disk or requiring `.env`.

Pre-Commit Mode (`--pre-commit`):
Inspects staged files and index modes (`120000` symlinks, forbidden files, `GEMINI.md`, `.agents/departments/`,
secrets, Korean RRN, Factory skill mirror parity OR Active Desk `.claude/skills` & `CLAUDE.md` guard, OKF validation, 2-tier `kb/log.md` entry length guard & Rewrite Loss-Check evidence guard on `kb/`).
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

SKIP_WALK_DIRS = {".git", ".venv", "node_modules"}
IGNORED_MIRROR_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini", "__pycache__"}
ALL_HOOK_NAMES = ("pre-commit", "pre-push", "post-checkout", "post-merge")
FACTORY_INSTALLED_HOOKS = ("pre-commit", "pre-push")
ACTIVE_DESK_INSTALLED_HOOKS = ("pre-commit", "pre-push", "post-checkout", "post-merge")

CLOUD_SYNC_MARKERS = [
    "onedrive",
    "icloud",
    "mobile documents",
    "dropbox",
    "google drive",
    "my drive",
]

FORBIDDEN_FILE_RE = re.compile(
    r"(^|/)\.env($|\.(?!example$))"
    r"|(^|/)\.dev\.vars$"
    r"|(^|/)\.agents/mcp_config\.json$"
    r"|(^|/)\.mcp\.json$"
    r"|(^|/)\.codex/config\.toml$"
    r"|(^|/)\.claude/settings\.local\.json$"
    r"|\.(pem|key|p12|pfx)$",
    re.IGNORECASE,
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
    "Read(**/*.p12)",
    "Read(**/*.pfx)",
    "Read(./.mcp.json)",
    "Read(./.agents/mcp_config.json)",
    "Read(./.codex/config.toml)",
    "Bash(cat *.env*)",
)

FORBIDDEN_CLAUDE_WILDCARDS = (
    "Read(./.env.*)",
    "Edit(./.env.*)",
    "Write(./.env.*)",
    "Read(**/.env.*)",
    "Edit(**/.env.*)",
    "Write(**/.env.*)",
)

DEPRECATED_CLAUDE_RULE_RE = re.compile(r"^Bash\([^():]+:\*\.env\*\)$")

BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp",
    ".pdf", ".xlsx", ".xls", ".docx", ".pptx", ".hwp", ".hwpx",
    ".zip", ".tar", ".gz", ".7z", ".rar", ".woff", ".woff2",
    ".mp4", ".mov", ".webm", ".mp3", ".wav", ".exe", ".dll", ".so", ".dylib",
}

TOKEN_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Anthropic API Key", re.compile(r"sk-ant-[A-Za-z0-9_-]{6,}")),
    ("OpenAI Project Key", re.compile(r"sk-proj-[A-Za-z0-9_-]{6,}")),
    ("GitHub Classic PAT", re.compile(r"\bghp_[A-Za-z0-9]{10,}")),
    ("GitHub Fine-Grained PAT", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{10,}")),
    ("Slack Bot Token", re.compile(r"\bxoxb-[A-Za-z0-9-]{6,}")),
    ("Slack User Token", re.compile(r"\bxoxp-[A-Za-z0-9-]{6,}")),
    ("Google API Key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("AWS Access Key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Private Key PEM Header", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
]

KOREAN_RRN_RE = re.compile(r"\b\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])-[1-4]\d{6}\b")

LOG_ENTRY_RE = re.compile(r"^\s*[-*]\s+(.*)$")
MD_LINK_URL_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
BARE_URL_RE = re.compile(r"https?://\S+")
LOG_WARN_VISIBLE_CHARS = 120
LOG_BLOCK_VISIBLE_CHARS = 200

RUNTIME_HINTS = {
    "windows": {
        "git": "winget install --id Git.Git -e --source winget",
        "uv": 'powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"',
        "node": "winget install --id OpenJS.NodeJS.LTS -e --source winget",
        "pnpm": 'winget install --id pnpm.pnpm -e --source winget (또는 npm install -g pnpm / powershell -ExecutionPolicy ByPass -c "irm https://get.pnpm.io/install.ps1 | iex")',
    },
    "darwin": {
        "git": "brew install git (또는 xcode-select --install)",
        "uv": "brew install uv (또는 curl -LsSf https://astral.sh/uv/install.sh | sh)",
        "node": "brew install node",
        "pnpm": "brew install pnpm (또는 curl -fsSL https://get.pnpm.io/install.sh | sh - / npm install -g pnpm)",
    },
    "posix": {
        "git": "패키지 관리자(apt/dnf/brew)로 git 설치",
        "uv": "curl -LsSf https://astral.sh/uv/install.sh | sh",
        "node": "Node.js LTS 설치 (https://nodejs.org/)",
        "pnpm": "curl -fsSL https://get.pnpm.io/install.sh | sh - (또는 npm install -g pnpm)",
    },
}


def is_factory_mode(desk_root: Path) -> bool:
    return (desk_root / "scripts" / "provision_desk.py").is_file()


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


def detect_effective_os(simulate_os: str | None) -> str:
    if simulate_os:
        return simulate_os
    if os.name == "nt":
        return "windows"
    if sys.platform == "darwin":
        return "darwin"
    return "posix"


def is_ignored_mirror_path(rel_parts: tuple[str, ...]) -> bool:
    for part in rel_parts:
        if part in IGNORED_MIRROR_NAMES or part.endswith(".pyc") or part.endswith(".pyo"):
            return True
    return False


def run_cmd(
    cmd: list[str],
    cwd: Path | None = None,
    timeout: int = 15,
    env: dict[str, str] | None = None,
) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except FileNotFoundError:
        return 127, "", f"Command not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, "", f"Timed out after {timeout}s"


def run_cmd_bytes(cmd: list[str], cwd: Path | None = None, timeout: int = 15) -> tuple[int, bytes, str]:
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout, proc.stderr.decode("utf-8", errors="replace")
    except FileNotFoundError:
        return 127, b"", f"Command not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, b"", f"Timed out after {timeout}s"


def resolve_binary(bin_name: str) -> str | None:
    found = shutil.which(bin_name)
    if found:
        return found
    candidates: list[Path] = []
    if os.name == "nt":
        user_profile = os.environ.get("USERPROFILE", "")
        appdata = os.environ.get("APPDATA", "")
        localappdata = os.environ.get("LOCALAPPDATA", "")
        for base in (
            Path(user_profile) / ".local" / "bin",
            Path(user_profile) / ".cargo" / "bin",
            Path(appdata) / "npm",
            Path(localappdata) / "pnpm",
            Path(r"C:\Program Files\Git\cmd"),
            Path(r"C:\Program Files\nodejs"),
        ):
            for ext in (".exe", ".cmd", ".bat", ""):
                candidates.append(base / f"{bin_name}{ext}")
    else:
        for base in (
            Path("/opt/homebrew/bin"),
            Path("/usr/local/bin"),
            Path.home() / ".local" / "bin",
            Path.home() / ".cargo" / "bin",
        ):
            candidates.append(base / bin_name)

    for cand in candidates:
        if cand.is_file():
            if os.name == "nt" or os.access(cand, os.X_OK):
                return str(cand)
    return None


def check_runtimes(effective_os: str) -> dict[str, Any]:
    hints = RUNTIME_HINTS.get(effective_os, RUNTIME_HINTS["posix"])
    binaries: dict[str, Any] = {}
    missing: list[str] = []

    for name in ("git", "uv", "node", "pnpm"):
        resolved = resolve_binary(name)
        if not resolved:
            binaries[name] = {"installed": False, "version": None, "install_hint": hints[name]}
            missing.append(f"{name}: {hints[name]}")
            continue
        rc, out, err = run_cmd([resolved, "--version"], timeout=10)
        first_line = (out.strip() or err.strip()).splitlines()[0] if (out.strip() or err.strip()) else ""
        if rc != 0:
            binaries[name] = {
                "installed": False,
                "path": resolved,
                "error": first_line or f"exit {rc}",
                "install_hint": hints[name],
            }
            missing.append(f"{name} 실행 오류 ({hints[name]})")
        else:
            binaries[name] = {"installed": True, "path": resolved, "version": first_line}

    return {
        "status": "FAIL" if missing else "PASS",
        "effective_os": effective_os,
        "binaries": binaries,
        "missing": missing,
    }


def check_cloud_sync_path(target_path: str, effective_os: str) -> dict[str, Any]:
    lowered = target_path.replace("\\", "/").lower()
    matched = [m for m in CLOUD_SYNC_MARKERS if m in lowered]
    recommended = r"C:\workspace\<my-desk>" if effective_os == "windows" else "~/workspace/<my-desk>"

    if matched:
        return {
            "status": "WARN",
            "path": target_path,
            "matched_markers": matched,
            "recommended_path": recommended,
            "warning": (
                f"클라우드 동기화 폴더({', '.join(matched)}) 내부 경로가 감지되었습니다: {target_path}. "
                f"Git 잠금 충돌 및 로컬 파일 자동 업로드 방지를 위해 로컬 전용 경로({recommended})로 이동하는 것을 권장합니다."
            ),
        }
    return {
        "status": "PASS",
        "path": target_path,
        "matched_markers": [],
        "recommended_path": recommended,
    }


def collect_skill_files(root_dir: Path) -> tuple[dict[str, bytes], list[str]]:
    files: dict[str, bytes] = {}
    symlinks: list[str] = []
    if root_dir.is_symlink() or is_junction(root_dir):
        symlinks.append(root_dir.name)
        return files, symlinks
    if not root_dir.is_dir():
        return files, symlinks

    for dirpath, dirnames, filenames in os.walk(root_dir, followlinks=False):
        current = Path(dirpath)
        kept: list[str] = []
        for d in sorted(dirnames):
            dp = current / d
            rel = dp.relative_to(root_dir)
            if dp.is_symlink() or is_junction(dp):
                symlinks.append(rel.as_posix())
                continue
            if is_ignored_mirror_path(rel.parts):
                continue
            kept.append(d)
        dirnames[:] = kept

        for f in sorted(filenames):
            fp = current / f
            rel = fp.relative_to(root_dir)
            if fp.is_symlink():
                symlinks.append(rel.as_posix())
                continue
            if is_ignored_mirror_path(rel.parts):
                continue
            files[rel.as_posix()] = fp.read_bytes()
    return files, symlinks


def check_skills_parity_factory(desk_root: Path) -> list[str]:
    issues: list[str] = []
    src_root = desk_root / ".agents" / "skills"
    dst_root = desk_root / ".claude" / "skills"

    if not src_root.is_dir() or src_root.is_symlink() or is_junction(src_root):
        issues.append(".agents/skills/ must exist as a regular directory (not a symlink).")
        return issues
    if dst_root.is_symlink() or is_junction(dst_root):
        issues.append(".claude/skills/ must be a physical mirror directory in Factory Mode, not a symlink/junction.")
        return issues
    if not dst_root.is_dir():
        issues.append(".claude/skills/ directory is missing (`uv run --script scripts/sync_desk.py` 실행 필요).")
        return issues

    src_files, src_links = collect_skill_files(src_root)
    dst_files, dst_links = collect_skill_files(dst_root)
    for s in src_links:
        issues.append(f"Symlink detected in .agents/skills/{s}")
    for s in dst_links:
        issues.append(f"Symlink detected in .claude/skills/{s}")

    for rel in sorted(set(src_files) - set(dst_files)):
        issues.append(f"Skill mirror missing file: .claude/skills/{rel}")
    for rel in sorted(set(dst_files) - set(src_files)):
        issues.append(f"Skill mirror stale file: .claude/skills/{rel}")
    for rel in sorted(set(src_files) & set(dst_files)):
        if src_files[rel] != dst_files[rel]:
            issues.append(f"Skill mirror byte mismatch: .claude/skills/{rel}")
    return issues


def is_git_ignored(desk_root: Path, rel_posix: str) -> bool:
    if not (desk_root / ".git").exists():
        return False
    rc, _, _ = run_cmd(["git", "check-ignore", "-q", "--", rel_posix], cwd=desk_root)
    return rc == 0


def read_persisted_link_strategy(desk_root: Path) -> str:
    strategy_file = desk_root / ".git" / "desk-link-strategy"
    if strategy_file.is_file():
        val = strategy_file.read_text(encoding="utf-8", errors="replace").strip()
        if val in {"auto", "symlink", "windows-fallback"}:
            return val
    return "auto"


def check_tri_agent_linking(desk_root: Path) -> dict[str, Any]:
    factory = is_factory_mode(desk_root)
    mode_label = "factory" if factory else "active-desk"
    issues: list[str] = []
    symlinks: list[str] = []

    has_git = (desk_root / ".git").exists()
    if has_git:
        rc, out, _ = run_cmd(["git", "ls-files", "-s"], cwd=desk_root)
        if rc == 0:
            for line in out.splitlines():
                parts = line.split(None, 3)
                if len(parts) >= 4 and parts[0] == "120000":
                    symlinks.append(f"git-index:{parts[3]}")
                    issues.append(f"Git index symlink prohibited (mode 120000): {parts[3]}")

    agents_md = desk_root / "AGENTS.md"
    if agents_md.is_symlink() or not agents_md.is_file():
        issues.append("AGENTS.md must exist as a regular file.")

    gemini_md = desk_root / "GEMINI.md"
    if gemini_md.exists() or gemini_md.is_symlink():
        issues.append("GEMINI.md is prohibited (Antigravity loads AGENTS.md natively).")

    departments_dir = desk_root / ".agents" / "departments"
    if departments_dir.exists() or departments_dir.is_symlink():
        issues.append(".agents/departments/ is non-standard and prohibited.")

    if factory:
        for dirpath, dirnames, filenames in os.walk(desk_root, followlinks=False):
            current = Path(dirpath)
            kept: list[str] = []
            for d in sorted(dirnames):
                dp = current / d
                if d in SKIP_WALK_DIRS:
                    continue
                if dp.is_symlink() or is_junction(dp):
                    rel = dp.relative_to(desk_root).as_posix()
                    symlinks.append(rel)
                    issues.append(f"Symlink/junction prohibited in Factory Mode: {rel}")
                    continue
                kept.append(d)
            dirnames[:] = kept

            for f in sorted(filenames):
                fp = current / f
                if fp.is_symlink():
                    rel = fp.relative_to(desk_root).as_posix()
                    symlinks.append(rel)
                    issues.append(f"Symlink prohibited in Factory Mode: {rel}")

        claude_md = desk_root / "CLAUDE.md"
        if claude_md.is_symlink() or not claude_md.is_file():
            issues.append("CLAUDE.md must exist as a regular file containing '@AGENTS.md\\n'.")
        else:
            raw_claude = claude_md.read_bytes()
            if raw_claude != b"@AGENTS.md\n":
                issues.append("CLAUDE.md must contain exactly '@AGENTS.md\\n' (LF).")

        issues.extend(check_skills_parity_factory(desk_root))
        return {
            "status": "FAIL" if issues else "PASS",
            "mode": mode_label,
            "symlinks_found": symlinks,
            "issues": issues,
        }

    # Active Desk Mode checks
    persisted_strategy = read_persisted_link_strategy(desk_root)
    agents_skills = desk_root / ".agents" / "skills"
    claude_skills = desk_root / ".claude" / "skills"

    if not agents_skills.is_dir() or agents_skills.is_symlink() or is_junction(agents_skills):
        issues.append(".agents/skills/ must exist as a regular directory.")
    else:
        _, agent_skill_links = collect_skill_files(agents_skills)
        for s in agent_skill_links:
            issues.append(f"Symlink prohibited inside .agents/skills/: {s}")

    skills_linked = claude_skills.is_symlink() or is_junction(claude_skills)
    if not skills_linked:
        if claude_skills.exists():
            issues.append(".claude/skills must be an OS-native symlink or NTFS Junction, not duplicated regular files.")
        else:
            issues.append(".claude/skills link is missing (`uv run --script scripts/sync_desk.py` 실행 필요).")
    else:
        if os.name == "nt" and persisted_strategy == "windows-fallback" and not is_junction(claude_skills):
            issues.append(".claude/skills must be an NTFS Junction under windows-fallback strategy.")
        try:
            if not claude_skills.is_dir():
                issues.append(".claude/skills link target does not exist (broken link/junction).")
            elif not os.path.samefile(claude_skills, agents_skills):
                issues.append(".claude/skills does not point to the same directory as .agents/skills.")
        except OSError as exc:
            issues.append(f".claude/skills link verification failed: {exc}")

    # Verify CLAUDE.md is a symlink OR hardlink to AGENTS.md
    claude_md = desk_root / "CLAUDE.md"
    if claude_md.is_symlink():
        if persisted_strategy == "windows-fallback":
            issues.append("CLAUDE.md must be a hardlink (not a symlink) under windows-fallback strategy.")
        try:
            if not claude_md.is_file() or not os.path.samefile(claude_md, agents_md):
                issues.append("CLAUDE.md symlink does not resolve to AGENTS.md.")
        except OSError as exc:
            issues.append(f"CLAUDE.md symlink is broken: {exc}")
    elif not claude_md.exists():
        issues.append("CLAUDE.md is missing (`uv run --script scripts/sync_desk.py` 실행 필요).")
    else:
        try:
            if not claude_md.is_file() or not os.path.samefile(agents_md, claude_md):
                issues.append("CLAUDE.md is not linked (symlink or hardlink) to AGENTS.md.")
            elif claude_md.read_bytes() != agents_md.read_bytes():
                issues.append("CLAUDE.md bytes differ from AGENTS.md.")
        except OSError as exc:
            issues.append(f"CLAUDE.md link verification failed: {exc}")

    # Verify .gitignore ignores .claude/skills while keeping .claude/settings.json tracked
    gitignore_path = desk_root / ".gitignore"
    if not gitignore_path.is_file():
        issues.append(".gitignore is missing.")
    else:
        gi_lines = {line.strip() for line in gitignore_path.read_text(encoding="utf-8", errors="replace").splitlines()}
        if ".claude/skills" not in gi_lines:
            issues.append(".gitignore must contain '.claude/skills' in Active Desk Mode.")

    if has_git:
        if not is_git_ignored(desk_root, ".claude/skills"):
            issues.append("Git does not ignore .claude/skills (update .gitignore).")
        if is_git_ignored(desk_root, ".claude/settings.json"):
            issues.append(".claude/settings.json must NOT be ignored by .gitignore.")

        rc_tracked, out_tracked, _ = run_cmd(["git", "ls-files"], cwd=desk_root)
        if rc_tracked == 0:
            for rel in out_tracked.splitlines():
                rel_clean = rel.strip()
                if rel_clean == ".claude/skills" or rel_clean.startswith(".claude/skills/"):
                    issues.append(f".claude/skills path must not be tracked in Git: {rel_clean}")

        rc_head, _, _ = run_cmd(["git", "rev-parse", "--verify", "HEAD"], cwd=desk_root)
        if rc_head == 0:
            rc_show, raw_head_claude, _ = run_cmd_bytes(["git", "show", "HEAD:CLAUDE.md"], cwd=desk_root)
            if rc_show != 0:
                issues.append("HEAD:CLAUDE.md is missing from Git HEAD (needed for 2nd-PC clone safety).")
            elif raw_head_claude != b"@AGENTS.md\n":
                issues.append("git show HEAD:CLAUDE.md must equal '@AGENTS.md\\n' for cross-OS 2nd-PC clone safety.")

    # Ensure kb/ and scripts/ contain zero symlinks
    for sub in ("kb", "scripts"):
        sub_dir = desk_root / sub
        if sub_dir.is_dir():
            for dirpath, dirnames, filenames in os.walk(sub_dir, followlinks=False):
                current = Path(dirpath)
                kept_sub: list[str] = []
                for d in sorted(dirnames):
                    dp = current / d
                    if dp.is_symlink() or is_junction(dp):
                        issues.append(f"Unexpected symlink/junction in {sub}/: {dp.relative_to(desk_root).as_posix()}")
                        continue
                    kept_sub.append(d)
                dirnames[:] = kept_sub
                for f in sorted(filenames):
                    fp = current / f
                    if fp.is_symlink():
                        issues.append(f"Unexpected symlink in {sub}/: {fp.relative_to(desk_root).as_posix()}")

    return {
        "status": "FAIL" if issues else "PASS",
        "mode": mode_label,
        "link_strategy": persisted_strategy,
        "symlinks_found": symlinks,
        "issues": issues,
    }


def validate_claude_settings_data(raw_text: str) -> list[str]:
    issues: list[str] = []
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        return [f".claude/settings.json invalid JSON: {exc}"]

    if not isinstance(parsed, dict):
        return [".claude/settings.json root must be a JSON object."]

    perms = parsed.get("permissions")
    if not isinstance(perms, dict) or not isinstance(perms.get("deny"), list):
        return [".claude/settings.json must contain permissions.deny array."]

    deny = [str(item) for item in perms["deny"]]
    deny_set = set(deny)
    for req in REQUIRED_CLAUDE_DENY_RULES:
        if req not in deny_set:
            issues.append(f".claude/settings.json permissions.deny missing '{req}'.")
    for bad in FORBIDDEN_CLAUDE_WILDCARDS:
        if bad in deny_set:
            issues.append(f".claude/settings.json must NOT contain wildcard '{bad}' (blocks .env.example).")
    for item in deny:
        if item not in FORBIDDEN_CLAUDE_WILDCARDS and ".env.*" in item:
            issues.append(f".claude/settings.json must NOT contain '.env.*' wildcard '{item}' (blocks .env.example).")
        if DEPRECATED_CLAUDE_RULE_RE.match(item):
            issues.append(
                f".claude/settings.json contains deprecated colon-syntax Bash rule '{item}' "
                "(use space syntax 'Bash(cat *.env*)')."
            )
    return issues


def check_claude_settings(desk_root: Path) -> dict[str, Any]:
    settings_path = desk_root / ".claude" / "settings.json"
    if settings_path.is_symlink() or not settings_path.is_file():
        return {
            "status": "FAIL",
            "issues": [".claude/settings.json is missing or not a regular file."],
        }
    issues = validate_claude_settings_data(settings_path.read_text(encoding="utf-8"))
    return {
        "status": "FAIL" if issues else "PASS",
        "issues": issues,
    }


def check_hook_templates(desk_root: Path) -> dict[str, Any]:
    issues: list[str] = []
    templates: dict[str, str] = {}
    for hook_name in ALL_HOOK_NAMES:
        src = desk_root / "scripts" / "hooks" / hook_name
        if not src.is_file() or src.is_symlink():
            issues.append(f"Missing hook template: scripts/hooks/{hook_name}")
            templates[hook_name] = "missing"
            continue
        raw = src.read_bytes()
        if b"\r\n" in raw:
            issues.append(f"CRLF detected in scripts/hooks/{hook_name}; hooks must use LF line endings.")
            templates[hook_name] = "crlf"
            continue
        templates[hook_name] = "ok"
    return {
        "status": "FAIL" if issues else "PASS",
        "templates": templates,
        "issues": issues,
    }


def check_git_hooks(desk_root: Path, effective_os: str) -> dict[str, Any]:
    tmpl_r = check_hook_templates(desk_root)
    issues = list(tmpl_r["issues"])

    git_dir = desk_root / ".git"
    factory = is_factory_mode(desk_root)
    if not git_dir.is_dir():
        if factory:
            return {
                "status": "FAIL" if issues else "PASS",
                "hooks": {"mode": "zip-extract (no .git)"},
                "issues": issues,
            }
        issues.append(".git directory not found (run `git init -b main` and `scripts/sync_desk.py --init`).")
        return {"status": "FAIL", "hooks": {}, "issues": issues}

    required_installed = FACTORY_INSTALLED_HOOKS if factory else ACTIVE_DESK_INSTALLED_HOOKS
    check_exec = os.name != "nt" and effective_os != "windows"
    hook_states: dict[str, Any] = {}

    for hook_name in required_installed:
        src = desk_root / "scripts" / "hooks" / hook_name
        dst = git_dir / "hooks" / hook_name
        if not src.is_file():
            hook_states[hook_name] = "missing_source"
            continue
        if not dst.is_file():
            issues.append(f"Missing installed hook: .git/hooks/{hook_name} (run scripts/sync_desk.py)")
            hook_states[hook_name] = "not_installed"
            continue

        src_bytes = src.read_bytes()
        dst_bytes = dst.read_bytes()
        if b"\r\n" in dst_bytes:
            issues.append(f"CRLF detected in installed hook .git/hooks/{hook_name}; hooks must use LF line endings.")
        if src_bytes != dst_bytes:
            issues.append(f".git/hooks/{hook_name} differs from scripts/hooks/{hook_name} (run scripts/sync_desk.py).")
        if check_exec and not os.access(dst, os.X_OK):
            issues.append(f".git/hooks/{hook_name} is not executable (chmod +x required on POSIX).")
        hook_states[hook_name] = "ok"

    return {
        "status": "FAIL" if issues else "PASS",
        "hooks": hook_states,
        "issues": issues,
    }


def parse_env_secrets(path: Path) -> list[tuple[str, str]]:
    secrets: list[tuple[str, str]] = []
    if not path.is_file():
        return secrets
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, raw_val = line.split("=", 1)
        key = key.strip()
        val = raw_val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in {'"', "'"}:
            val = val[1:-1]
        else:
            val = re.split(r"\s+#", val, maxsplit=1)[0].strip()
        if is_secret_literal_candidate(val):
            secrets.append((key, val))
    return secrets


def is_secret_literal_candidate(val: str) -> bool:
    s = val.strip()
    if len(s) < 8:
        return False
    upper = s.upper()
    if s.startswith("<") and s.endswith(">"):
        return False
    if s.startswith("${") and s.endswith("}"):
        return False
    if upper.startswith(("YOUR_", "CHANGE_ME", "REPLACE_", "EXAMPLE_", "TODO", "HTTP://LOCALHOST", "HTTP://127.0.0.1")):
        return False
    return True


def is_probably_binary(raw: bytes, rel_posix: str) -> bool:
    if Path(rel_posix).suffix.lower() in BINARY_EXTENSIONS:
        return True
    sample = raw[:8192]
    if b"\x00" in sample:
        return True
    try:
        sample.decode("utf-8")
        return False
    except UnicodeDecodeError:
        return True


def scan_text_for_secrets(
    rel_posix: str,
    text: str,
    env_secrets: list[tuple[str, str]],
) -> list[str]:
    findings: list[str] = []
    for key, secret_val in env_secrets:
        if secret_val in text:
            findings.append(f"{rel_posix}: contains literal secret value from .env ({key}).")

    if rel_posix == "scripts/check_desk.py":
        return findings

    for label, pattern in TOKEN_PATTERNS:
        if pattern.search(text):
            findings.append(f"{rel_posix}: matched high-confidence secret pattern ({label}).")

    if KOREAN_RRN_RE.search(text):
        findings.append(f"{rel_posix}: matched Korean Resident Registration Number (RRN) pattern.")

    return findings


def check_security_full(desk_root: Path) -> dict[str, Any]:
    issues: list[str] = []
    has_git = (desk_root / ".git").exists()

    if has_git:
        for label, cmd in (
            ("tracked", ["git", "ls-files"]),
            ("staged", ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"]),
        ):
            rc, out, _ = run_cmd(cmd, cwd=desk_root)
            if rc == 0:
                for rel in out.splitlines():
                    rel_clean = rel.strip()
                    if rel_clean and FORBIDDEN_FILE_RE.search(rel_clean):
                        issues.append(f"Forbidden secret/local file is {label} in Git: {rel_clean}")

        for probe in (
            ".env",
            ".env.local",
            ".env.production",
            ".dev.vars",
            "test.pem",
            "test.key",
            "test.p12",
            "test.pfx",
            ".agents/mcp_config.json",
            ".mcp.json",
            ".codex/config.toml",
            ".claude/settings.local.json",
        ):
            if not is_git_ignored(desk_root, probe):
                issues.append(f".gitignore does not ignore forbidden path: {probe}")
        rc_ex, _, _ = run_cmd(["git", "check-ignore", "-q", "--no-index", "--", ".env.example"], cwd=desk_root)
        if rc_ex == 0:
            issues.append(".gitignore must NOT ignore .env.example (requires '!.env.example').")

    env_secrets = parse_env_secrets(desk_root / ".env")
    example_secrets = parse_env_secrets(desk_root / ".env.example")
    for key, _ in example_secrets:
        issues.append(f".env.example contains a non-placeholder secret value (>= 8 chars) for {key}.")

    scanned_count = 0
    for dirpath, dirnames, filenames in os.walk(desk_root, followlinks=False):
        current = Path(dirpath)
        kept_dirs: list[str] = []
        for d in sorted(dirnames):
            if d in SKIP_WALK_DIRS:
                continue
            dp = current / d
            if dp.is_symlink() or is_junction(dp):
                continue
            kept_dirs.append(d)
        dirnames[:] = kept_dirs

        for f in sorted(filenames):
            fp = current / f
            if fp.is_symlink():
                continue
            rel_posix = fp.relative_to(desk_root).as_posix()

            if FORBIDDEN_FILE_RE.search(rel_posix):
                if not has_git or not is_git_ignored(desk_root, rel_posix):
                    issues.append(f"Unprotected forbidden file on disk (not ignored by .gitignore): {rel_posix}")
                continue

            if rel_posix.startswith("imports/") and rel_posix != "imports/.gitkeep":
                continue

            raw = fp.read_bytes()
            if is_probably_binary(raw, rel_posix):
                continue

            scanned_count += 1
            text = raw.decode("utf-8", errors="replace")
            issues.extend(scan_text_for_secrets(rel_posix, text, env_secrets))

    return {
        "status": "FAIL" if issues else "PASS",
        "scanned_text_files": scanned_count,
        "issues": issues,
    }


def check_okf_bundle(desk_root: Path) -> dict[str, Any]:
    kb_dir = desk_root / "kb"
    validator = desk_root / ".agents" / "skills" / "okf-generate" / "scripts" / "validate.py"
    if not kb_dir.is_dir():
        return {"status": "FAIL", "errors": 1, "warnings": 0, "info": 0, "detail": "kb/ directory is missing."}
    if not validator.is_file():
        return {"status": "FAIL", "errors": 1, "warnings": 0, "info": 0, "detail": "validate.py is missing."}

    uv_bin = resolve_binary("uv") or "uv"
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    rc, out, err = run_cmd(
        [uv_bin, "run", "--script", str(validator), str(kb_dir), "--strict", "--json"],
        cwd=desk_root,
        timeout=120,
        env=env,
    )
    try:
        parsed = json.loads(out)
    except json.JSONDecodeError:
        return {
            "status": "FAIL",
            "errors": 1,
            "warnings": 0,
            "info": 0,
            "detail": (err or out or f"validate.py exited with {rc}").strip(),
        }

    errors = int(parsed.get("errors", 0))
    warnings = int(parsed.get("warnings", 0))
    info = int(parsed.get("info", 0))
    findings = parsed.get("findings", [])
    return {
        "status": "PASS" if (rc == 0 and errors == 0 and warnings == 0) else "FAIL",
        "errors": errors,
        "warnings": warnings,
        "info": info,
        "findings": findings,
        "detail": f"OKF v0.3 validation: {errors} error(s), {warnings} warning(s), {info} info",
    }


def check_okf_loss_staged(desk_root: Path) -> dict[str, Any]:
    kb_dir = desk_root / "kb"
    auditor = desk_root / ".agents" / "skills" / "okf-garden" / "scripts" / "audit_okf.py"
    if not kb_dir.is_dir():
        return {
            "status": "FAIL",
            "evidence_violations": [],
            "detail": "kb/ directory is missing.",
        }
    if not auditor.is_file():
        return {
            "status": "FAIL",
            "evidence_violations": [],
            "detail": "audit_okf.py is missing (fail-closed).",
        }

    uv_bin = resolve_binary("uv") or "uv"
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    rc, out, err = run_cmd(
        [
            uv_bin,
            "run",
            "--script",
            str(auditor),
            "kb",
            "--loss-check",
            "--staged",
            "--fail-on-evidence-only",
            "--json",
        ],
        cwd=desk_root,
        timeout=120,
        env=env,
    )
    try:
        parsed = json.loads(out)
    except json.JSONDecodeError:
        return {
            "status": "FAIL",
            "evidence_violations": [],
            "detail": (err or out or f"audit_okf.py --loss-check exited with {rc}").strip(),
        }

    violations = parsed.get("evidence_violations", [])
    if not isinstance(violations, list):
        violations = []
    passed = rc == 0 and len(violations) == 0
    return {
        "status": "PASS" if passed else "FAIL",
        "evidence_violations": violations,
        "detail": (
            f"OKF Rewrite Loss-Check (staged): {len(violations)} evidence violation(s)"
            if rc in {0, 1}
            else (err or out or f"audit_okf.py --loss-check exited with {rc}").strip()
        ),
    }


def check_okf_log_staged(desk_root: Path) -> dict[str, Any]:
    rc, out_bytes, err = run_cmd_bytes(
        ["git", "-c", "core.quotepath=false", "diff", "--cached", "-U0", "--", "kb/log.md"],
        cwd=desk_root,
    )
    if rc != 0:
        return {
            "status": "FAIL",
            "warnings": [],
            "blocks": [f"[OKF LOG GUARD BLOCKED] git diff --cached failed for kb/log.md: {err.strip()}"],
            "detail": f"git diff --cached failed (exit {rc})",
        }

    diff_text = out_bytes.decode("utf-8", errors="replace")
    warnings: list[str] = []
    blocks: list[str] = []

    for raw in diff_text.splitlines():
        if not raw.startswith("+") or raw.startswith("+++"):
            continue
        m = LOG_ENTRY_RE.match(raw[1:])
        if not m:
            continue
        s = MD_LINK_URL_RE.sub(r"\1", m.group(1))
        s = BARE_URL_RE.sub("", s)
        visible_text = " ".join(s.split())
        vis = len(visible_text)
        if vis > LOG_BLOCK_VISIBLE_CHARS:
            preview = visible_text[:80]
            blocks.append(
                f"[OKF LOG GUARD BLOCKED] Added kb/log.md entry is {vis} visible chars "
                f"(>200, target <=120): {preview}..."
            )
        elif vis > LOG_WARN_VISIBLE_CHARS:
            preview = visible_text[:80]
            warnings.append(
                f"[OKF LOG GUARD WARN] Added kb/log.md entry is {vis} visible chars "
                f"(target <=120, block >200): {preview}..."
            )

    status = "FAIL" if blocks else ("WARN" if warnings else "PASS")
    return {
        "status": status,
        "warnings": warnings,
        "blocks": blocks,
        "detail": (
            f"OKF log guard (staged): {len(blocks)} blocked (>200), "
            f"{len(warnings)} warning(s) (121-200)"
        ),
    }


def check_factory_assets(desk_root: Path) -> dict[str, Any]:
    if not is_factory_mode(desk_root):
        return {"status": "PASS", "mode": "active-desk", "issues": []}
    required = [
        "scripts/provision_desk.py",
        "CHANGELOG.md",
        ".okf-garden.yaml",
        ".agents/skills/setup-desk/SKILL.md",
        ".agents/skills/setup-desk/seeds/AGENTS-template.md",
        ".agents/skills/setup-desk/seeds/README-desk-template.md",
        ".agents/skills/update-desk/SKILL.md",
        ".agents/skills/okf-consume/SKILL.md",
        ".agents/skills/okf-generate/SKILL.md",
        ".agents/skills/okf-garden/SKILL.md",
        ".agents/skills/build-harness/SKILL.md",
        "archive/runs/.gitkeep",
        "archive/logs/.gitkeep",
    ]
    issues = [f"Missing Factory asset: {rel}" for rel in required if not (desk_root / rel).is_file()]
    return {
        "status": "FAIL" if issues else "PASS",
        "mode": "factory",
        "issues": issues,
    }


def run_preflight_checks(desk_root: Path, effective_os: str, simulate_path: str | None) -> dict[str, Any]:
    parent_target = simulate_path if simulate_path is not None else str(desk_root.parent)
    runtimes_r = check_runtimes(effective_os)
    cloud_r = check_cloud_sync_path(parent_target, effective_os)
    factory_r = check_factory_assets(desk_root)
    tri_r = check_tri_agent_linking(desk_root)
    settings_r = check_claude_settings(desk_root)
    hooks_tmpl_r = check_hook_templates(desk_root)

    failing = [
        name
        for name, section in (
            ("runtimes", runtimes_r),
            ("factory_assets", factory_r),
            ("tri_agent_linking", tri_r),
            ("claude_settings", settings_r),
            ("hook_templates", hooks_tmpl_r),
        )
        if section["status"] == "FAIL"
    ]

    return {
        "mode": "preflight",
        "desk_root": str(desk_root),
        "spawn_parent_dir": parent_target,
        "workspace_mode": "factory" if is_factory_mode(desk_root) else "active-desk",
        "effective_os": effective_os,
        "overall_pass": len(failing) == 0,
        "failing_sections": failing,
        "runtimes": runtimes_r,
        "cloud_sync_path": cloud_r,
        "factory_assets": factory_r,
        "tri_agent_linking": tri_r,
        "claude_settings": settings_r,
        "hook_templates": hooks_tmpl_r,
    }


def run_pre_commit_checks(desk_root: Path) -> dict[str, Any]:
    factory = is_factory_mode(desk_root)
    issues: list[str] = []
    warnings: list[str] = []

    rc_raw, out_raw, err_raw = run_cmd(["git", "diff", "--cached", "--raw"], cwd=desk_root)
    if rc_raw != 0:
        return {
            "status": "FAIL",
            "overall_pass": False,
            "warnings": [],
            "issues": [f"git diff --cached --raw failed: {err_raw.strip()}"],
        }

    for line in out_raw.splitlines():
        if not line.startswith(":"):
            continue
        meta, _, path_part = line.partition("\t")
        parts = meta[1:].split()
        if len(parts) >= 2 and parts[1] == "120000":
            issues.append(f"Staged symlink prohibited (mode 120000): {path_part}")

    rc_all, out_all_bytes, err_all = run_cmd_bytes(
        ["git", "diff", "--cached", "--no-renames", "-z", "--name-only"],
        cwd=desk_root,
    )
    if rc_all != 0:
        return {
            "status": "FAIL",
            "overall_pass": False,
            "warnings": [],
            "issues": [f"git diff --cached --no-renames -z --name-only failed: {err_all.strip()}"],
        }
    all_staged = [
        tok.decode("utf-8", errors="replace")
        for tok in out_all_bytes.split(b"\x00")
        if tok
    ]

    rc_acmr, out_acmr_bytes, err_acmr = run_cmd_bytes(
        ["git", "diff", "--cached", "--no-renames", "-z", "--name-only", "--diff-filter=ACMR"],
        cwd=desk_root,
    )
    if rc_acmr != 0:
        return {
            "status": "FAIL",
            "overall_pass": False,
            "warnings": [],
            "issues": [
                f"git diff --cached --no-renames -z --name-only --diff-filter=ACMR failed: {err_acmr.strip()}"
            ],
        }
    acmr_staged = [
        tok.decode("utf-8", errors="replace")
        for tok in out_acmr_bytes.split(b"\x00")
        if tok
    ]
    acmr_set = set(acmr_staged)

    if "CLAUDE.md" in all_staged and "CLAUDE.md" not in acmr_set:
        issues.append("Deleting CLAUDE.md from Git index is prohibited (must remain '@AGENTS.md\\n').")

    if not factory:
        for rel in all_staged:
            if rel == ".claude/skills" or rel.startswith(".claude/skills/"):
                issues.append(f"Staging .claude/skills is prohibited in Active Desk Mode: {rel}")

    env_secrets = parse_env_secrets(desk_root / ".env")

    for rel in acmr_staged:
        if FORBIDDEN_FILE_RE.search(rel):
            issues.append(f"Forbidden secret/local file staged: {rel}")
            continue
        if rel == "GEMINI.md":
            issues.append("GEMINI.md is prohibited (Antigravity loads AGENTS.md natively).")
            continue
        if rel == ".agents/departments" or rel.startswith(".agents/departments/"):
            issues.append(f".agents/departments/ is non-standard and prohibited: {rel}")
            continue

        rc_blob, raw_blob, _ = run_cmd_bytes(["git", "show", f":{rel}"], cwd=desk_root)
        if rc_blob != 0:
            continue

        if rel == "CLAUDE.md":
            if raw_blob != b"@AGENTS.md\n":
                issues.append("Staged CLAUDE.md must contain exactly '@AGENTS.md\\n' (LF).")
        elif rel == ".claude/settings.json":
            issues.extend(validate_claude_settings_data(raw_blob.decode("utf-8", errors="replace")))
        elif rel == ".env.example":
            for raw_line in raw_blob.decode("utf-8", errors="replace").splitlines():
                s = raw_line.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                v = v.strip().strip('"').strip("'")
                if is_secret_literal_candidate(v):
                    issues.append(f"Staged .env.example contains non-placeholder value (>= 8 chars) for {k.strip()}.")

        if not is_probably_binary(raw_blob, rel):
            text = raw_blob.decode("utf-8", errors="replace")
            issues.extend(scan_text_for_secrets(rel, text, env_secrets))

    if factory and any(p.startswith(".agents/skills/") or p.startswith(".claude/skills/") for p in all_staged):
        parity_issues = check_skills_parity_factory(desk_root)
        for p_issue in parity_issues:
            issues.append(f"{p_issue} (run `uv run --script scripts/sync_desk.py` and stage both directories)")

    if any(p.startswith("kb/") for p in all_staged):
        okf_r = check_okf_bundle(desk_root)
        if okf_r["status"] != "PASS":
            issues.append(f"OKF validation failed ({okf_r['detail']})")
            for finding in okf_r.get("findings", []):
                level_raw = str(finding.get("level", "")).strip()
                if level_raw.lower() == "info":
                    continue
                code = str(finding.get("code", "")).strip()
                tag = f"{level_raw.upper()} {code}".strip()
                issues.append(f"  - [{tag}] {finding.get('path')}: {finding.get('message')}")

        loss_r = check_okf_loss_staged(desk_root)
        if loss_r["status"] != "PASS":
            issues.append(f"OKF Rewrite Loss-Check blocked commit ({loss_r['detail']})")
            for viol in loss_r.get("evidence_violations", []):
                issues.append(
                    f"  - [EVIDENCE BLOCKED] {viol.get('path')} "
                    f"({viol.get('status')}, -{viol.get('deleted_body_lines')}L / "
                    f"-{viol.get('deleted_body_bytes')}B, "
                    f"shingle={viol.get('union_shingle_conservation')}, "
                    f"lost_anchors={viol.get('unaccounted_anchor_count')}): {viol.get('reason')}"
                )

        if "kb/log.md" in all_staged:
            log_r = check_okf_log_staged(desk_root)
            warnings.extend(log_r.get("warnings", []))
            issues.extend(log_r.get("blocks", []))

    return {
        "mode": "pre-commit",
        "workspace_mode": "factory" if factory else "active-desk",
        "staged_files_checked": len(acmr_staged),
        "overall_pass": len(issues) == 0,
        "status": "PASS" if not issues else "FAIL",
        "warnings": warnings,
        "issues": issues,
    }


def print_preflight_report(report: dict[str, Any]) -> None:
    print(f"=== Personal Agentic Workspace Pre-Flight Check ({report['workspace_mode']}) ===")
    rt = report["runtimes"]
    rt_summary = ", ".join(f"{k}:{'OK' if v['installed'] else 'MISSING'}" for k, v in rt["binaries"].items())
    print(f"[1] 4-Core Runtimes ({rt['effective_os']}) : {rt['status']} ({rt_summary})")
    for item in rt["missing"]:
        print(f"    - [FAIL] {item}")

    cs = report["cloud_sync_path"]
    print(f"[2] Spawn Parent Path Check    : {cs['status']} ({cs['path']})")
    if cs.get("warning"):
        print(f"    - [WARN] {cs['warning']}")

    fa = report["factory_assets"]
    print(f"[3] Factory Spawner Assets     : {fa['status']}")
    for issue in fa["issues"]:
        print(f"    - [FAIL] {issue}")

    tri = report["tri_agent_linking"]
    print(f"[4] Tri-Agent Linking ({tri['mode']}) : {tri['status']}")
    for issue in tri["issues"]:
        print(f"    - [FAIL] {issue}")

    st = report["claude_settings"]
    print(f"[5] .claude/settings.json Lock : {st['status']}")
    for issue in st["issues"]:
        print(f"    - [FAIL] {issue}")

    hk = report["hook_templates"]
    print(f"[6] Hook Templates (4 POSIX LF): {hk['status']}")
    for issue in hk["issues"]:
        print(f"    - [FAIL] {issue}")

    print("----------------------------------------------------------")
    print(f"PREFLIGHT RESULT               : {'PASS (Exit Code 0)' if report['overall_pass'] else 'FAIL (Exit Code 1)'}")


def print_full_report(report: dict[str, Any]) -> None:
    print(f"=== Personal Agentic Workspace Health & Security Check ({report['workspace_mode']}) ===")
    rt = report["runtimes"]
    rt_summary = ", ".join(f"{k}:{'OK' if v['installed'] else 'MISSING'}" for k, v in rt["binaries"].items())
    print(f"[1] 4-Core Runtimes ({rt['effective_os']}) : {rt['status']} ({rt_summary})")
    for item in rt["missing"]:
        print(f"    - [FAIL] {item}")

    cs = report["cloud_sync_path"]
    print(f"[2] Cloud-Sync Path Check      : {cs['status']} ({cs['path']})")
    if cs.get("warning"):
        print(f"    - [WARN] {cs['warning']}")

    tri = report["tri_agent_parity"]
    print(f"[3] Tri-Agent Linking ({tri['mode']}) : {tri['status']}")
    for issue in tri["issues"]:
        print(f"    - [FAIL] {issue}")

    st = report["claude_settings"]
    print(f"[4] .claude/settings.json Lock : {st['status']}")
    for issue in st["issues"]:
        print(f"    - [FAIL] {issue}")

    hk = report["git_hooks"]
    print(f"[5] Git Hooks (LF + Parity)    : {hk['status']}")
    for issue in hk["issues"]:
        print(f"    - [FAIL] {issue}")

    sec = report["security_scan"]
    print(f"[6] Security & Privacy Guard   : {sec['status']} (scanned {sec['scanned_text_files']} text files)")
    for issue in sec["issues"]:
        print(f"    - [FAIL] {issue}")

    okf = report["okf_bundle"]
    print(f"[7] OKF v0.3 Bundle (kb/)      : {okf['status']} ({okf['detail']})")
    for finding in okf.get("findings", []):
        level_raw = str(finding.get("level", "")).strip()
        if level_raw.lower() == "info":
            continue
        code = str(finding.get("code", "")).strip()
        tag = f"{level_raw.upper()} {code}".strip()
        print(f"    - [{tag}] {finding.get('path')}: {finding.get('message')}")

    print("----------------------------------------------------------")
    print(f"OVERALL RESULT                 : {'PASS (Exit Code 0)' if report['overall_pass'] else 'FAIL (Exit Code 1)'}")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", dest="as_json", help="Output JSON report only.")
    parser.add_argument("--pre-commit", action="store_true", help="Run fast staged-only pre-commit verification.")
    parser.add_argument(
        "--preflight",
        action="store_true",
        help="Run read-only Act 1 preflight check (runtimes, parent dir cloud-sync, Factory integrity).",
    )
    parser.add_argument(
        "--simulate-os",
        choices=["windows", "darwin"],
        default=None,
        help="Override detected OS for install guidance and POSIX checks.",
    )
    parser.add_argument(
        "--simulate-path",
        default=None,
        help="Override path string for Cloud-Sync Path Warning checks.",
    )
    parser.add_argument(
        "--desk-root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Workspace root directory (defaults to parent of scripts/).",
    )
    args = parser.parse_args()

    desk_root = args.desk_root.expanduser().resolve()
    effective_os = detect_effective_os(args.simulate_os)

    if args.pre_commit:
        result = run_pre_commit_checks(desk_root)
        if args.as_json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            if result["overall_pass"]:
                print(
                    f"[PASS] pre-commit guard passed ({result['workspace_mode']}, "
                    f"{result['staged_files_checked']} staged file(s) checked)."
                )
            else:
                print("[FAIL] pre-commit guard blocked this commit:", file=sys.stderr)
                for issue in result["issues"]:
                    print(f"  - {issue}", file=sys.stderr)
            for warn in result.get("warnings", []):
                print(warn, file=sys.stderr)
        return 0 if result["overall_pass"] else 1

    if args.preflight:
        report = run_preflight_checks(desk_root, effective_os, args.simulate_path)
        if args.as_json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print_preflight_report(report)
        return 0 if report["overall_pass"] else 1

    target_cloud_path = args.simulate_path if args.simulate_path is not None else str(desk_root)
    runtimes_r = check_runtimes(effective_os)
    cloud_r = check_cloud_sync_path(target_cloud_path, effective_os)
    tri_r = check_tri_agent_linking(desk_root)
    settings_r = check_claude_settings(desk_root)
    hooks_r = check_git_hooks(desk_root, effective_os)
    sec_r = check_security_full(desk_root)
    okf_r = check_okf_bundle(desk_root)

    failing = [
        name
        for name, section in (
            ("runtimes", runtimes_r),
            ("cloud_sync_path", cloud_r),
            ("tri_agent_parity", tri_r),
            ("claude_settings", settings_r),
            ("git_hooks", hooks_r),
            ("security_scan", sec_r),
            ("okf_bundle", okf_r),
        )
        if section["status"] == "FAIL"
    ]

    report = {
        "desk_root": str(desk_root),
        "workspace_mode": "factory" if is_factory_mode(desk_root) else "active-desk",
        "effective_os": effective_os,
        "overall_pass": len(failing) == 0,
        "failing_sections": failing,
        "runtimes": runtimes_r,
        "cloud_sync_path": cloud_r,
        "tri_agent_parity": tri_r,
        "claude_settings": settings_r,
        "git_hooks": hooks_r,
        "security_scan": sec_r,
        "okf_bundle": okf_r,
    }

    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_full_report(report)

    return 0 if report["overall_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
