#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Immutable Factory Spawner for Personal Agentic Workspace (workshop-desk-template v1.2.0).

Spawns a brand-new sibling workspace (`../<slug>-desk`) from the immutable
`workshop-desk-template` factory without modifying a single byte inside the
template directory, using atomic sibling staging & rollback on failure:

1. Copies clean runtime files, Layer 2 `archive/` skeleton, and OKF v0.3 triad +
   `build-harness` skills into a temporary sibling staging directory (excluding
   `.git/`, `.env`, `setup-desk/`, `update-desk/`, `.claude/skills/`,
   `scripts/provision_desk.py`, `CHANGELOG.md`, and template `AGENTS.md` /
   `README.md`).
2. Appends `.claude/skills` and `.claude/skills/` to `.gitignore` while keeping
   `.claude/settings.json` tracked.
3. Stamps personalized `AGENTS.md` and `README.md` from `setup-desk/seeds/`
   and asserts 0 remaining `<PLACEHOLDER>` tokens.
4. Writes `CLAUDE.md` (`@AGENTS.md\\n`) for cross-OS Git HEAD resilience,
   seeds `kb/` in strict `OKF v0.3` format (`0 error(s), 0 warning(s)`), and
   records `.agents/template-origin.json` metadata.
5. Initializes a fresh Git repo on `main`, validates `kb/` with
   `validate.py kb --strict --json` inside staging BEFORE promoting via
   `os.replace(staging_dir, target)` (deleting staging on any error for zero
   residue), then runs `scripts/sync_desk.py --init --link-strategy <strategy>`
   and `scripts/check_desk.py` in the final target path.
6. Prints a clear Korean Session Switch Handoff Box.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import uuid
from pathlib import Path

TEMPLATE_ID = "workshop-desk-template"
TEMPLATE_VERSION = "1.2.0"

DESK_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*-desk$")
TRACK_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
PLACEHOLDER_RE = re.compile(r"<[A-Z][A-Z0-9_]+>")
IGNORED_COPY_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini", "__pycache__"}

CLOUD_SYNC_MARKERS = (
    "onedrive",
    "icloud",
    "mobile documents",
    "dropbox",
    "google drive",
    "my drive",
)

COPY_FILE_ALLOWLIST = (
    ".gitattributes",
    ".gitignore",
    ".env.example",
    ".okf-garden.yaml",
    ".claude/settings.json",
    ".agents/mcp_config.json.example",
    ".codex/config.toml.example",
    "playground/.gitkeep",
    "imports/.gitkeep",
    "exports/.gitkeep",
    "archive/runs/.gitkeep",
    "archive/logs/.gitkeep",
    "kb/index.md",
    "kb/decisions/index.md",
    "kb/references/index.md",
    "scripts/sync_desk.py",
    "scripts/check_desk.py",
    "scripts/hooks/pre-commit",
    "scripts/hooks/pre-push",
    "scripts/hooks/post-checkout",
    "scripts/hooks/post-merge",
)

COPY_DIR_ALLOWLIST = (
    ".agents/skills/okf-consume",
    ".agents/skills/okf-generate",
    ".agents/skills/okf-garden",
    ".agents/skills/build-harness",
)

EXECUTABLE_REL_PATHS = {
    "scripts/sync_desk.py",
    "scripts/check_desk.py",
    "scripts/hooks/pre-commit",
    "scripts/hooks/pre-push",
    "scripts/hooks/post-checkout",
    "scripts/hooks/post-merge",
    ".agents/skills/okf-consume/scripts/scan.py",
    ".agents/skills/okf-generate/scripts/validate.py",
    ".agents/skills/okf-garden/scripts/audit_okf.py",
    ".agents/skills/okf-garden/scripts/move_okf.py",
    ".agents/skills/build-harness/scripts/verify_harness.py",
}


def chmod_posix(path: Path, mode: int) -> None:
    if os.name != "nt":
        os.chmod(path, mode)


def normalize_single_line(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def escape_markdown_table_cell(text: str) -> str:
    return normalize_single_line(text).replace("|", "\\|")


def yaml_quote(text: str) -> str:
    return json.dumps(normalize_single_line(text), ensure_ascii=False)


def normalize_desk_slug(raw_slug: str) -> str:
    cleaned = raw_slug.strip().lower()
    if not cleaned:
        raise ValueError("--slug 값이 비어 있습니다.")
    if cleaned in {"workshop-desk-template", "workshop-desk-template-desk"}:
        raise ValueError("'workshop-desk-template' 이름은 새 작업장 슬러그로 사용할 수 없습니다.")
    normalized = cleaned if cleaned.endswith("-desk") else f"{cleaned}-desk"
    if normalized in {"workshop-desk-template", "workshop-desk-template-desk"}:
        raise ValueError("'workshop-desk-template' 이름은 새 작업장 슬러그로 사용할 수 없습니다.")
    if not DESK_SLUG_RE.match(normalized):
        raise ValueError(
            f"잘못된 --slug 형식입니다: {raw_slug!r} (영문 소문자, 숫자, 하이픈만 허용하며 '-desk'로 끝나야 합니다. 예: minsu-desk)"
        )
    return normalized


def normalize_track_slug(raw_track_slug: str) -> str:
    cleaned = raw_track_slug.strip().lower()
    if not TRACK_SLUG_RE.match(cleaned):
        raise ValueError(
            f"잘못된 --track-slug 형식입니다: {raw_track_slug!r} (영문 소문자, 숫자, 하이픈만 허용. 예: monthly-settlement)"
        )
    return cleaned


def normalize_iso_date(raw_date: str | None) -> str:
    if raw_date is None:
        return datetime.date.today().isoformat()
    cleaned = raw_date.strip()
    try:
        parsed = datetime.date.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(f"잘못된 --date 형식입니다: {raw_date!r} (YYYY-MM-DD 형식 필요)") from exc
    return parsed.isoformat()


UV_INSTALL_GUIDE = (
    "  - Windows (PowerShell): powershell -ExecutionPolicy ByPass -c \"irm https://astral.sh/uv/install.ps1 | iex\"\n"
    "  - macOS (Terminal)    : brew install uv  (또는 curl -LsSf https://astral.sh/uv/install.sh | sh)"
)

UV_PROXY_HINT = (
    "\n[안내] OKF v0.3 검증기(validate.py)는 최초 1회 `PyYAML` 캐싱을 위해 인터넷 연결이 필요합니다.\n"
    "       사내 TLS 프록시·보안망 환경이라면 `UV_NATIVE_TLS=1` 또는 `SSL_CERT_FILE=<사내-CA-인증서-경로>`를\n"
    "       설정한 뒤 다시 시도하세요."
)

NETWORK_ERROR_MARKERS = (
    "download",
    "fetch",
    "proxy",
    "tls",
    "ssl",
    "certificate",
    "connect",
    "resolve",
    "timeout",
    "pyyaml",
    "tunnel",
)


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


def rmtree_force(path: Path) -> None:
    if not path.exists() and not path.is_symlink() and not is_junction(path):
        return
    if path.is_symlink():
        if os.name == "nt":
            try:
                os.rmdir(path)
            except OSError:
                path.unlink()
        else:
            path.unlink()
        return
    if is_junction(path):
        os.rmdir(path)
        return
    if not path.is_dir():
        try:
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        except OSError:
            pass
        path.unlink()
        return

    claude_skills = path / ".claude" / "skills"
    if claude_skills.is_symlink() or is_junction(claude_skills):
        rmtree_force(claude_skills)

    def _handle_readonly(func, p, exc_info):
        try:
            os.chmod(p, stat.S_IWRITE | stat.S_IREAD)
        except OSError:
            pass
        func(p)

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_handle_readonly)
    else:
        shutil.rmtree(path, onerror=_handle_readonly)


def resolve_uv_binary() -> str | None:
    found = shutil.which("uv") or (shutil.which("uv.exe") if os.name == "nt" else None)
    if found:
        return found
    candidates: list[Path] = []
    if os.name == "nt":
        user_profile = os.environ.get("USERPROFILE", "")
        localappdata = os.environ.get("LOCALAPPDATA", "")
        for base in (
            Path(user_profile) / ".local" / "bin",
            Path(user_profile) / ".cargo" / "bin",
            Path(localappdata) / "uv",
        ):
            for ext in (".exe", ".cmd", ""):
                candidates.append(base / f"uv{ext}")
    else:
        for base in (
            Path("/opt/homebrew/bin"),
            Path("/usr/local/bin"),
            Path.home() / ".local" / "bin",
            Path.home() / ".cargo" / "bin",
        ):
            candidates.append(base / "uv")

    for cand in candidates:
        if cand.is_file() and (os.name == "nt" or os.access(cand, os.X_OK)):
            return str(cand)
    return None


def run_cmd(
    cmd: list[str],
    cwd: Path,
    env: dict[str, str] | None = None,
) -> tuple[int, str, str]:
    effective_env = dict(os.environ if env is None else env)
    effective_env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=effective_env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except FileNotFoundError:
        return 127, "", f"Command not found: {cmd[0]}"


def copy_clean_file(src: Path, dst: Path, rel_posix: str) -> None:
    if src.is_symlink() or not src.is_file():
        raise FileNotFoundError(f"템플릿 필수 파일이 누락되었거나 심볼릭 링크입니다: {rel_posix}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    raw = src.read_bytes()
    try:
        text = raw.decode("utf-8").replace("\r\n", "\n")
        dst.write_text(text, encoding="utf-8", newline="\n")
    except UnicodeDecodeError:
        dst.write_bytes(raw)

    if os.name != "nt":
        if rel_posix in EXECUTABLE_REL_PATHS:
            os.chmod(dst, 0o755)
        else:
            os.chmod(dst, stat.S_IMODE(src.stat().st_mode))


def copy_clean_dir(template_root: Path, target_root: Path, rel_dir: str) -> None:
    src_dir = template_root / rel_dir
    if src_dir.is_symlink() or not src_dir.is_dir():
        raise FileNotFoundError(f"템플릿 필수 디렉토리가 누락되었습니다: {rel_dir}")

    for dirpath, dirnames, filenames in os.walk(src_dir, followlinks=False):
        current = Path(dirpath)
        kept: list[str] = []
        for d in sorted(dirnames):
            dp = current / d
            if d in IGNORED_COPY_NAMES or dp.is_symlink():
                continue
            kept.append(d)
        dirnames[:] = kept

        for f in sorted(filenames):
            fp = current / f
            if f in IGNORED_COPY_NAMES or f.endswith((".pyc", ".pyo")) or fp.is_symlink():
                continue
            rel_posix = fp.relative_to(template_root).as_posix()
            copy_clean_file(fp, target_root / rel_posix, rel_posix)


def update_target_gitignore(target: Path) -> None:
    gitignore_path = target / ".gitignore"
    existing = gitignore_path.read_text(encoding="utf-8").replace("\r\n", "\n")
    lines = {line.strip() for line in existing.splitlines()}
    updated = existing
    if ".okf-backups/" not in lines:
        sep = "" if updated.endswith("\n") else "\n"
        updated += f"{sep}\n# OKF garden pre-edit snapshots (Gitless fallback)\n.okf-backups/\n"
    additions: list[str] = []
    if ".claude/skills" not in lines:
        additions.append(".claude/skills")
    if ".claude/skills/" not in lines:
        additions.append(".claude/skills/")
    if additions:
        sep = "" if updated.endswith("\n") else "\n"
        block = (
            f"{sep}\n"
            "# OS-native live link to .agents/skills (managed by scripts/sync_desk.py)\n"
            + "\n".join(additions)
            + "\n"
        )
        updated += block
    if updated != existing:
        gitignore_path.write_text(updated, encoding="utf-8", newline="\n")


def stamp_seed_template(seed_path: Path, dst_path: Path, replacements: dict[str, str]) -> None:
    if not seed_path.is_file():
        raise FileNotFoundError(f"시드 템플릿 파일을 찾을 수 없습니다: {seed_path}")
    text = seed_path.read_text(encoding="utf-8").replace("\r\n", "\n")
    for placeholder, value in replacements.items():
        text = text.replace(placeholder, value)

    remaining = sorted(set(PLACEHOLDER_RE.findall(text)))
    if remaining:
        raise ValueError(f"{dst_path.name}에 미치환 플레이스홀더가 남아 있습니다: {remaining}")
    dst_path.write_text(text, encoding="utf-8", newline="\n")


def seed_okf_kb(
    target: Path,
    desk_slug: str,
    owner: str,
    role: str,
    workflows: str,
    outputs: str,
    track_slug: str,
    track_title: str,
    track_summary: str,
    iso_date: str,
) -> None:
    kb_root = target / "kb"
    tracking_dir = kb_root / "tracking"
    track_dir = kb_root / "tracks" / track_slug
    tracking_dir.mkdir(parents=True, exist_ok=True)
    track_dir.mkdir(parents=True, exist_ok=True)

    clean_owner = normalize_single_line(owner)
    clean_role = normalize_single_line(role)
    clean_workflows = normalize_single_line(workflows)
    clean_outputs = normalize_single_line(outputs)
    clean_title = normalize_single_line(track_title)
    clean_summary = normalize_single_line(track_summary)
    if not clean_summary.endswith((".", "!", "?")):
        clean_summary_sentence = f"{clean_summary}."
    else:
        clean_summary_sentence = clean_summary

    tracking_filename = f"{iso_date}-work-tracking.md"
    tracking_title = f"{iso_date} Work Tracking - {desk_slug} 초기 셋업"
    tracking_desc = f"{clean_owner}의 {desk_slug} 개인 Agentic Workspace 초기 셋업 및 첫 주력 트랙 착수 스냅샷."
    generated_at = f"{iso_date}T00:00:00Z"

    # 0. kb/index.md (Root index with OKF v0.3 SPEC §8.1 frontmatter)
    root_index_doc = "\n".join(
        [
            "---",
            'okf_version: "0.3"',
            f"title: {yaml_quote(f'{desk_slug} Knowledge Base')}",
            f"description: {yaml_quote(f'OKF v0.3 personal knowledge bundle for {clean_owner} ({desk_slug}).')}",
            "---",
            "",
            f"# {desk_slug} Knowledge Base Index",
            "",
            f"{clean_owner}의 `{desk_slug}` 개인 Agentic Workspace `OKF v0.3` 업무 지식함 루트 목차입니다.",
            "",
            "## Knowledge Directories",
            "",
            "- [Work Tracking Index](./tracking/index.md) - 일자별 업무 현황 · 일정 · 후속 조치 스냅샷 색인 (`type: Tracking`).",
            "- [Tracks Index](./tracks/index.md) - 담당 핵심 프로젝트 · 캠페인 · 고객 · 정기 업무 트랙 정본 색인 (`type: Track`).",
            "- [Decisions Index](./decisions/index.md) - 업무 기준 · 전략 · 운영 의사결정 기록 색인 (`type: Decision`).",
            "- [References Index](./references/index.md) - 출처 원문이 검증된 리서치 · 규정 · 재사용 참고 자료 색인 (`type: Reference`).",
            "",
        ]
    )
    (kb_root / "index.md").write_text(root_index_doc, encoding="utf-8", newline="\n")

    # 1. kb/tracking/<date>-work-tracking.md (Concept: type Tracking)
    tracking_doc = "\n".join(
        [
            "---",
            f"type: {yaml_quote('Tracking')}",
            f"title: {yaml_quote(tracking_title)}",
            f"description: {yaml_quote(tracking_desc)}",
            f"tags: [{yaml_quote('tracking')}, {yaml_quote('onboarding')}, {yaml_quote(track_slug)}]",
            "generated:",
            f"  by: {yaml_quote('process:provision-desk')}",
            f"  at: {yaml_quote(generated_at)}",
            "---",
            "",
            f"# {iso_date} Work Tracking",
            "",
            "## Workspace Baseline",
            "",
            "| 항목 | 설정 값 |",
            "| :--- | :--- |",
            f"| **작업장 (Workspace)** | `{desk_slug}` |",
            f"| **사용자 (Owner)** | {escape_markdown_table_cell(clean_owner)} |",
            f"| **직무 영역 (Role)** | {escape_markdown_table_cell(clean_role)} |",
            f"| **핵심 반복 업무** | {escape_markdown_table_cell(clean_workflows)} |",
            f"| **주력 입력 · 산출물** | {escape_markdown_table_cell(clean_outputs)} |",
            "",
            "## Initial Primary Track",
            "",
            f"- [{clean_title}](../tracks/{track_slug}/overview.md) - {clean_summary_sentence}",
            "",
            "## Next Actions",
            "",
            "- `imports/`에 첫 분석 원본 파일(사전 개인정보 열 삭제 완료본)을 배치하고 Read-Only 원칙으로 분석 스크립트를 실행합니다.",
            "- `playground/`에서 반복 계산·검토용 단일 파일 미니 웹 도구를 1개 제작하고 로컬 Git 세이브포인트를 기록합니다.",
            "- 주요 업무 기준과 의사결정을 `kb/decisions/`와 `kb/references/`에 출처와 함께 누적합니다.",
            "",
        ]
    )
    (tracking_dir / tracking_filename).write_text(tracking_doc, encoding="utf-8", newline="\n")

    # 2. kb/tracks/<track-slug>/overview.md (Concept: type Track, 5-Section Current-Truth Rewrite)
    overview_doc = "\n".join(
        [
            "---",
            f"type: {yaml_quote('Track')}",
            f"title: {yaml_quote(clean_title)}",
            f"description: {yaml_quote(clean_summary_sentence)}",
            f"tags: [{yaml_quote('track')}, {yaml_quote(track_slug)}]",
            "generated:",
            f"  by: {yaml_quote('process:provision-desk')}",
            f"  at: {yaml_quote(generated_at)}",
            "---",
            "",
            f"# {clean_title}",
            "",
            "## Current Status",
            "",
            clean_summary_sentence,
            "",
            f"- **담당 직무 영역**: {clean_role}",
            f"- **핵심 반복 업무**: {clean_workflows}",
            f"- **초기 스냅샷**: [{iso_date} Work Tracking](../../tracking/{tracking_filename})",
            "",
            "## Canonical Links & Metrics",
            "",
            f"- **주력 입력 자료 및 선호 산출물**: {clean_outputs}",
            "- **원본 보관 원칙**: 모든 외부 원본은 `imports/` 폴더에 읽기 전용(Read-Only)으로 보관하고, 정제 · 요약 산출물은 `exports/` 및 `kb/`에 기록합니다.",
            "- **수치 · 정산 검산**: `[원본 유효 행 수 == 결과 행 수]` 및 `[원본 합계 금액 == 결과 합계 금액 (차액 0원)]` 자동 검증 통과.",
            "- **지식함 정합성**: 문서 갱신 후 `uv run --script .agents/skills/okf-generate/scripts/validate.py kb --strict` (`0 errors, 0 warnings`) 통과 후 로컬 Git 커밋.",
            "",
            "## Active Workstreams",
            "",
            f"- `{track_slug}` 초기 기준선 수립 및 첫 실무 입력 자료(`imports/`) 확보.",
            "",
            "## Key Decisions",
            "",
            "- 핵심 수치 · 규정 · 사실은 원문(`문서명 · 쪽수 · 조항 · URL`)을 대조해 표기하고 미확인 추정은 기록하지 않습니다.",
            "",
            "## Next Actions",
            "",
            "- 첫 반복 산출물 초안을 `exports/` 또는 `playground/`에 생성하고 검산 기준을 확정합니다.",
            "",
        ]
    )
    (track_dir / "overview.md").write_text(overview_doc, encoding="utf-8", newline="\n")

    # 3. kb/tracks/<track-slug>/index.md (NO frontmatter)
    track_index_doc = "\n".join(
        [
            f"# {clean_title} Index",
            "",
            f"`{track_slug}` 주력 업무 트랙의 상시 정본과 관련 문서를 색인합니다.",
            "",
            "## Documents",
            "",
            f"- [{clean_title} Overview](./overview.md) - {clean_summary_sentence}",
            "",
        ]
    )
    (track_dir / "index.md").write_text(track_index_doc, encoding="utf-8", newline="\n")

    # 4. kb/tracking/index.md (NO frontmatter)
    tracking_index_doc = "\n".join(
        [
            "# Work Tracking Index",
            "",
            "일자별 업무 진행 현황과 주요 일정, 미결 조치를 불변 스냅샷(`YYYY-MM-DD-work-tracking.md`, `type: Tracking`)으로 최신순 색인합니다.",
            "",
            "## Snapshots",
            "",
            f"- [{iso_date} Work Tracking](./{tracking_filename}) - {tracking_desc}",
            "",
        ]
    )
    (tracking_dir / "index.md").write_text(tracking_index_doc, encoding="utf-8", newline="\n")

    # 5. kb/tracks/index.md (NO frontmatter)
    tracks_index_doc = "\n".join(
        [
            "# Tracks Index",
            "",
            "담당 프로젝트 · 캠페인 · 거래처 · 핵심 과업별 하위 폴더(`<slug>/index.md`)와 상시 정본(`overview.md`, `type: Track`)을 색인합니다.",
            "",
            "## Active Tracks",
            "",
            f"- [{clean_title}](./{track_slug}/index.md) - {clean_summary_sentence}",
            "",
        ]
    )
    (kb_root / "tracks" / "index.md").write_text(tracks_index_doc, encoding="utf-8", newline="\n")

    # 6. kb/log.md (NO frontmatter, reverse-chronological single date heading)
    log_doc = "\n".join(
        [
            "# Modification Log",
            "",
            f"## {iso_date}",
            "",
            f"- **Creation**: Created [{clean_title}](tracks/{track_slug}/overview.md) and index for the initial track.",
            f"- **Creation**: Created [{iso_date} Work Tracking](tracking/{tracking_filename}) for `{desk_slug}` setup.",
            "- **Creation**: Initialized `OKF v0.3` bundle ([Tracking](tracking/index.md), [Tracks](tracks/index.md), [Decisions](decisions/index.md), [References](references/index.md)).",
            "",
        ]
    )
    (kb_root / "log.md").write_text(log_doc, encoding="utf-8", newline="\n")


def resolve_template_commit(template_root: Path) -> str:
    if not (template_root / ".git").exists():
        return "zip-release"
    rc, out, _ = run_cmd(["git", "rev-parse", "--short", "HEAD"], template_root)
    commit = out.strip()
    if rc == 0 and commit:
        return commit
    return "zip-release"


def write_template_origin(target: Path, template_root: Path) -> None:
    now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    origin_data = {
        "schema_version": 1,
        "template_id": TEMPLATE_ID,
        "template_version": TEMPLATE_VERSION,
        "template_commit": resolve_template_commit(template_root),
        "created_at": now_utc,
        "updated_at": now_utc,
    }
    origin_path = target / ".agents" / "template-origin.json"
    origin_path.parent.mkdir(parents=True, exist_ok=True)
    origin_path.write_text(
        json.dumps(origin_data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def init_git_repo_and_commit(target: Path, desk_slug: str, owner: str) -> None:
    rc, _, err = run_cmd(["git", "init", "-b", "main"], target)
    if rc != 0:
        rc2, _, err2 = run_cmd(["git", "init"], target)
        if rc2 != 0:
            raise RuntimeError(f"git init 실패: {err.strip() or err2.strip()}")
        run_cmd(["git", "symbolic-ref", "HEAD", "refs/heads/main"], target)

    run_cmd(["git", "config", "core.autocrlf", "false"], target)

    rc_name, out_name, _ = run_cmd(["git", "config", "user.name"], target)
    if rc_name != 0 or not out_name.strip():
        run_cmd(["git", "config", "user.name", normalize_single_line(owner)], target)

    rc_email, out_email, _ = run_cmd(["git", "config", "user.email"], target)
    if rc_email != 0 or not out_email.strip():
        run_cmd(["git", "config", "user.email", f"{desk_slug}@local.desk"], target)

    rc_add, _, err_add = run_cmd(["git", "add", "-A"], target)
    if rc_add != 0:
        raise RuntimeError(f"git add -A 실패: {err_add.strip()}")

    commit_msg = f"chore(desk): initialize {desk_slug} agentic workspace"
    rc_commit, out_commit, err_commit = run_cmd(["git", "commit", "-m", commit_msg], target)
    if rc_commit != 0:
        raise RuntimeError(f"git commit 실패: {(err_commit or out_commit).strip()}")


def print_handoff_box(target: Path, template_root: Path, desk_slug: str, iso_date: str, track_slug: str) -> None:
    try:
        rel_display = os.path.relpath(target, template_root)
    except ValueError:
        rel_display = str(target)

    print("")
    print("=" * 74)
    print(f"  [완료] 개인 Agentic Workspace `{desk_slug}` 생성 및 검증 완료!")
    print("=" * 74)
    print(f"  - 새 작업장 경로  : {target}")
    print(f"  - 상대 이동 경로  : {rel_display}")
    print(f"  - 템플릿 원본 보존: {template_root.name} 폴더는 100% 수정되지 않고 깨끗하게 유지됩니다.")
    print(f"  - 생성된 핵심 자산: AGENTS.md, README.md, CLAUDE.md(OS 링크), .claude/skills(OS 링크),")
    print(f"                      .env(로컬 전용), kb/tracking/{iso_date}-work-tracking.md,")
    print(f"                      kb/tracks/{track_slug}/overview.md")
    print("-" * 74)
    print("  [다음 단계 — 세션 전환 안내 (Session Switch)]")
    print("  현재 `workshop-desk-template` 세션을 닫고, 아래 명령으로 새 작업장 폴더에서")
    print("  에이전트 세션을 새로 열어 업무를 시작하세요:")
    print("")
    if os.name == "nt":
        print(f'    - Claude Code : cd "{target}"; claude')
        print(f'    - Antigravity : agy "{target}"')
        print(f'    - Codex       : cd "{target}"; codex')
        print(f'    - VS Code     : code "{target}"')
        print("    - GUI 전환    : VS Code / Antigravity 앱: 상단 메뉴 File → Open Folder... (파일 → 폴더 열기)에서 새 폴더 선택")
    else:
        print(f'    - Claude Code : cd "{target}" && claude')
        print(f'    - Antigravity : agy "{target}"')
        print(f'    - Codex       : cd "{target}" && codex')
        print(f'    - VS Code     : code "{target}"')
        print("    - GUI 전환    : VS Code / Antigravity 앱: 상단 메뉴 File → Open Folder... (파일 → 폴더 열기)에서 새 폴더 선택")
    print("=" * 74)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slug", required=True, help="Target desk folder slug (auto-appends -desk if omitted).")
    parser.add_argument(
        "--parent-dir",
        type=Path,
        default=None,
        help="Parent directory where <slug>-desk will be created (defaults to template parent '..').",
    )
    parser.add_argument("--owner", required=True, help="Owner name or nickname.")
    parser.add_argument("--role", required=True, help="Role category (one of the 6 universal roles or custom).")
    parser.add_argument("--workflows", required=True, help="Primary recurring workflows.")
    parser.add_argument("--outputs", required=True, help="Primary inputs and preferred output formats.")
    parser.add_argument("--track-slug", required=True, help="Primary track lowercase slug (e.g. monthly-settlement).")
    parser.add_argument("--track-title", required=True, help="Human-readable title of the first track.")
    parser.add_argument("--track-summary", required=True, help="Concise 1-line summary of the first track.")
    parser.add_argument("--date", default=None, help="ISO date YYYY-MM-DD (defaults to local today).")
    parser.add_argument(
        "--link-strategy",
        choices=["auto", "symlink", "windows-fallback"],
        default="auto",
        help="OS linking strategy passed to scripts/sync_desk.py --init (default: auto).",
    )
    args = parser.parse_args()

    template_root = Path(__file__).resolve().parent.parent
    seeds_dir = template_root / ".agents" / "skills" / "setup-desk" / "seeds"

    try:
        desk_slug = normalize_desk_slug(args.slug)
        track_slug = normalize_track_slug(args.track_slug)
        iso_date = normalize_iso_date(args.date)
        owner = normalize_single_line(args.owner)
        role = normalize_single_line(args.role)
        workflows = normalize_single_line(args.workflows)
        outputs = normalize_single_line(args.outputs)
        track_title = normalize_single_line(args.track_title)
        track_summary = normalize_single_line(args.track_summary)
        for field_name, val in (
            ("--owner", owner),
            ("--role", role),
            ("--workflows", workflows),
            ("--outputs", outputs),
            ("--track-title", track_title),
            ("--track-summary", track_summary),
        ):
            if not val:
                raise ValueError(f"{field_name} 값이 비어 있습니다.")
    except ValueError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1

    parent_dir = (args.parent_dir.expanduser().resolve() if args.parent_dir else template_root.parent.resolve())
    target = (parent_dir / desk_slug).resolve()
    template_resolved = template_root.resolve()

    if target == template_resolved or template_resolved in target.parents or target in template_resolved.parents:
        print(
            f"[FAIL] 생성 대상 경로({target})가 템플릿 팩토리({template_resolved})와 겹칩니다. "
            "상위 형제 폴더에 생성해야 합니다.",
            file=sys.stderr,
        )
        return 1

    existed_empty_target = False
    if target.exists() or target.is_symlink():
        if target.is_symlink() or not target.is_dir():
            print(f"[FAIL] 대상 경로에 이미 파일 또는 링크가 존재합니다: {target}", file=sys.stderr)
            return 1
        if any(target.iterdir()):
            print(f"[FAIL] 대상 폴더가 이미 존재하며 비어 있지 않습니다: {target}", file=sys.stderr)
            return 1
        existed_empty_target = True

    uv_bin = resolve_uv_binary()
    if uv_bin is None:
        print(
            "[FAIL] `uv` 실행 파일을 찾을 수 없습니다. 아래 명령으로 `uv`를 설치한 뒤 터미널을 다시 열어 재시도하세요:\n"
            f"{UV_INSTALL_GUIDE}",
            file=sys.stderr,
        )
        return 1

    # Step 2: Non-fatal Cloud-Sync path warning
    lowered_target = str(target).replace("\\", "/").lower()
    matched_cloud = [m for m in CLOUD_SYNC_MARKERS if m in lowered_target]
    if matched_cloud:
        recommended = r"C:\workspace\<my-desk>" if os.name == "nt" else "~/workspace/<my-desk>"
        print(
            f"[WARN] 클라우드 동기화 폴더({', '.join(matched_cloud)}) 내부에 작업장이 생성됩니다: {target}\n"
            f"       Git 잠금 충돌 및 로컬 파일 자동 업로드 방지를 위해 추후 로컬 전용 경로({recommended}) 사용을 권장합니다."
        )

    parent_dir.mkdir(parents=True, exist_ok=True)
    staging_dir = parent_dir / f".{desk_slug}.staging-{uuid.uuid4().hex[:8]}"
    promoted = False

    try:
        # Step 3: Build clean workspace inside sibling staging directory
        staging_dir.mkdir(parents=True, exist_ok=False)
        for rel_file in COPY_FILE_ALLOWLIST:
            copy_clean_file(template_root / rel_file, staging_dir / rel_file, rel_file)
        for rel_dir in COPY_DIR_ALLOWLIST:
            copy_clean_dir(template_root, staging_dir, rel_dir)

        # Step 4: Ignore .claude/skills in staging/.gitignore while keeping .claude/settings.json tracked
        update_target_gitignore(staging_dir)

        # Step 5 & 6: Stamp AGENTS.md & README.md
        replacements = {
            "<DESK_SLUG>": desk_slug,
            "<OWNER_NAME>": escape_markdown_table_cell(owner),
            "<ROLE_CATEGORY>": escape_markdown_table_cell(role),
            "<PRIMARY_WORKFLOWS>": escape_markdown_table_cell(workflows),
            "<TOOLS_AND_OUTPUTS>": escape_markdown_table_cell(outputs),
        }
        stamp_seed_template(seeds_dir / "AGENTS-template.md", staging_dir / "AGENTS.md", replacements)
        stamp_seed_template(seeds_dir / "README-desk-template.md", staging_dir / "README.md", replacements)

        # Step 7: Write CLAUDE.md ("@AGENTS.md\n") for initial Git commit
        (staging_dir / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8", newline="\n")

        # Step 8: Seed strict OKF v0.3 kb/
        seed_okf_kb(
            target=staging_dir,
            desk_slug=desk_slug,
            owner=owner,
            role=role,
            workflows=workflows,
            outputs=outputs,
            track_slug=track_slug,
            track_title=track_title,
            track_summary=track_summary,
            iso_date=iso_date,
        )

        # Step 8.5: Write .agents/template-origin.json metadata (UTF-8 LF)
        write_template_origin(staging_dir, template_root)

        # Step 9: Fresh Git init + initial commit inside staging
        init_git_repo_and_commit(staging_dir, desk_slug, owner)

        # Step 10: Validate OKF v0.3 kb/ (0 errors, 0 warnings) inside staging BEFORE promoting
        okf_rc, okf_out, okf_err = run_cmd(
            [
                uv_bin,
                "run",
                "--script",
                str(staging_dir / ".agents" / "skills" / "okf-generate" / "scripts" / "validate.py"),
                "kb",
                "--strict",
                "--json",
            ],
            staging_dir,
        )
        combined_err = (okf_err or okf_out).strip()
        needs_proxy_hint = okf_rc in {2, 127} or any(
            marker in combined_err.lower() for marker in NETWORK_ERROR_MARKERS
        )
        try:
            okf_parsed = json.loads(okf_out)
        except json.JSONDecodeError as exc:
            hint = UV_PROXY_HINT if (needs_proxy_hint or okf_rc != 0) else ""
            raise RuntimeError(
                f"validate.py kb --strict --json 출력 파싱 실패 (exit {okf_rc}): {combined_err}{hint}"
            ) from exc
        okf_errors = int(okf_parsed.get("errors", 0))
        okf_warnings = int(okf_parsed.get("warnings", 0))
        okf_info = int(okf_parsed.get("info", 0))
        print(
            f"[OKF v0.3] validate.py kb --strict: {okf_errors} error(s), "
            f"{okf_warnings} warning(s), {okf_info} info"
        )
        if okf_rc != 0 or okf_errors != 0 or okf_warnings != 0:
            hint = UV_PROXY_HINT if needs_proxy_hint else ""
            raise RuntimeError(
                f"validate.py kb --strict 검증 실패 (exit {okf_rc}, errors={okf_errors}, warnings={okf_warnings}): "
                f"{combined_err}{hint}"
            )

        # Step 11: Atomically promote staging -> target
        if existed_empty_target and target.is_dir() and not any(target.iterdir()):
            target.rmdir()
        os.replace(staging_dir, target)
        promoted = True

        # Step 12: Run sync_desk.py --init (OS-native links bound to final path) & check_desk.py inside target
        sync_rc, sync_out, sync_err = run_cmd(
            [
                sys.executable,
                str(target / "scripts" / "sync_desk.py"),
                "--init",
                "--link-strategy",
                args.link_strategy,
            ],
            target,
        )
        if sync_out.strip():
            print(sync_out.strip())
        if sync_rc != 0:
            raise RuntimeError(f"sync_desk.py --init 실패 (exit {sync_rc}): {sync_err.strip()}")

        chk_rc, chk_out, chk_err = run_cmd(
            [sys.executable, str(target / "scripts" / "check_desk.py")],
            target,
        )
        if chk_out.strip():
            print(chk_out.strip())
        if chk_rc != 0:
            raise RuntimeError(f"check_desk.py 검증 실패 (exit {chk_rc}): {(chk_err or chk_out).strip()}")

    except Exception as exc:
        if not promoted:
            if staging_dir.exists() or staging_dir.is_symlink() or is_junction(staging_dir):
                try:
                    rmtree_force(staging_dir)
                except OSError as cleanup_exc:
                    print(f"[WARN] 스테이징 폴더 정리 실패 ({staging_dir}): {cleanup_exc}", file=sys.stderr)
        else:
            if target.exists() or target.is_symlink() or is_junction(target):
                try:
                    rmtree_force(target)
                    if existed_empty_target:
                        target.mkdir(parents=True, exist_ok=True)
                    print(f"[ROLLBACK] 승격 후 검증 실패로 미완성 폴더를 롤백 정리했습니다: {target}", file=sys.stderr)
                except OSError as cleanup_exc:
                    print(f"[WARN] 롤백 정리 실패 ({target}): {cleanup_exc}", file=sys.stderr)
        print(f"[FAIL] 작업장 프로비저닝 중 오류가 발생했습니다: {exc}", file=sys.stderr)
        return 1

    # Step 13: Print Korean Session Switch Handoff Box
    print_handoff_box(target, template_root, desk_slug, iso_date, track_slug)
    return 0


if __name__ == "__main__":
    sys.exit(main())
