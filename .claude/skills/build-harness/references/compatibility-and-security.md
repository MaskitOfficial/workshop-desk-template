# Cross-Agent, Cross-OS & Security Compatibility Invariants

This specification defines the 4 physical invariants wired and deterministically enforced by `scripts/verify_harness.py` so any sub-workspace harness works identically across **Claude Code**, **OpenAI Codex**, and **Antigravity** on **macOS** and **Windows** using standard repository files and pure-POSIX shell hooks.

---

## 1. Instruction Entrypoint Parity (`AGENTS.md` + `CLAUDE.md`, `0` Git `120000` Symlinks)

| File | Git Mode | Role | Agent Support |
| :--- | :---: | :--- | :--- |
| `AGENTS.md` | `100644` (LF) | Canonical workspace instructions (authored freely per project) | Native in OpenAI Codex and Antigravity |
| `CLAUDE.md` | `100644` (LF, `11 B`) | Exact content `@AGENTS.md\n` | Native `@import` in Claude Code on macOS, Windows, and Linux |
| `GEMINI.md` | *Absent* | Prohibited to prevent split-brain instructions | Antigravity loads `AGENTS.md` natively |

- **Why `@AGENTS.md\n` instead of Git symlinks**:
  - Git symlinks (`mode 120000`) break on Windows machines without Developer Mode or Administrator privileges, materializing as plain text files after `git clone`.
  - Tracking `CLAUDE.md` as a regular 11-byte file containing `@AGENTS.md\n` works out of the box after `git clone` on any OS with no extra setup or runtime hooks.
  - During read-only verification (`verify_harness.py <target>`), an existing local `samefile` link between `CLAUDE.md` and `AGENTS.md` is also accepted provided the Git index contains **`0` mode-`120000` symlinks**.

---

## 2. Skill Tree Parity (`.agents/skills/` SSoT + Git-Ignored `.claude/skills` Link)

- **Single Source of Truth**: All project-local skills live in `.agents/skills/<skill-name>/SKILL.md` as regular Git-tracked files (`100644`). OpenAI Codex and Antigravity load `.agents/skills/` natively.
- **Claude Code Bridge**: `.claude/skills` is excluded via `.gitignore` (never tracked in Git) and linked locally to `.agents/skills`:
  - **macOS / Linux**: Relative POSIX symlink `.claude/skills -> ../.agents/skills`.
  - **Windows**: Non-admin NTFS Directory Junction created via `_winapi.CreateJunction` (or `cmd /c mklink /J`).
  - **Deletion Safety Fuse**: Never run recursive deletion (`rm -rf` / `shutil.rmtree`) blindly on `.claude/skills`; always inspect `is_symlink()` and `is_junction()` first and remove only the link/junction entry (`unlink()` / `os.rmdir()`) so `.agents/skills/` contents are never deleted.
- **Skill Manifest Contract**:
  - Every subdirectory `<skill-name>` under `.agents/skills/` MUST contain a regular LF `SKILL.md` with YAML frontmatter where:
    - `name` equals `<skill-name>` and matches `^[a-z0-9]+(?:-[a-z0-9]+)*$` (`<= 64` chars).
    - `description` is non-empty and written in concise English (no Hangul/CJK characters; standard English punctuation such as em-dashes and smart quotes is allowed), parsed strictly via `pyyaml==6.0.5` (`yaml.safe_load()`).
- **No Vendor-Locked Agent Files**:
  - `.claude/agents/*.md` files are invisible to Codex and Antigravity and often pin legacy vendor models. Migrate their workflow rules into `.agents/skills/` and retire `.claude/agents/*.md` (`--retire-claude-agents` moves them safely to `.git/harness-backup/claude-agents/`).

---

## 3. Cross-OS Line Endings (`LF`) & Local MCP Hygiene

- **`.gitattributes` Enforcement**:
  - Every sub-workspace includes `* text=auto eol=lf` plus explicit `eol=lf` rules for `*.sh`, `.githooks/*`, `*.py`, `*.md`, `*.json`, `*.toml`, `*.yml`, and `*.yaml`.
  - Prevents Windows `CRLF` checkouts from breaking POSIX `#!/bin/sh` Git hooks (`bad interpreter: /bin/sh^M`).
- **Local MCP Config Isolation**:
  - Local MCP configuration files (`.mcp.json`, `.agents/mcp_config.json`, `.codex/config.toml`) and `.claude/settings.local.json` are excluded in `.gitignore` and kept private (`chmod 600` on POSIX) so credentials never enter Git history.
  - On Windows, stdio MCP server definitions invoking `npx` must wrap the command with `cmd /c npx ...`.

---

## 4. Credential Dual Lock & Pure-POSIX `#!/bin/sh` Git Hooks

### 4.1 Credential Dual Lock (`.gitignore` + `.claude/settings.json`)
- `.gitignore` excludes `.env`, `.env.*` (with `!.env.example` exception), `.dev.vars`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `.mcp.json`, `.agents/mcp_config.json`, `.codex/config.toml`, `.claude/settings.local.json`, and `.claude/skills`.
- `.claude/settings.json` merges the required 20 `permissions.deny` rules while preserving any existing `allow` or project keys:
  - `Read(./.env)`, `Edit(./.env)`, `Write(./.env)`, `Read(**/.env)`, `Edit(**/.env)`, `Write(**/.env)`
  - `Read(./.env.local)`, `Edit(./.env.local)`, `Read(**/.env.local)`
  - `Read(./.dev.vars)`, `Edit(./.dev.vars)`, `Read(**/.dev.vars)`
  - `Read(**/*.pem)`, `Read(**/*.key)`, `Read(**/*.p12)`, `Read(**/*.pfx)`
  - `Read(./.mcp.json)`, `Read(./.agents/mcp_config.json)`, `Read(./.codex/config.toml)`
  - `Bash(cat *.env*)` (current Claude Code space-separated wildcard syntax)
- Wildcards such as `Read(./.env.*)` or `Read(**/.env.*)` are explicitly forbidden so `.env.example` remains readable by agents, and deprecated colon-syntax shell rules (`Bash(<cmd>:*.env*)`) are flagged and automatically stripped during `--wire`.

### 4.2 Pure-POSIX `#!/bin/sh` Git Hooks (`.githooks/`, Brownfield-Safe `core.hooksPath`)
Git hooks are self-contained POSIX shell scripts with no language-runtime dependency:
- **`.githooks/pre-commit`** (`0755`, `LF`, pure `#!/bin/sh`):
  - Blocks staged Git symlinks (`mode 120000` via `git -c core.quotepath=false diff --cached --raw --diff-filter=ACMR`) while permitting `git rm` cleanup commits.
  - Uses `set -f` and `git -c core.quotepath=false` to safely block staged forbidden secret/key/MCP/skills paths (`.env`, `.env.*` except `.env.example`, `.dev.vars`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `.mcp.json`, `.agents/mcp_config.json`, `.codex/config.toml`, `.claude/settings.local.json`, and `.claude/skills` at root or nested paths).
  - Scans all added diff lines (`^\+` excluding `^\+\+\+( |$)`, catching lines starting with `+`) for leaked API tokens (`sk-ant-*`, `sk-proj-*`, `ghp_*`, `github_pat_*`, `xoxb-*`, `xoxp-*`, `AIza*`, `AKIA*` with exact boundaries) and PEM private key headers. Regional PII checks (such as Korean Resident Registration Number detection) are opt-in via `--wire --pii-locale ko` and recorded via a `# pii-locale: ko|none` marker line inside `.githooks/pre-commit` so `verify_harness.py` validates parity automatically.
- **`.githooks/pre-push`** (`0755`, `LF`, pure `#!/bin/sh`, optional per Step 1 policy):
  - `local-only`: Blocks all external `git push` unless `ALLOW_HARNESS_PUSH_OVERRIDE=1` is explicitly exported.
  - `private-allowlist`: Permits pushing ONLY when the destination remote URL (`$2`) matches one of the configured allowlisted substrings/patterns (otherwise exits non-zero unless `ALLOW_HARNESS_PUSH_OVERRIDE=1`).
  - `none`: Leaves push unrestricted / preserves existing repository push behavior.
- **Brownfield Foreign `core.hooksPath` & 2nd-PC Clone Safety**:
  - When a repository already configures a foreign `core.hooksPath` (such as Husky v9 `.husky/_`), `--wire` preserves it by default, backs up any non-managed `.githooks/*` losslessly to `.git/harness-backup/hooks/`, and emits chaining instructions targeting the effective hook directory (resolving `.husky/_` to parent `.husky/`). Pass `--force-hooks` to back up `previous-hooks-path.txt` and switch `core.hooksPath` to `.githooks`.
  - `verify` accepts either `core.hooksPath = .githooks` or a foreign `core.hooksPath` whose effective `pre-commit` (and `pre-push`, if `.githooks/pre-push` exists) invokes `.githooks/pre-commit` (and `.githooks/pre-push`).
  - On a fresh `git clone` on a 2nd PC, restore both `git config core.hooksPath .githooks` (for `.githooks`-managed repos) and the local `.claude/skills` link.
