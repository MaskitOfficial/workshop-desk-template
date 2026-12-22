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

## 2. Inbound Backlink Tracing (`--links-to`) & Rewrite Loss-Check (`--loss-check`)

Upstream `okf-consume/scripts/scan.py` parses frontmatter only and does not scan Markdown body links or diff-level content conservation. Use `audit_okf.py` for both inbound reference tracing and lossless rewrite verification:

```bash
# List every inbound reference to a concept (body links, superseded_by, sources[].resource)
uv run --script <skill-dir>/scripts/audit_okf.py <bundle-root> --links-to <concept-path>

# Rewrite Loss-Check (Git working tree vs HEAD, staged index, or Gitless pre-edit snapshot)
uv run --script <skill-dir>/scripts/audit_okf.py <bundle-root> --loss-check --base HEAD
uv run --script <skill-dir>/scripts/audit_okf.py <bundle-root> --loss-check --staged --fail-on-evidence-only
uv run --script <skill-dir>/scripts/audit_okf.py <bundle-root> --loss-check --snapshot

# Gitless pre-edit snapshot (saves under .desk/backups/YYYYMMDD-HHMMSS/ + manifest.json, retains newest 20)
uv run --script <skill-dir>/scripts/move_okf.py snapshot <bundle-root> <concept-path>...
```

### 4-Class Mutability Partition & Role-Aware Budgets

Every concept in a bundle resolves to exactly one class (`x-desk-mutability` explicit key wins -> deterministic fallback precedence: `archive-candidate` -> `synthesis` -> `evidence` -> `reference` [explicit default]; `index.md` follows the single-read `40960 B` budget):

| `x-desk-mutability` | Fallback Rule (evaluated on `BEFORE` snapshot) | Edit & Compression Policy | Audit Budget Bucket |
| :--- | :--- | :--- | :--- |
| `archive-candidate` | `*-goal-spec.md` | Retire outside bundle (`../archive/runs/YYYY-MM/`) once completed | `archive_candidates` |
| `synthesis` | `overview.md` | **Extract-Before-Compress** in-place rewrite allowed | `oversized_synthesis_hubs` (`<= 25 KiB` target / `> 40 KiB` alert) |
| `evidence` | `tracking/**` OR `type` in `{Evidence, Transcript}` | **Do not summarize/compress.** Body deletion (`>= 3` lines OR `>= 512 B`) or file delete (`D`) hard-blocked (`exit 1`) unless SPEC §5.4 stub, lossless cell division (`0` lost anchors + `>= 90%` 24-char union shingles), or `--allow-evidence-edit` | `large_evidence_docs` (informational only) |
| `reference` *(default)* | All other active concepts | Normal maintenance with Always-On Anchor Delta + advisory `--loss-check` | `large_reference_docs` (informational only) |

### Unified Rewrite Loss-Check Contract

| Tier / Event | Trigger (`BEFORE` state, LF+NFC) | Duty & Classification | Exit Code / Override |
| :--- | :--- | :--- | :--- |
| **Always-On Anchor Delta** | Every modified concept (all 4 classes) | Report added/removed currency, ISO dates, `%`, platform/contract IDs, `status:`, negation delta | `exit 0` (advisory) |
| **Full Loss-Check (Tier 1.5)** | `deleted_hunk_bytes >= 2048 B` OR `deleted_ratio >= 0.20` OR `D` | Verify 6 anchors (canonical URLs preserving real-domain wildcard/brace routes, canonical internal links, `[^id]`, IDs, normalized money) + 24-char plain-text union shingles (`kb/** \ {self} U archive/**`); auto-exempts lossless moves/splits (`0` lost anchors & `>= 90%` shingles) | `exit 0` (`exit 1` with `--strict-loss`) |
| **Tier 2 Semantic Gate** | `deleted_hunk_bytes >= 8192 B` OR `deleted_ratio >= 0.35` OR `lost_blocks >= 1` (`>= 500 B` net unpreserved) | Classify every unaccounted item as `Extracted(<path>)` vs `Safe Prune(<reason>)` + run 4-Point Semantic Fidelity Checklist | Independent read-only diff review on major batch gardening |
| **Evidence Hard-Block** | `BEFORE` is `evidence` AND (`D` OR `>= 3` body lines OR `>= 512 B` body deleted) | Block destructive edit on primary evidence | `exit 1` (exempt: SPEC §5.4 stub, lossless cell division, or `--allow-evidence-edit`; errors `exit 2`) |

### Tier 2 4-Point Semantic Fidelity Checklist & Non-Technical UX

- **4-Point Checklist (Technical / HQ Profiles)**: (1) Preserve negations, caveats, and conditions; (2) Preserve multi-party disagreements in a linked spoke instead of flattening into false consensus; (3) Preserve numbers, units, and ranges without rounding drift; (4) Preserve provenance chains (`sources` / `[^id]`).
- **Non-Technical Host Profile UX**: Do not ask non-technical users to manually sort `Extracted` vs `Safe Prune`. Auto-classify with **`Extract` as the safe default** (split detailed records into linked sub-notes) and ask only a 3-line everyday-language Yes/No confirmation before pruning anything.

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
3. **Role-Aware Soft Context Budgets**: Mutable `synthesis` hubs (`overview.md`) and `index.md` exceeding `--max-bytes` / `--max-lines` (default `40960 B` / `650 L`, authoring target `<= 25 KiB`) surface in `oversized_synthesis_hubs`; immutable `evidence` and living `reference` concepts are reported informationally in `large_evidence_docs` / `large_reference_docs`; `*-goal-spec.md` specs are listed in `archive_candidates`. Also flags bloated top `>` preambles or dated H2 callouts, `index.md` descriptions over `90` visible chars (excluding URLs), and root `log.md` exceeding `--max-log-bytes` / `--max-log-lines` (`45056 B` / `750 L`) or entries over `120` visible chars.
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
1. Run `uv run --script <skill-dir>/scripts/audit_okf.py <bundle-root> --loss-check --base HEAD` (or `--snapshot` in Gitless workspaces) to verify zero unaccounted anchors, zero unintended evidence deletions, and Tier 2 semantic fidelity checklist completion for any major rewrite.
2. Record a single concise `**Refactoring**:` line (`<= 120` visible chars) in root `log.md`.
3. Re-run `uv run --script <skills-dir>/okf-generate/scripts/validate.py <bundle-root> --strict` (`0 errors, 0 warnings`) and `uv run --script <skill-dir>/scripts/audit_okf.py <bundle-root> --json`.
4. Report the exact **Before -> After** scorecard delta.
