---
name: manage-okf-knowledge
description: Create, update, refactor, deprecate, and validate Open Knowledge Format (OKF) v0.1 Markdown knowledge bundles. Use when authoring or modifying OKF concept documents, synchronizing index.md or log.md lifecycles, maintaining YAML frontmatter, managing cross-links, resolving orphan concepts, or validating OKF conformance. Do not use for read-only knowledge queries, searching, or navigation (use explore-okf-knowledge instead), or for ordinary non-OKF Markdown files.
---

# Manage OKF Knowledge (OKF v0.1 Self-Contained Specification & Runbook)

Apply Open Knowledge Format (OKF) v0.1 while keeping concept documents, indexes, and the modification log strictly synchronized without external specification dependencies.

---

## 1. Core Principles & Philosophy

- **Format, Not Platform**: Vendor-neutral UTF-8 Markdown and YAML Frontmatter standard. Independent of proprietary platforms, tools, or cloud SDKs.
- **Human-Agent Co-authoring**: AI agents automate mechanical maintenance (hyperlinks, index updates, log tracking), while humans plan and perform final semantic validation.
- **Minimally Opinionated**: Only the non-empty `type` frontmatter field is strictly required. Concept types, domain properties, and body layout are decided by the domain.
- **Progressive Disclosure**: Knowledge bundles are structured around hierarchical indexes (`index.md`) to minimize context window consumption and cognitive load.
- **Permissive Consumption**: Missing optional metadata, custom properties, or forward links to yet-to-be-written concepts are parsed gracefully without breaking.

---

## 2. Terminology & Bundle Structure

- **Knowledge Bundle**: A directory tree containing OKF-compliant documentation files.
- **Concept**: A Markdown file (`.md`) representing a single knowledge unit (guide, spec, architecture, rule, etc.).
- **Concept ID**: The path to a concept relative to the bundle root, omitting `.md` (e.g., `core/architecture-overview`).
- **Link**: Markdown link whose surrounding text describes the semantic relationship.
- **Citation**: Numbered external reference link (`[1]`) at the end of a document.

### Bundle Layout Example:

```text
<bundle-root>/
├── index.md                 # Root index (may specify okf_version: "0.1")
├── log.md                   # Modification log (reverse-chronological)
├── proposals/               # Ideation and research proposals
│   └── index.md
├── adr/                     # Architecture decision records
│   └── index.md
└── references/              # Large reference catalogs and specifications
    ├── index.md
    └── rules.md
```

---

## 3. Document Specifications

### 3.1 Concept Documents (`*.md`)

All Markdown files except predefined files (`index.md`, `log.md`) must begin with YAML frontmatter:

```yaml
---
type: <ConceptType> # [REQUIRED] Domain-specific concept type (non-empty)
title: <Display Name> # [Recommended] Human-readable title
description: <One-sentence> # [Recommended] Concise 1-sentence summary for indexes
resource: <Canonical URI> # [Optional] Canonical external URI or asset identifier
tags: [<tag1>, <tag2>] # [Optional] Categorization tags
timestamp: <ISO 8601> # [Optional] Last modified UTC timestamp (e.g. 2026-08-31T10:00:00Z)
# Custom domain properties may be added freely below
---
```

> [!IMPORTANT]
> **YAML Syntax & Quoting Guidelines**:
>
> - String values containing colons followed by a space (`: `), braces (`{}`), brackets (`[]`), hashtags (`#`), or quotes MUST always be wrapped in double quotes (e.g. `title: "Author: Subtitle"` or `description: "Explanation of [topic]"`).
> - Frontmatter is strictly validated by `scripts/validate_okf.py` (zero-dependency stdlib YAML parser). Unquoted colons inside scalar fields cause fatal YAML syntax errors (`mapping values are not allowed here`).

#### Body Structure Guidelines:

- Prefer structured sections over dense prose: use headers (`#`, `##`, `###`), tables, bullet points, and fenced code blocks.
- Common recommended sections:
  - `# Structure` or `# Specification`: Components, schema tables, properties.
  - `# Examples` or `# Use Cases`: Practical workflows, scenarios, templates.
  - `# Citations`: External sources.

#### Citation Format:

Place external source references at the very bottom of the document:

```markdown
# Citations

[1] [Source Title 1](https://example.com/source-1)
[2] [Source Title 2](https://example.com/source-2)
```

---

### 3.2 Predefined Files

#### 1. Index File (`index.md`)

Acts as a structured table of contents for its directory and descendants.

- **Frontmatter**: **Prohibited**, EXCEPT the bundle root `index.md` which MAY contain `okf_version: "0.1"`. Sub-directory `index.md` files must never have frontmatter.
- **Content Format**: Organized under Markdown headers (`# Category Name`), with list items strictly formatted as `- [Title](path.md) - One-sentence description.`.
- **Hierarchical Chaining**: In multi-level bundles, parent `index.md` files must link to child `index.md` files so that every concept is reachable.

```markdown
# References Index

- [Code Governance & Invariants](references/rules.md) - Strict layering and code governance rules.
```

#### 2. Modification Log (`log.md`)

Maintains a reverse-chronological record of changes.

- **Frontmatter**: **Strictly prohibited**.
- **Date Headings**: ISO 8601 date headers (`## YYYY-MM-DD`) in **reverse chronological order** (newest date first).
- **Entry Prefixes**: Each bullet must start with exactly one bold prefix: `**Creation**:`, `**Update**:`, `**Refactoring**:`, or `**Deprecation**:`.

```markdown
# Modification Log

## 2026-10-04

- **Refactoring**: Consolidated documentation into 3-tier minimal architecture.
- **Creation**: Created [Code Governance & Invariants](references/rules.md) documenting core rules.
```

---

## 4. Cross-Linking Rules

- **Bundle-Internal Links**: SHOULD use **standard Markdown relative paths** (e.g. `./data-model.md`, `../references/rules.md`, or `references/rules.md`) to guarantee seamless navigation across all environments (IDE markdown previews, VS Code, Antigravity, Obsidian, GitHub).
  - Correct (Recommended): `[Rules](./rules.md)` or `[Rules](../references/rules.md)`
  - **PROHIBITED**: Host filesystem absolute paths (e.g. `/Users/username/...` or `C:\...`).
- **Bundle-External Links**: MUST use **relative paths** starting from the concept's directory.
  - Correct: `[Project Config](../../package.json)`
- **Forward Links**: Links to planned, not-yet-created concepts are permitted during authoring and consumption, but will be reported as warnings during validation.

---

## 5. Atomic Lifecycle Operations (CRUD)

Every concept modification must be performed as an **atomic unit** synchronizing the concept file, `index.md`, and `log.md`.

### 5.1 Creation

1. Create UTF-8 concept file (`path/concept.md`) with valid YAML frontmatter and non-empty `type`.
2. Add index entry `- [Display Title](path/concept.md) - One-sentence description.` under the appropriate section in `index.md`.
3. Add a `- **Creation**: Created [Display Title](path/concept.md) ...` entry under today's date heading (`## YYYY-MM-DD`) at the top of `log.md`.

### 5.2 Update

1. Update concept file content and refresh `timestamp` (if present).
2. Synchronize any changed `title` or `description` in `index.md`.
3. Add `- **Update**: Updated [Display Title](path/concept.md) to ...` entry under today's date in `log.md`.

### 5.3 Refactoring (Move / Rename)

1. Move or rename concept file without altering Concept ID semantics unintentionally.
2. Update target path in `index.md` and all internal cross-links across the entire bundle.
3. Add `- **Refactoring**: Moved/Refactored [Display Title](new/path.md) ...` entry in `log.md`.

### 5.4 Deprecation

1. Remove or mark entry in `index.md` with `(Deprecated)`.
2. Keep or delete the concept file only as explicitly instructed by the user.
3. Add `- **Deprecation**: Deprecated [Display Title] due to ...` entry in `log.md`.

### 5.5 Orphan Prevention

Every concept file in the bundle must be referenced in at least one `index.md`. Never leave unlinked orphan concepts.

---

## 6. Pre-modification Discovery & Context Budgeting

When locating target concepts to modify, refactor, or deprecate, apply progressive disclosure to avoid polluting the context window:

1. **Locate Target via Index**: Read the relevant `index.md` or use `scripts/search_okf.py` to identify the exact files requiring modification.
2. **Inspect Frontmatter First**: Verify candidate concept frontmatter before loading full document bodies.
3. **Trace Dependent Links**: Check outbound links and backlinks before refactoring or moving files.

> [!NOTE]
> For read-only knowledge querying, architecture analysis, or multi-hop knowledge exploration without modification, use the **`explore-okf-knowledge`** skill.

---

## 7. Agent Execution & Curation Policy

- **Proactive & Autonomous Curation**: When operating a personal knowledge desk or project bundle (such as `kb/`), proactively capture meaningful tracking updates, architectural/strategic decisions, track context, and curated references into the bundle without waiting for manual file-level instructions.
- **Update Over Create (Anti-Sprawl)**: Always search existing concepts (`search_okf.py`) before creating a new file. If an evergreen concept for the topic or track already exists, update it (`Update`) rather than spawning duplicate documents.
- **Act First, Report Concisely**: Complete the atomic lifecycle (`concept.md` + `index.md` + `log.md`) and run `validate_okf.py` immediately, then report the updated/created concept link concisely at the end of your response. Only skip bundle writes for trivial chitchat or transient questions with no lasting knowledge value.

---

## 8. Validation & Quality Control

Execute the bundled validator via `uv` after creating or modifying any bundle:

```bash
uv run --no-cache --script <skill-dir>/scripts/validate_okf.py <bundle-root>
```

For JSON output:

```bash
uv run --no-cache --script <skill-dir>/scripts/validate_okf.py <bundle-root> --json
```

### Conformance Checklist:

1. Every concept file has valid YAML frontmatter with a non-empty `type`.
2. `index.md` has no frontmatter (except root `okf_version: "0.1"`). Entries match `- [Title](path) - Description`.
3. `log.md` has no frontmatter, reverse-chronological dates, and valid bold prefixes (`Creation`, `Update`, `Refactoring`, `Deprecation`).
4. All internal links resolve correctly (using relative paths `./...` or `/...`), and all concepts are indexed (no orphan files).
5. All errors must be fixed before completion; warnings must be resolved or justified.
