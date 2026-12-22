---
name: okf-garden
description: Holistic Open Knowledge Format (OKF) v0.3 bundle health audit (audit_okf.py delegating conformance to official okf-generate validate.py), inbound backlink tracing (--links-to), staleness and soft context budget triage, external log rotation, and approval-gated batch relocations with SPEC §5.4 deprecation stubs (move_okf.py). Use when auditing overall bundle health, tracing inbound backlinks, pruning stale or bloated hubs, rotating oversized modification logs, or retiring completed work orders outside the bundle. Never use for routine single-doc edits (use okf-generate) or read-only Q&A lookups (use okf-consume).
---

# Garden OKF Bundle (4-Phase Health Audit, Backlinks & Safe Batch Maintenance)

Keep long-lived Open Knowledge Format (OKF) v0.3 knowledge bundles conformant, fresh, and within single-read context budgets using deterministic diagnostics, inbound backlink tracing, human-approved triage, and atomic batch tools.

---

## 1. Core Boundaries & Safety Invariants

- **Official Conformance SSoT**: Never re-implement OKF conformance validation. `scripts/audit_okf.py` and `scripts/move_okf.py` always delegate conformance checks to `okf-generate/scripts/validate.py <bundle-root> --json` (pinned `pyyaml==6.0.5` via `uv lock --script`, Fail-Closed).
- **Dry-Run by Default**: `scripts/move_okf.py` always runs in dry-run mode unless `--apply` is explicitly supplied.
- **Hard Human Approval Gate**: Never execute batch relocations, destructive hub rewrites, or log rotations silently. Present a concise cleanup plan plus dry-run output and wait for explicit approval unless the user already authorized the exact batch upfront.
- **Lossless History Protection**:
  - In Git-enabled workspaces, `move_okf.py --apply` requires a clean bundle tree (pass `--allow-dirty` only when deliberately chaining changes inside an approved batch).
  - In Gitless workspaces (`.desk/mode.json` indicating Gitless mode or no `.git`), `move_okf.py --apply` automatically snapshots every affected file plus `manifest.json` under `.desk/backups/YYYYMMDD-HHMMSS/` before mutating disk.
- **Profile-Scoped Plain-Language UX**: In technical and audit contexts, report exact OKF v0.3 conformance terms and scorecard metrics. When presenting cleanup plans to non-technical users under a non-technical host workspace profile, use everyday terms ("Cleanup Checklist", "Archive Old Log Entries", "Refresh Current Summary", "Move Completed Checklists").

---

## 2. Inbound Backlink Tracing (`--links-to`)

Upstream `okf-consume/scripts/scan.py` parses frontmatter only and does not scan Markdown body links. Use `audit_okf.py --links-to` whenever you need every inbound reference to a concept (covering body Markdown links, `superseded_by`, and `sources[].resource`):

```bash
# List every inbound reference to a concept (relative to bundle-root or leading /)
uv run --script <skill-dir>/scripts/audit_okf.py <bundle-root> --links-to <concept-path>

# Structured JSON output for programmatic impact analysis
uv run --script <skill-dir>/scripts/audit_okf.py <bundle-root> --links-to <concept-path> --json
```

---

## 3. 4-Phase Gardening Workflow

```text
Phase 1: Deterministic Diagnostic Scan (audit_okf.py --json -> delegates validate.py --json)
   |
   v
Phase 2: Triage & Optional Read-Only Fact Check
   |
   v
Phase 3: Hard Approval Gate (Cleanup Plan + move_okf.py Dry-Run)
   |
   v
Phase 4: Safe Batch Execution (move_okf.py --apply) & Before->After Delta Verify
```

### Phase 1: Diagnostic Scan

```bash
# Full 4-axis scorecard + official OKF v0.3 conformance JSON
uv run --script <skill-dir>/scripts/audit_okf.py <bundle-root> --json

# Optional locale pending-item scan (e.g., en or ko) or custom regex
uv run --script <skill-dir>/scripts/audit_okf.py <bundle-root> --locale en --json

# Fail on conformance warnings as well as errors
uv run --script <skill-dir>/scripts/audit_okf.py <bundle-root> --strict --json
```

Behind corporate TLS proxies, set `UV_NATIVE_TLS=1` or `SSL_CERT_FILE`.

Save the Before JSON snapshot so Phase 4 can report exact Before -> After deltas.

### Phase 2: Triage & Optional Connected-Tool Fact Check

Classify findings into four actionable buckets:

1. **Conformance & Mechanical Hygiene**: Official `validate.py` errors/warnings/info, non-Markdown clutter (`.DS_Store`, `Thumbs.db`), case collisions, missing `generated`/`timestamp`, and advisory unindexed orphans.
2. **Freshness & Staleness**: Expired `stale_after` dates/timestamps (RFC 3339 or `YYYY-MM-DD`), stale hub/track summaries untouched past `--stale-days`, active links targeting `status: deprecated` concepts, and opt-in pending markers.
   - **Optional External Fact-Check Hook**: All CLI tools here are 100% local. Only if the host workspace already connects external collaboration tools, ask the user before running **read-only** verification checks. Never fabricate unverified outcomes.
3. **Soft Context Budgets**: Active concepts or `index.md` exceeding `--max-bytes` / `--max-lines` (default `40960 B` / `650 L`, authoring target `<= 25 KiB`), bloated top `>` preambles or dated H2 callouts, `index.md` descriptions over `90` visible chars (excluding URLs), and root `log.md` exceeding `--max-log-bytes` / `--max-log-lines` (`45056 B` / `750 L`) or entries over `120` visible chars.
4. **Structural Archival & Promotion**: Completed one-off execution specs ready to retire outside the bundle (e.g. `../archive/runs/YYYY-MM/`), flat directories over `--flat-limit` (`25`) or `--max-depth` (`3`), or decisions buried in snapshots ready to promote.

### Phase 3: Hard Approval Gate

Before mutating files in an interactive session:
1. Present the bucketed Cleanup Checklist with exact counts and file paths.
2. Run `move_okf.py move` and/or `move_okf.py rotate-log` in **dry-run mode** (omit `--apply`) and show the planned moves, stubs, link rewrites, index prunings, and log size reduction.
3. Stop and wait for explicit user confirmation (or confirm exact scope against an explicit upfront mandate).

### Phase 4: Safe Batch Execution & Delta Verification

```bash
# 1. Dry-run batch concept moves (intra-bundle or external archive to ../archive/runs/)
uv run --script <skill-dir>/scripts/move_okf.py move <bundle-root> \
  --map tracks/example/done-spec.md:../archive/runs/YYYY-MM/done-spec.md

# 2. Apply intra-bundle move while leaving a SPEC §5.4 deprecation stub at the old path
uv run --script <skill-dir>/scripts/move_okf.py move <bundle-root> \
  --map old/concept.md:new/concept.md --leave-stub --apply

# 3. Apply external retirement atomically (stages temp files, rewrites links, prunes index.md, rolls back on error)
uv run --script <skill-dir>/scripts/move_okf.py move <bundle-root> \
  --map tracks/example/done-spec.md:../archive/runs/YYYY-MM/done-spec.md --apply

# 4. Dry-run and apply external log rotation (refuses --out inside bundle-root)
uv run --script <skill-dir>/scripts/move_okf.py rotate-log <bundle-root> \
  --before YYYY-MM-DD --out ../archive/logs
uv run --script <skill-dir>/scripts/move_okf.py rotate-log <bundle-root> \
  --before YYYY-MM-DD --out ../archive/logs --apply
```

After completing approved rewrites, moves, and log rotations:
1. Record a single concise `**Refactoring**:` line (`<= 120` visible chars) in root `log.md`.
2. Re-run `uv run --script <skills-dir>/okf-generate/scripts/validate.py <bundle-root> --strict` (`0 errors, 0 warnings`) and `uv run --script <skill-dir>/scripts/audit_okf.py <bundle-root> --json`.
3. Report the exact **Before -> After** scorecard delta.
