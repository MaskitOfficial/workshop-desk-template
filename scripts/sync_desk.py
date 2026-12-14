#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Synchronize Personal Agentic Workspace (workshop-desk-template v1.0.0).

Dual-mode, cross-platform (Windows 10/11 + macOS + Linux), stdlib-only synchronizer:

1. Factory Mode (detected when `scripts/provision_desk.py` exists):
   - Protects `workshop-desk-template` from `.env` creation and `origin` detaching.
   - Mirrors `.agents/skills/` -> `.claude/skills/` as byte-identical physical files
     with zero symlinks, and verifies `CLAUDE.md` equals `@AGENTS.md\n`.
   - Installs POSIX LF Git hooks (`pre-commit`, `pre-push`) into `.git/hooks/`.

2. Active Desk Mode (spawned sibling `../<slug>-desk`):
   - (`--init`) Creates `.env` from `.env.example` (`0600` on POSIX) if missing and
     detaches template `origin` remote ONLY if its URL contains `workshop-desk-template`.
   - Links `.claude/skills` -> `.agents/skills` via OS-native directory symlink
     (macOS/Linux/Windows Dev Mode) or NTFS Directory Junction (Windows non-admin),
     safely re-pointing stale junctions without ever recursing into `.agents/skills`.
   - Links `CLAUDE.md` <-> `AGENTS.md` via OS-native symlink or NTFS Hardlink with
     rollback-safe Auto-Heal Reconciliation (`.git/desk-agents-hash` + `HEAD:AGENTS.md`),
     unstaging `CLAUDE.md` and applying `git update-index --skip-worktree CLAUDE.md`.
   - Syncs optional Tri-Agent MCP configs from `.env` + example templates (auto-wrapping
     `npx`/`npm`/`pnpm`/`yarn` with `cmd /c` on Windows and validating JSON & TOML via
     `tomllib`), skipping gracefully when no MCP keys are active.
   - Installs all 4 POSIX LF Git hooks (`pre-commit`, `pre-push`, `post-checkout`,
     `post-merge`) into `.git/hooks/` (`0755` on POSIX).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

IGNORED_MIRROR_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini", "__pycache__"}
VAR_PLACEHOLDER_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
VALID_STRATEGIES = {"auto", "symlink", "windows-fallback"}
FACTORY_HOOKS = ("pre-commit", "pre-push")
ACTIVE_DESK_HOOKS = ("pre-commit", "pre-push", "post-checkout", "post-merge")
WINDOWS_CMD_WRAPPED_BINS = {
    "npx",
    "npm",
    "pnpm",
    "yarn",
    "npx.cmd",
    "npm.cmd",
    "pnpm.cmd",
    "yarn.cmd",
}


def is_factory_mode(desk_root: Path) -> bool:
    return (desk_root / "scripts" / "provision_desk.py").is_file()


def is_ignored_mirror_path(rel_parts: tuple[str, ...]) -> bool:
    for part in rel_parts:
        if part in IGNORED_MIRROR_NAMES or part.endswith(".pyc") or part.endswith(".pyo"):
            return True
    return False


def chmod_posix(path: Path, mode: int) -> None:
    if os.name != "nt":
        os.chmod(path, mode)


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


def run_git(args: list[str], desk_root: Path) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(desk_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except FileNotFoundError:
        return 127, "", "git not found"


def resolve_link_strategy(desk_root: Path, cli_strategy: str | None, persist: bool) -> str:
    strategy_file = desk_root / ".git" / "desk-link-strategy"
    has_git_dir = (desk_root / ".git").is_dir()

    if cli_strategy is not None:
        if persist and has_git_dir:
            if cli_strategy in {"windows-fallback", "symlink"}:
                strategy_file.write_text(f"{cli_strategy}\n", encoding="utf-8", newline="\n")
            elif cli_strategy == "auto" and strategy_file.exists():
                strategy_file.unlink()
        return cli_strategy

    env_strategy = os.environ.get("DESK_LINK_STRATEGY", "").strip()
    if env_strategy in VALID_STRATEGIES:
        return env_strategy

    if strategy_file.is_file():
        persisted = strategy_file.read_text(encoding="utf-8", errors="replace").strip()
        if persisted in VALID_STRATEGIES:
            return persisted

    return "auto"


def parse_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.is_file():
        return out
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
            quote = val[0]
            val = val[1:-1]
            if quote == '"':
                val = val.replace('\\"', '"').replace("\\\\", "\\")
        else:
            val = re.split(r"\s+#", val, maxsplit=1)[0].strip()
        if key:
            out[key] = val
    return out


def is_satisfied_env_value(val: str) -> bool:
    s = val.strip()
    if not s:
        return False
    upper = s.upper()
    if s.startswith("<") and s.endswith(">"):
        return False
    if s.startswith("${") and s.endswith("}"):
        return False
    if upper.startswith(("YOUR_", "CHANGE_ME", "REPLACE_", "EXAMPLE_", "TODO")):
        return False
    return True


def init_env_file(desk_root: Path) -> str:
    env_path = desk_root / ".env"
    example_path = desk_root / ".env.example"
    if env_path.exists():
        chmod_posix(env_path, 0o600)
        return "existing"
    if example_path.is_file():
        content = example_path.read_text(encoding="utf-8").replace("\r\n", "\n")
        env_path.write_text(content, encoding="utf-8", newline="\n")
        chmod_posix(env_path, 0o600)
        return "created_from_example"
    env_path.write_text("", encoding="utf-8", newline="\n")
    chmod_posix(env_path, 0o600)
    return "created_empty"


def detach_template_origin(desk_root: Path) -> str:
    git_dir = desk_root / ".git"
    if not git_dir.exists():
        return "no_git_repo"
    rc, out, _ = run_git(["remote", "get-url", "origin"], desk_root)
    if rc == 127:
        return "git_not_found"
    if rc != 0:
        return "no_origin"

    origin_url = out.strip()
    if "workshop-desk-template" in origin_url.lower():
        rm_rc, _, _ = run_git(["remote", "remove", "origin"], desk_root)
        if rm_rc == 0:
            print(
                "[INFO] 템플릿 원본 원격(origin: workshop-desk-template) 연결을 안전하게 해제했습니다.\n"
                "       노트북과 사무실 PC 간 동기화가 필요하면 GitHub에서 본인 전용 Private 저장소를 만든 뒤\n"
                "       `git remote add origin <내-Private-저장소-URL>`로 연결하세요."
            )
            return "detached_template_origin"
        return "detach_failed"
    return "kept_custom_origin"


def verify_claude_md_factory(desk_root: Path) -> tuple[bool, str]:
    claude_md = desk_root / "CLAUDE.md"
    if claude_md.is_symlink():
        return False, "CLAUDE.md must be a regular file, not a symlink."
    if not claude_md.is_file():
        return False, "CLAUDE.md is missing."
    raw = claude_md.read_bytes()
    if b"\r\n" in raw:
        return False, "CLAUDE.md must use LF line endings."
    if raw != b"@AGENTS.md\n":
        return False, f"CLAUDE.md must contain exactly '@AGENTS.md\\n' (got {raw!r})."
    return True, "OK"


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
        kept_dirs: list[str] = []
        for d in sorted(dirnames):
            dp = current / d
            rel = dp.relative_to(root_dir)
            if dp.is_symlink() or is_junction(dp):
                symlinks.append(rel.as_posix())
                continue
            if is_ignored_mirror_path(rel.parts):
                continue
            kept_dirs.append(d)
        dirnames[:] = kept_dirs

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


def check_skills_parity_factory(desk_root: Path) -> tuple[bool, list[str]]:
    src_root = desk_root / ".agents" / "skills"
    dst_root = desk_root / ".claude" / "skills"
    issues: list[str] = []

    if not src_root.is_dir() or src_root.is_symlink() or is_junction(src_root):
        return False, [".agents/skills/ must exist as a regular directory (not a symlink)."]
    if dst_root.is_symlink() or is_junction(dst_root):
        return False, [".claude/skills/ must be a physical directory mirror in Factory Mode, not a symlink/junction."]
    if not dst_root.is_dir():
        return False, [".claude/skills/ directory is missing (run scripts/sync_desk.py)."]

    src_files, src_symlinks = collect_skill_files(src_root)
    dst_files, dst_symlinks = collect_skill_files(dst_root)

    for s in src_symlinks:
        issues.append(f"Symlink detected in .agents/skills/{s}")
    for s in dst_symlinks:
        issues.append(f"Symlink detected in .claude/skills/{s}")

    missing = sorted(set(src_files) - set(dst_files))
    extra = sorted(set(dst_files) - set(src_files))
    diff = sorted(k for k in (set(src_files) & set(dst_files)) if src_files[k] != dst_files[k])

    for rel in missing:
        issues.append(f"Missing in .claude/skills/: {rel}")
    for rel in extra:
        issues.append(f"Stale file in .claude/skills/: {rel}")
    for rel in diff:
        issues.append(f"Byte mismatch in .claude/skills/: {rel}")

    return len(issues) == 0, issues


def sync_skills_mirror_factory(desk_root: Path) -> tuple[bool, dict[str, int], list[str]]:
    src_root = desk_root / ".agents" / "skills"
    dst_root = desk_root / ".claude" / "skills"
    stats = {"copied": 0, "unchanged": 0, "deleted": 0}
    errors: list[str] = []

    if not src_root.is_dir() or src_root.is_symlink() or is_junction(src_root):
        return False, stats, [".agents/skills/ must exist as a regular directory (not a symlink)."]

    src_files, src_symlinks = collect_skill_files(src_root)
    if src_symlinks:
        return False, stats, [f"Symlink not allowed in .agents/skills/: {s}" for s in src_symlinks]

    if dst_root.is_symlink() or is_junction(dst_root):
        safely_remove_skills_dest(dst_root, src_root)
    elif dst_root.exists() and not dst_root.is_dir():
        dst_root.unlink()
    dst_root.mkdir(parents=True, exist_ok=True)

    for dirpath, dirnames, filenames in os.walk(dst_root, topdown=False, followlinks=False):
        current = Path(dirpath)
        for f in filenames:
            fp = current / f
            rel = fp.relative_to(dst_root)
            rel_posix = rel.as_posix()
            if fp.is_symlink() or is_ignored_mirror_path(rel.parts) or rel_posix not in src_files:
                fp.unlink()
                stats["deleted"] += 1
        for d in dirnames:
            dp = current / d
            rel = dp.relative_to(dst_root)
            if dp.is_symlink() or is_junction(dp):
                safely_remove_skills_dest(dp, src_root)
                stats["deleted"] += 1
            elif is_ignored_mirror_path(rel.parts):
                shutil.rmtree(dp)
                stats["deleted"] += 1
            else:
                src_dir = src_root / rel
                if not src_dir.is_dir():
                    shutil.rmtree(dp)
                    stats["deleted"] += 1

    for rel_posix, raw_bytes in sorted(src_files.items()):
        src_path = src_root / rel_posix
        dst_path = dst_root / rel_posix
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        if dst_path.is_symlink():
            dst_path.unlink()
        if dst_path.is_file() and dst_path.read_bytes() == raw_bytes:
            stats["unchanged"] += 1
        else:
            dst_path.write_bytes(raw_bytes)
            stats["copied"] += 1
        if os.name != "nt":
            os.chmod(dst_path, stat.S_IMODE(src_path.stat().st_mode))

    ok, verify_issues = check_skills_parity_factory(desk_root)
    if not ok:
        errors.extend(verify_issues)
    return ok, stats, errors


def safely_remove_skills_dest(claude_skills: Path, agents_skills: Path) -> None:
    """Safely remove `.claude/skills` without EVER recursing into `.agents/skills`."""
    if claude_skills.is_symlink():
        if os.name == "nt":
            try:
                os.rmdir(claude_skills)
            except OSError:
                claude_skills.unlink()
        else:
            claude_skills.unlink()
        return

    if is_junction(claude_skills):
        os.rmdir(claude_skills)
        return

    if not claude_skills.exists():
        return

    if agents_skills.exists():
        try:
            if os.path.samefile(claude_skills, agents_skills):
                # Safety fuse: never call shutil.rmtree on a path pointing to .agents/skills
                os.rmdir(claude_skills)
                return
        except OSError:
            pass

    if claude_skills.is_dir():
        shutil.rmtree(claude_skills)
    else:
        claude_skills.unlink()


def create_windows_junction(src_dir: Path, dst_dir: Path) -> None:
    src_resolved = str(src_dir.resolve())
    if src_resolved.startswith("\\\\?\\") and not src_resolved.startswith("\\\\?\\UNC\\"):
        src_resolved = src_resolved[4:]
    dst_str = str(dst_dir)
    if dst_str.startswith("\\\\?\\") and not dst_str.startswith("\\\\?\\UNC\\"):
        dst_str = dst_str[4:]
    try:
        import _winapi  # type: ignore[import-not-found]

        _winapi.CreateJunction(src_resolved, dst_str)
        return
    except Exception:
        pass

    proc = subprocess.run(
        ["cmd", "/c", "mklink", "/J", dst_str, src_resolved],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise OSError(f"Failed to create NTFS Junction {dst_str} -> {src_resolved}: {detail}")


def is_valid_active_skills_link(desk_root: Path, strategy: str) -> tuple[bool, str]:
    agents_skills = desk_root / ".agents" / "skills"
    claude_skills = desk_root / ".claude" / "skills"

    if not agents_skills.is_dir() or agents_skills.is_symlink() or is_junction(agents_skills):
        return False, ".agents/skills/ must exist as a regular directory."

    linked = claude_skills.is_symlink() or is_junction(claude_skills)
    if not linked:
        if claude_skills.exists():
            return False, ".claude/skills is a regular file/directory instead of an OS-native link/junction."
        return False, ".claude/skills link is missing."

    if os.name == "nt":
        if strategy == "windows-fallback" and not is_junction(claude_skills):
            return False, ".claude/skills must be an NTFS Junction under windows-fallback."
        if strategy == "symlink" and not claude_skills.is_symlink():
            return False, ".claude/skills must be a symlink under symlink strategy."

    try:
        if not claude_skills.is_dir():
            return False, ".claude/skills link target does not exist (broken link/junction)."
        if not os.path.samefile(claude_skills, agents_skills):
            return False, ".claude/skills link points to a different directory (stale target)."
    except OSError as exc:
        return False, f".claude/skills link verification error: {exc}"

    kind = "junction" if is_junction(claude_skills) else "symlink"
    return True, kind


def sync_active_skills_link(desk_root: Path, strategy: str) -> tuple[bool, str]:
    agents_skills = desk_root / ".agents" / "skills"
    claude_skills = desk_root / ".claude" / "skills"

    if not agents_skills.is_dir() or agents_skills.is_symlink() or is_junction(agents_skills):
        return False, ".agents/skills/ must exist as a regular directory."

    ok, detail = is_valid_active_skills_link(desk_root, strategy)
    if ok:
        return True, f"{detail}(ok)"

    (desk_root / ".claude").mkdir(parents=True, exist_ok=True)
    safely_remove_skills_dest(claude_skills, agents_skills)

    rel_target = os.path.join("..", ".agents", "skills") if os.name == "nt" else "../.agents/skills"
    try:
        if strategy == "symlink":
            os.symlink(rel_target, claude_skills, target_is_directory=True)
            created_kind = "symlink"
        elif strategy == "windows-fallback":
            if os.name == "nt":
                create_windows_junction(agents_skills, claude_skills)
                created_kind = "junction"
            else:
                os.symlink(rel_target, claude_skills, target_is_directory=True)
                created_kind = "symlink(posix-sim)"
        else:  # auto
            try:
                os.symlink(rel_target, claude_skills, target_is_directory=True)
                created_kind = "symlink"
            except OSError:
                if os.name == "nt":
                    create_windows_junction(agents_skills, claude_skills)
                    created_kind = "junction"
                else:
                    raise
    except OSError as exc:
        return False, f"Failed to link .claude/skills -> .agents/skills: {exc}"

    verify_ok, verify_msg = is_valid_active_skills_link(desk_root, strategy)
    if not verify_ok:
        return False, verify_msg
    return True, f"{created_kind}(linked)"


def git_has_head(desk_root: Path) -> bool:
    if not (desk_root / ".git").exists():
        return False
    rc, _, _ = run_git(["rev-parse", "--verify", "HEAD"], desk_root)
    return rc == 0


def git_show_text(desk_root: Path, spec: str) -> str | None:
    if not git_has_head(desk_root):
        return None
    rc, out, _ = run_git(["show", spec], desk_root)
    if rc != 0:
        return None
    return out.replace("\r\n", "\n")


def git_staged_paths(desk_root: Path) -> set[str]:
    if not (desk_root / ".git").exists():
        return set()
    rc, out, _ = run_git(["diff", "--cached", "--name-only"], desk_root)
    if rc != 0:
        return set()
    return {line.strip() for line in out.splitlines() if line.strip()}


def check_active_claude_md(desk_root: Path, strategy: str) -> tuple[bool, str]:
    agents_md = desk_root / "AGENTS.md"
    claude_md = desk_root / "CLAUDE.md"

    if agents_md.is_symlink() or not agents_md.is_file():
        return False, "AGENTS.md must exist as a regular file."
    if not claude_md.exists() and not claude_md.is_symlink():
        return False, "CLAUDE.md link is missing."

    if strategy == "windows-fallback":
        if claude_md.is_symlink():
            return False, "CLAUDE.md must be a hardlink under windows-fallback strategy."
        try:
            if not claude_md.is_file() or not os.path.samefile(agents_md, claude_md):
                return False, "CLAUDE.md is not hardlinked to AGENTS.md (needs auto-heal)."
        except OSError as exc:
            return False, f"CLAUDE.md hardlink check failed: {exc}"
        return True, "hardlink"

    if claude_md.is_symlink():
        try:
            if claude_md.is_file() and os.path.samefile(claude_md, agents_md):
                return True, "symlink"
        except OSError:
            pass
        return False, "CLAUDE.md symlink does not resolve to AGENTS.md."

    if strategy == "symlink":
        return False, "CLAUDE.md must be a symlink under symlink strategy."

    try:
        if claude_md.is_file() and os.path.samefile(agents_md, claude_md) and claude_md.read_bytes() == agents_md.read_bytes():
            return True, "hardlink"
    except OSError:
        pass
    return False, "CLAUDE.md diverged from AGENTS.md (needs scripts/sync_desk.py)."


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_agents_hash(desk_root: Path) -> str | None:
    git_dir = desk_root / ".git"
    if not git_dir.is_dir():
        return None
    hash_file = git_dir / "desk-agents-hash"
    if not hash_file.is_file():
        return None
    val = hash_file.read_text(encoding="utf-8", errors="replace").strip()
    return val or None


def write_agents_hash(desk_root: Path, digest: str) -> None:
    git_dir = desk_root / ".git"
    if git_dir.is_dir():
        (git_dir / "desk-agents-hash").write_text(f"{digest}\n", encoding="utf-8", newline="\n")


def is_effective_windows(simulate_os: str | None) -> bool:
    if simulate_os == "windows":
        return True
    if simulate_os == "darwin":
        return False
    return os.name == "nt"


def sync_active_claude_md(desk_root: Path, strategy: str) -> tuple[bool, str]:
    agents_md = desk_root / "AGENTS.md"
    claude_md = desk_root / "CLAUDE.md"

    if agents_md.is_symlink() or not agents_md.is_file():
        return False, "AGENTS.md must exist as a regular file."

    has_head = git_has_head(desk_root)
    staged_before = git_staged_paths(desk_root) if has_head else set()
    claude_was_staged = "CLAUDE.md" in staged_before
    healed_note = ""

    # 1. Reconcile divergence BEFORE re-linking when CLAUDE.md is an independent regular file
    if claude_md.exists() and not claude_md.is_symlink():
        same_inode = False
        try:
            same_inode = os.path.samefile(agents_md, claude_md)
        except OSError:
            same_inode = False

        if not same_inode:
            agents_text = agents_md.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
            claude_text = claude_md.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
            agents_hash = sha256_text(agents_text)
            claude_hash = sha256_text(claude_text)
            last_hash = read_agents_hash(desk_root)

            conflict_msg = (
                "[CONFLICT] AGENTS.md와 CLAUDE.md가 서로 다르게 수정되어 자동 병합을 중단했습니다.\n"
                "           두 파일의 변경 사항을 AGENTS.md 하나로 합친 뒤 CLAUDE.md를 삭제하고\n"
                "           `uv run --no-cache --script scripts/sync_desk.py`를 실행하세요."
            )

            if claude_text.strip() in {"", "@AGENTS.md"} or claude_text == agents_text:
                pass  # safe to unlink and re-link
            elif last_hash is not None and claude_hash == last_hash and agents_hash != last_hash:
                print("[HEAL] AGENTS.md 최신 상태(또는 롤백 상태)에 맞춰 CLAUDE.md 링크를 재결합했습니다.")
                healed_note = "+healed-from-agents"
            elif last_hash is not None and agents_hash == last_hash and claude_hash != last_hash:
                agents_md.write_text(claude_text, encoding="utf-8", newline="\n")
                if claude_was_staged:
                    run_git(["add", "--", "AGENTS.md"], desk_root)
                print("[HEAL] CLAUDE.md 변경 사항을 AGENTS.md 정본에 반영하고 링크를 재결합했습니다.")
                healed_note = "+healed-from-claude"
            elif last_hash is None:
                head_agents = git_show_text(desk_root, "HEAD:AGENTS.md")
                if head_agents is not None and agents_text == head_agents and claude_text != head_agents:
                    agents_md.write_text(claude_text, encoding="utf-8", newline="\n")
                    if claude_was_staged:
                        run_git(["add", "--", "AGENTS.md"], desk_root)
                    print("[HEAL] CLAUDE.md 변경 사항을 AGENTS.md 정본에 반영하고 링크를 재결합했습니다.")
                    healed_note = "+healed-from-claude"
                elif head_agents is not None and claude_text == head_agents and agents_text != head_agents:
                    print("[HEAL] AGENTS.md 최신 상태(또는 롤백 상태)에 맞춰 CLAUDE.md 링크를 재결합했습니다.")
                    healed_note = "+healed-from-agents"
                else:
                    print(conflict_msg, file=sys.stderr)
                    return False, "conflict"
            else:
                print(conflict_msg, file=sys.stderr)
                return False, "conflict"

    # 2. Create or preserve OS-native link CLAUDE.md -> AGENTS.md
    link_kind = ""
    try:
        if strategy == "windows-fallback":
            already_hardlinked = (
                claude_md.exists()
                and not claude_md.is_symlink()
                and os.path.samefile(agents_md, claude_md)
            )
            if not already_hardlinked:
                if claude_md.is_symlink() or claude_md.exists():
                    claude_md.unlink()
                os.link(agents_md, claude_md)
            link_kind = "hardlink"
        else:
            already_symlinked = False
            if claude_md.is_symlink() and claude_md.is_file():
                try:
                    already_symlinked = os.path.samefile(claude_md, agents_md)
                except OSError:
                    already_symlinked = False

            if already_symlinked:
                link_kind = "symlink"
            else:
                if claude_md.is_symlink() or claude_md.exists():
                    claude_md.unlink()
                try:
                    os.symlink("AGENTS.md", claude_md)
                    link_kind = "symlink"
                except OSError:
                    if strategy == "auto":
                        os.link(agents_md, claude_md)
                        link_kind = "hardlink"
                    else:
                        raise
    except OSError as exc:
        return False, f"Failed to link CLAUDE.md -> AGENTS.md: {exc}"

    # 3. Git Index Protection: unstage CLAUDE.md if staged and enforce --skip-worktree
    if has_head:
        staged_now = git_staged_paths(desk_root)
        head_claude = git_show_text(desk_root, "HEAD:CLAUDE.md")
        if "CLAUDE.md" in staged_now and head_claude is not None and head_claude.strip() == "@AGENTS.md":
            run_git(["update-index", "--no-skip-worktree", "CLAUDE.md"], desk_root)
            run_git(["reset", "-q", "HEAD", "--", "CLAUDE.md"], desk_root)

        tracked_rc, _, _ = run_git(["ls-files", "--error-unmatch", "CLAUDE.md"], desk_root)
        if tracked_rc == 0:
            run_git(["update-index", "--skip-worktree", "CLAUDE.md"], desk_root)

    if (desk_root / ".git").is_dir():
        final_agents_text = agents_md.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        write_agents_hash(desk_root, sha256_text(final_agents_text))

    return True, f"{link_kind}{healed_note}"


def collect_placeholders(obj: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(obj, str):
        found.update(VAR_PLACEHOLDER_RE.findall(obj))
    elif isinstance(obj, list):
        for item in obj:
            found.update(collect_placeholders(item))
    elif isinstance(obj, dict):
        for v in obj.values():
            found.update(collect_placeholders(v))
    return found


def substitute_placeholders(obj: Any, env: dict[str, str]) -> Any:
    if isinstance(obj, str):
        return VAR_PLACEHOLDER_RE.sub(lambda m: env[m.group(1)], obj)
    if isinstance(obj, list):
        return [substitute_placeholders(item, env) for item in obj]
    if isinstance(obj, dict):
        return {k: substitute_placeholders(v, env) for k, v in obj.items()}
    return obj


def to_claude_mcp_entry(entry: dict[str, Any]) -> dict[str, Any]:
    out = dict(entry)
    if "serverUrl" in out:
        url = out.pop("serverUrl")
        converted: dict[str, Any] = {"type": "http", "url": url}
        converted.update(out)
        return converted
    return out


def format_toml_value(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, str):
        return json.dumps(val, ensure_ascii=False)
    if isinstance(val, list):
        return "[" + ", ".join(format_toml_value(x) for x in val) + "]"
    if isinstance(val, dict):
        pairs = [f"{json.dumps(str(k), ensure_ascii=False)} = {format_toml_value(v)}" for k, v in val.items()]
        return "{ " + ", ".join(pairs) + " }"
    return json.dumps(str(val), ensure_ascii=False)


def render_codex_toml(active_servers: dict[str, dict[str, Any]]) -> str:
    lines = [
        "# OpenAI Codex CLI Project MCP Configuration (.codex/config.toml)",
        "# Auto-generated by scripts/sync_desk.py from .env and template configs.",
        "",
    ]
    for idx, (name, cfg) in enumerate(active_servers.items()):
        if idx > 0:
            lines.append("")
        key_name = name if re.match(r"^[A-Za-z0-9_-]+$", name) else json.dumps(name, ensure_ascii=False)
        lines.append(f"[mcp_servers.{key_name}]")
        if "command" in cfg:
            lines.append(f"command = {format_toml_value(cfg['command'])}")
            if "args" in cfg:
                lines.append(f"args = {format_toml_value(cfg['args'])}")
            if "env" in cfg and isinstance(cfg["env"], dict):
                lines.append(f"env = {format_toml_value(cfg['env'])}")
        else:
            url = cfg.get("url") or cfg.get("serverUrl")
            if url:
                lines.append(f"url = {format_toml_value(url)}")
            headers = cfg.get("http_headers") or cfg.get("headers")
            if headers and isinstance(headers, dict):
                lines.append(f"http_headers = {format_toml_value(headers)}")
    return "\n".join(lines) + "\n"


def normalize_mcp_command_for_os(cfg: dict[str, Any], is_windows: bool) -> dict[str, Any]:
    out = dict(cfg)
    if not is_windows:
        return out
    raw_cmd = out.get("command")
    if not isinstance(raw_cmd, str):
        return out
    cmd_stripped = raw_cmd.strip()
    basename = cmd_stripped.replace("\\", "/").rsplit("/", 1)[-1]
    lower_base = basename.lower()
    if lower_base not in WINDOWS_CMD_WRAPPED_BINS:
        return out
    has_sep = ("/" in cmd_stripped) or ("\\" in cmd_stripped)
    if has_sep:
        base_cmd = cmd_stripped[:-4] if cmd_stripped.lower().endswith(".cmd") else cmd_stripped
    else:
        base_cmd = lower_base[:-4] if lower_base.endswith(".cmd") else lower_base
    existing_args = out.get("args")
    if isinstance(existing_args, list):
        new_args = ["/c", base_cmd, *existing_args]
    elif existing_args is None:
        new_args = ["/c", base_cmd]
    else:
        new_args = ["/c", base_cmd, str(existing_args)]
    out["command"] = "cmd"
    out["args"] = new_args
    return out


def sync_optional_mcp(desk_root: Path, env: dict[str, str], is_windows: bool | None = None) -> tuple[bool, str]:
    effective_win = (os.name == "nt") if is_windows is None else is_windows
    json_example = desk_root / ".agents" / "mcp_config.json.example"
    toml_example = desk_root / ".codex" / "config.toml.example"

    candidate_servers: dict[str, dict[str, Any]] = {}

    if json_example.is_file():
        try:
            parsed_json = json.loads(json_example.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            return False, f"Invalid JSON in .agents/mcp_config.json.example: {exc}"
        raw_servers = parsed_json.get("mcpServers", {}) if isinstance(parsed_json, dict) else {}
        if isinstance(raw_servers, dict):
            for name, cfg in raw_servers.items():
                if isinstance(cfg, dict) and cfg.get("disabled") is not True:
                    candidate_servers[name] = cfg

    if toml_example.is_file():
        try:
            parsed_toml = tomllib.loads(toml_example.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            return False, f"Invalid TOML in .codex/config.toml.example: {exc}"
        raw_toml_servers = parsed_toml.get("mcp_servers", {}) if isinstance(parsed_toml, dict) else {}
        if isinstance(raw_toml_servers, dict):
            for name, cfg in raw_toml_servers.items():
                if name not in candidate_servers and isinstance(cfg, dict) and cfg.get("disabled") is not True:
                    candidate_servers[name] = cfg

    active_servers: dict[str, dict[str, Any]] = {}
    for name, cfg in candidate_servers.items():
        placeholders = collect_placeholders(cfg)
        if all(is_satisfied_env_value(env.get(var, "")) for var in placeholders):
            rendered = substitute_placeholders(cfg, env)
            rendered.pop("disabled", None)
            rendered = normalize_mcp_command_for_os(rendered, effective_win)
            active_servers[name] = rendered

    if not active_servers:
        return True, "skipped (no active MCP keys in .env)"

    agy_servers: dict[str, dict[str, Any]] = {}
    for name, cfg in active_servers.items():
        entry = dict(cfg)
        if "url" in entry and "serverUrl" not in entry:
            entry["serverUrl"] = entry.pop("url")
        if "http_headers" in entry and "headers" not in entry:
            entry["headers"] = entry.pop("http_headers")
        agy_servers[name] = entry
    agy_text = json.dumps({"mcpServers": agy_servers}, indent=2, ensure_ascii=False) + "\n"
    json.loads(agy_text)
    agy_path = desk_root / ".agents" / "mcp_config.json"
    agy_path.parent.mkdir(parents=True, exist_ok=True)
    agy_path.write_text(agy_text, encoding="utf-8", newline="\n")
    chmod_posix(agy_path, 0o600)

    claude_servers = {name: to_claude_mcp_entry(cfg) for name, cfg in agy_servers.items()}
    claude_text = json.dumps({"mcpServers": claude_servers}, indent=2, ensure_ascii=False) + "\n"
    json.loads(claude_text)
    claude_path = desk_root / ".mcp.json"
    claude_path.write_text(claude_text, encoding="utf-8", newline="\n")
    chmod_posix(claude_path, 0o600)

    codex_text = render_codex_toml(active_servers)
    try:
        tomllib.loads(codex_text)
    except tomllib.TOMLDecodeError as exc:
        return False, f"Generated .codex/config.toml failed TOML validation: {exc}"
    codex_path = desk_root / ".codex" / "config.toml"
    codex_path.parent.mkdir(parents=True, exist_ok=True)
    codex_path.write_text(codex_text, encoding="utf-8", newline="\n")
    chmod_posix(codex_path, 0o600)

    return True, f"synced ({', '.join(sorted(active_servers))})"


def install_git_hooks(desk_root: Path, hook_names: tuple[str, ...]) -> tuple[bool, str]:
    git_dir = desk_root / ".git"
    if not git_dir.is_dir():
        return True, "skipped (no .git directory)"

    hooks_src = desk_root / "scripts" / "hooks"
    hooks_dst = git_dir / "hooks"
    hooks_dst.mkdir(parents=True, exist_ok=True)

    installed: list[str] = []
    for hook_name in hook_names:
        src = hooks_src / hook_name
        if not src.is_file():
            return False, f"Missing hook source: scripts/hooks/{hook_name}"
        content = src.read_text(encoding="utf-8").replace("\r\n", "\n")
        dst = hooks_dst / hook_name
        dst.write_text(content, encoding="utf-8", newline="\n")
        chmod_posix(dst, 0o755)
        installed.append(hook_name)

    return True, f"installed ({', '.join(installed)})"


def run_factory_mode(desk_root: Path, args: argparse.Namespace) -> int:
    if args.heal_links or args.quiet_hooks:
        return 0

    if args.check_only:
        claude_ok, claude_msg = verify_claude_md_factory(desk_root)
        mirror_ok, mirror_issues = check_skills_parity_factory(desk_root)
        if claude_ok and mirror_ok:
            print("[PASS] sync_desk --check-only (factory) | CLAUDE.md=OK | .agents/skills <-> .claude/skills=IN_SYNC")
            return 0
        print("[FAIL] sync_desk --check-only (factory) detected drift:", file=sys.stderr)
        if not claude_ok:
            print(f"  - CLAUDE.md: {claude_msg}", file=sys.stderr)
        for issue in mirror_issues:
            print(f"  - {issue}", file=sys.stderr)
        return 1

    env_status = "skipped_factory"
    origin_status = "skipped_factory"
    if args.init:
        print(
            "[INFO] 현재 폴더는 workshop-desk-template(불변 템플릿 팩토리)입니다.\n"
            "       원본 템플릿을 보호하기 위해 .env 생성과 origin 해제를 건너뜁니다.\n"
            "       개인 작업장을 생성하려면 에이전트에서 setup-desk 오리엔테이션을 시작하거나\n"
            "       `uv run --no-cache --script scripts/provision_desk.py`를 실행하세요."
        )

    claude_ok, claude_msg = verify_claude_md_factory(desk_root)
    if not claude_ok:
        print(f"[FAIL] CLAUDE.md check failed: {claude_msg}", file=sys.stderr)
        return 1

    mirror_ok, mirror_stats, mirror_errors = sync_skills_mirror_factory(desk_root)
    if not mirror_ok:
        print("[FAIL] Skills mirror failed:", file=sys.stderr)
        for err in mirror_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    hooks_ok, hooks_status = install_git_hooks(desk_root, FACTORY_HOOKS)
    if not hooks_ok:
        print(f"[FAIL] Git hooks installation failed: {hooks_status}", file=sys.stderr)
        return 1

    print(
        f"[PASS] sync_desk (factory) complete | env={env_status} | origin={origin_status} | "
        f"skills(copied={mirror_stats['copied']}, unchanged={mirror_stats['unchanged']}, deleted={mirror_stats['deleted']}) | "
        f"hooks={hooks_status}"
    )
    return 0


def run_active_desk_mode(desk_root: Path, args: argparse.Namespace) -> int:
    strategy = resolve_link_strategy(desk_root, args.link_strategy, persist=(not args.check_only))

    if args.check_only:
        claude_ok, claude_msg = check_active_claude_md(desk_root, strategy)
        skills_ok, skills_msg = is_valid_active_skills_link(desk_root, strategy)
        if claude_ok and skills_ok:
            print(
                f"[PASS] sync_desk --check-only (active-desk, strategy={strategy}) | "
                f"CLAUDE.md={claude_msg} | .claude/skills={skills_msg}"
            )
            return 0
        print(f"[FAIL] sync_desk --check-only (active-desk, strategy={strategy}) detected drift:", file=sys.stderr)
        if not claude_ok:
            print(f"  - CLAUDE.md: {claude_msg}", file=sys.stderr)
        if not skills_ok:
            print(f"  - .claude/skills: {skills_msg}", file=sys.stderr)
        return 1

    if args.heal_links:
        skills_ok, skills_status = sync_active_skills_link(desk_root, strategy)
        if not skills_ok:
            print(f"[FAIL] Skills link heal failed: {skills_status}", file=sys.stderr)
            return 1
        claude_ok, claude_status = sync_active_claude_md(desk_root, strategy)
        if not claude_ok:
            if claude_status != "conflict":
                print(f"[FAIL] CLAUDE.md link heal failed: {claude_status}", file=sys.stderr)
            return 1
        return 0

    env_status = "untouched"
    origin_status = "untouched"
    if args.init:
        env_status = init_env_file(desk_root)
        origin_status = detach_template_origin(desk_root)

    skills_ok, skills_status = sync_active_skills_link(desk_root, strategy)
    if not skills_ok:
        print(f"[FAIL] Skills link sync failed: {skills_status}", file=sys.stderr)
        return 1

    claude_ok, claude_status = sync_active_claude_md(desk_root, strategy)
    if not claude_ok:
        if claude_status != "conflict":
            print(f"[FAIL] CLAUDE.md link sync failed: {claude_status}", file=sys.stderr)
        return 1

    env = parse_env_file(desk_root / ".env")
    mcp_ok, mcp_status = sync_optional_mcp(desk_root, env, is_windows=is_effective_windows(args.simulate_os))
    if not mcp_ok:
        print(f"[FAIL] MCP sync failed: {mcp_status}", file=sys.stderr)
        return 1

    hooks_ok, hooks_status = install_git_hooks(desk_root, ACTIVE_DESK_HOOKS)
    if not hooks_ok:
        print(f"[FAIL] Git hooks installation failed: {hooks_status}", file=sys.stderr)
        return 1

    if not args.quiet_hooks:
        print(
            f"[PASS] sync_desk (active-desk, strategy={strategy}) complete | env={env_status} | "
            f"origin={origin_status} | skills={skills_status} | claude_md={claude_status} | "
            f"mcp={mcp_status} | hooks={hooks_status}"
        )
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--init",
        action="store_true",
        help="Initialize .env from .env.example if missing and detach template origin remote (Active Desk Mode).",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Verify skills mirror/links and CLAUDE.md without modifying files.",
    )
    parser.add_argument(
        "--heal-links",
        action="store_true",
        help="Reconcile and auto-heal OS-native links and Git --skip-worktree (pre-commit fast path).",
    )
    parser.add_argument(
        "--quiet-hooks",
        action="store_true",
        help="Refresh OS-native links, hooks, and --skip-worktree quietly (post-checkout/post-merge).",
    )
    parser.add_argument(
        "--link-strategy",
        choices=["auto", "symlink", "windows-fallback"],
        default=None,
        help="Linking strategy in Active Desk Mode (defaults to env DESK_LINK_STRATEGY, .git/desk-link-strategy, or auto).",
    )
    parser.add_argument(
        "--simulate-os",
        choices=["windows", "darwin"],
        default=None,
        help="Override detected OS for MCP command normalization (defaults to real OS).",
    )
    parser.add_argument(
        "--desk-root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Workspace root directory (defaults to parent of scripts/).",
    )
    args = parser.parse_args()

    desk_root = args.desk_root.expanduser().resolve()
    if is_factory_mode(desk_root):
        return run_factory_mode(desk_root, args)
    return run_active_desk_mode(desk_root, args)


if __name__ == "__main__":
    sys.exit(main())
