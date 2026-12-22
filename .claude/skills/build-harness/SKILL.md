---
name: build-harness
description: >-
  Build, normalize, or audit a dedicated sibling sub-workspace (../<slug>) or
  existing external folder so its harness works seamlessly across Claude Code,
  OpenAI Codex, and Antigravity on both macOS and Windows, then register its
  driving playbook in the host desk's kb/. Use ONLY when creating a dedicated
  sibling sub-workspace/repo or auditing/standardizing an existing external
  folder's agent harness. Do NOT use for single-file playground prototypes,
  routine desk-internal file analysis, OKF kb updates, or lightweight
  desk-internal role skills (role-*).
---

# Build Harness — Cross-OS Tri-Agent Sub-Workspace Harness Skill

Use this skill inside a Personal Agentic Desk (`*-desk`, `HQ: What & Why`) to establish, normalize, or audit a dedicated sibling execution sub-workspace (`../<slug>`, `Target: How`) so it runs cleanly across **Claude Code**, **OpenAI Codex**, and **Antigravity** on both **macOS** and **Windows**, then register its driving playbook in the host Desk's `kb/`.

- Communicate with the user in their conversation language using plain, domain-first wording without exposing internal jargon.
- Detailed cross-agent, cross-OS, and credential safety invariants: [compatibility-and-security.md](./references/compatibility-and-security.md)

---

## Core Architecture

1. **Desk-Decided Harness Content**:
   - Decide each sub-workspace's harness methodology and rules in the Desk conversation — whether installing an external skill pack (e.g., `npx skills@latest add ...` + running its `/setup-...` flow), authoring bespoke `AGENTS.md` + custom skills and native verification commands, or consolidating an existing Brownfield folder.
2. **Desk-Owned Strategic Context (`kb/`)**:
   - Keep overarching domain strategy, history, and cross-project context (`What & Why`) in the host Desk's `kb/` and supply task context when driving the sub-workspace (`How`).
   - Leave any internal operational context managed by an installed harness (e.g., local glossary, issue tracker, or agent docs) intact.
3. **Tri-Agent × Cross-OS Parity & Baseline Safety**:
   - Keep the physical compatibility layer lightweight and runtime-neutral: standard instruction/skill layout, `LF` line endings, Credential Dual Lock, and pure-POSIX `#!/bin/sh` Git hooks, verified deterministically by `scripts/verify_harness.py`.

---

## Step 1 — Diagnose & Decide in the Desk

1. **Keep Desk-Internal Work Inside the Desk**:
   - Do NOT spawn a sibling sub-workspace for single-file `playground/` tools, routine Desk-internal document analysis, OKF `kb/` curation, or lightweight Desk-internal role helpers (`role-*`).
2. **Run Read-Only Diagnosis (`0-byte` mutation asserted)**:
   - *(Runtime)* Run `verify_harness.py` via `uv run --script` (PEP 723 `pyyaml==6.0.5` SHA-256 lockfile, zero outbound data exfiltration).
   - *(Codex Sandbox Note)* When running inside OpenAI Codex CLI's default `workspace-write` sandbox from an active Desk, writing to a sibling directory (`../<slug>`) requires launching Codex with `codex --add-dir ..` or approving parent-directory write escalation.
   ```bash
   uv run --script .agents/skills/build-harness/scripts/verify_harness.py \
     --diagnose "<target-path>" --desk-root .
   ```
   - If a path trap is flagged (cloud-sync folder, `Downloads`, temp/ZIP preview, double-ZIP wrapper, or accidental nesting inside the active Desk), guide the user to a clean local sibling path (`../<slug>`).
3. **Agree on 3 Concrete Decisions Before Writing**:
   - **Target Path**: New sibling folder (`../<slug>`) or existing Brownfield folder/repo.
   - **Harness Strategy**:
     - *External Skill Pack / Official CLI*: Initialize the project with official CLIs, install upstream skills via `npx skills@latest add ...` (`skills-lock.json` tracked; never hand-copy untracked upstream skills), and run the pack's setup workflow (e.g., `/setup-...`) in the sub-workspace.
     - *Bespoke Custom Harness*: Co-design concise `AGENTS.md` operating rules, any custom `.agents/skills/<name>/SKILL.md` procedures, and native deterministic verification commands (`pnpm check && pnpm test`, domain verifier, etc.).
     - *Brownfield Cleanup*: Consolidate scattered/conflicting legacy instructions (`CLAUDE.md`, `GEMINI.md`, `.claude/agents/*.md`) without losing domain logic or Git history.
   - **Git Remote Push Policy**: `local-only` (block all external `git push`), `private-allowlist` (allow pushing only to specified private remote patterns), or `none` (leave remote push unrestricted / rely on existing repo hooks).

---

## Step 2 — Build the Agreed Harness Content

Carry out the strategy agreed in Step 1:
- Run official scaffolding/package/skill CLIs or delegate an external pack's `/setup-...` workflow inside the sub-workspace.
- Author or refine `AGENTS.md`, any project-specific `.agents/skills/<skill-name>/SKILL.md`, and the project's native verification commands.
- **Language Boundary**:
  - Keep every `.agents/skills/*/SKILL.md` YAML frontmatter (`name`, `description`) in concise English (no Hangul/CJK characters; standard English punctuation such as em-dashes and quotes is allowed) for reliable Tri-Agent routing.
  - Write `AGENTS.md` and skill bodies in the language that best fits the workspace (English default for software/engineering repos; owner's working language or English as agreed for domain pipelines).

---

## Step 3 — Wire Physical Compatibility & Pass the Hard Gate

1. **Wire Cross-Agent × Cross-OS Plumbing (Content-Preserving)**:
   - Promotes `CLAUDE.md`/`GEMINI.md` into `AGENTS.md` if needed (backing up conflicting files losslessly under `.git/harness-backup/`), writes tracked regular 11-byte `CLAUDE.md` (`@AGENTS.md\n`), merges `.claude/skills` into `.agents/skills` and links `.claude/skills` via OS-native symlink or Windows NTFS Junction, configures `.gitattributes` (`LF`), `.gitignore`, `.claude/settings.json` (20-rule Credential Dual Lock), and pure-POSIX `#!/bin/sh` Git hooks under `.githooks/`. If a Brownfield repo already sets a foreign `core.hooksPath` (such as Husky v9 `.husky/_`), `--wire` preserves it by default and prints chaining guidance for the effective hook directory (e.g., `.husky/pre-commit`); pass `--force-hooks` only when intentionally switching `core.hooksPath` to `.githooks` (backs up the previous value to `.git/harness-backup/hooks/previous-hooks-path.txt`).
   ```bash
   # Local-only push guard
   uv run --script .agents/skills/build-harness/scripts/verify_harness.py \
     --wire "<target-path>" --push-policy local-only

   # Private remote allowlist push guard
   uv run --script .agents/skills/build-harness/scripts/verify_harness.py \
     --wire "<target-path>" --push-policy private-allowlist --allow-remote "<org>/<repo>"

   # Compatibility plumbing only (no pre-push guard override)
   uv run --script .agents/skills/build-harness/scripts/verify_harness.py \
     --wire "<target-path>" --push-policy none
   ```
   - Pass `--retire-claude-agents` only after confirming any legacy `.claude/agents/*.md` rules have been migrated into `.agents/skills/` (moves originals safely to `.git/harness-backup/claude-agents/`).
2. **Run Deterministic Hard Verification (`Exit 0` Required)**:
   ```bash
   uv run --script .agents/skills/build-harness/scripts/verify_harness.py "<target-path>"
   ```
   - Fix every reported issue until `STATUS: PASS` (`0` issues, `Exit 0`).

---

## Step 4 — Register Driving Playbook in Desk `kb/` & Handoff

1. **Update the Host Desk's `kb/`**:
   - Using `okf-generate`, record the sub-workspace's path, chosen harness type, entrypoints, driving workflow, and verification gates in `kb/references/workspace-harness-registry.md` (creating it and linking it from `kb/references/index.md` if the Desk does not have one yet) and log the entry in `kb/log.md`.
   - Validate the Desk's knowledge bundle (`uv run --script .agents/skills/okf-generate/scripts/validate.py kb --strict`, `0 errors, 0 warnings`) and commit locally.
2. **Provide Concrete Launch Commands**:
   - If `herdr` is installed on the host Desk, provide the delegated proxy launch pattern alongside direct-session commands.
   - Always include OS-appropriate direct switch commands:
     - **macOS / Linux**: `cd "../<slug>" && claude` (or `codex` / `agy`)
     - **Windows PowerShell**: `cd "..\<slug>"; claude` (or `codex` / `agy`)
     - **IDE / Desktop App**: `File -> Open Folder` on `../<slug>`
   - **2nd-PC Fresh `git clone` Recovery (Git Hooks + Claude Code Skills)**:
     - Because `.git/config` (`core.hooksPath`) and `.claude/skills` are not transferred by `git clone`, include this 1-line recovery note for fresh clones on another machine (Husky repos restore hooks via `pnpm install`):
       - **macOS / Linux**: `git config core.hooksPath .githooks && mkdir -p .claude && ln -sfn ../.agents/skills .claude/skills`
       - **Windows PowerShell**: `git config core.hooksPath .githooks; New-Item -ItemType Directory -Force .claude | Out-Null; cmd /c mklink /J .claude\skills .agents\skills`
       - *(Or from a host Desk)*: `uv run --script <desk-path>/.agents/skills/build-harness/scripts/verify_harness.py --wire . --push-policy none`
